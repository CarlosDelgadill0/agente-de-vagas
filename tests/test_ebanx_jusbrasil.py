"""Etapa 8: EBANX e Jusbrasil pelo conector Greenhouse que já existe.

Dados FICTÍCIOS no formato do Greenhouse Job Board (sem rede), arquivos temporários.
As localidades imitam o formato real dos dois quadros (ex.: "Curitiba or São Paulo |
Hybrid", "Remoto"), para provar que cidade e modalidade chegam intactas à fila e que o
app continua sem filtro por local.
"""

import copy
import os
import tempfile
import unittest
import urllib.error

import agente_vagas
import fila
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import BLOQ, FONTES, UM

POR_CHAVE = {f.chave: f for f in agente_vagas.FONTES}
EBANX = POR_CHAVE["greenhouse:ebanx"]
JUS = POR_CHAVE["greenhouse:jusbrasil"]
DESC = "&lt;p&gt;Evoluir o marketplace e as assinaturas.&lt;/p&gt;"


def gh(id_vaga, slug, titulo, local):
    return {"id": id_vaga, "title": titulo, "location": {"name": local},
            "absolute_url": f"https://exemplo.invalid/{slug}/{id_vaga}", "content": DESC}


RESP_EBANX = {"jobs": [
    gh(8001, "ebanx", "Senior Group Product Manager | Payments", "Curitiba or São Paulo | Hybrid"),
    gh(8002, "ebanx", "Product Manager | South Cone", "Buenos Aires | Remote"),
    gh(8003, "ebanx", "Product Manager Specialist | Payout", "Singapore"),
    gh(8004, "ebanx", "Software Engineer", "Curitiba | On-site"),
]}
RESP_JUS = {"jobs": [
    gh(9101, "jusbrasil", "Senior Product Manager - Acompanha", "Remoto"),
    gh(9102, "jusbrasil", "Staff Product Manager - APIs", "Brasil"),
]}
NOVAS_FONTES = FONTES + [EBANX, JUS]


class TestCadastro(unittest.TestCase):
    def test_duas_linhas_com_o_conector_greenhouse(self):
        self.assertEqual((EBANX.empresa, EBANX.plataforma, EBANX.slug), ("EBANX", "greenhouse", "ebanx"))
        self.assertEqual((JUS.empresa, JUS.plataforma, JUS.slug),
                         ("Jusbrasil", "greenhouse", "jusbrasil"))
        self.assertEqual(EBANX.url, "https://boards-api.greenhouse.io/v1/boards/ebanx/jobs?content=true")
        self.assertEqual(JUS.url, "https://boards-api.greenhouse.io/v1/boards/jusbrasil/jobs?content=true")

    def test_fontes_antigas_continuam_iguais(self):
        antigas = [f.chave for f in agente_vagas.FONTES[:6]]
        self.assertEqual(antigas, ["ifoodcarreiras", "gympass", "lever:ciandt", "ashby:nubank",
                                   "greenhouse:vtex", "greenhouse:quintoandar"])
        self.assertEqual(len({f.chave for f in agente_vagas.FONTES}), len(agente_vagas.FONTES))


class TestFluxoComFila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.respostas = {"um": UM, "bloq": BLOQ, EBANX.chave: RESP_EBANX, JUS.chave: RESP_JUS}

    def tearDown(self):
        self.tmp.cleanup()

    def app(self, agora, fontes=NOVAS_FONTES):
        return servidor.App(self.d, CRITERIOS, buscar=buscar_falso(self.respostas),
                            fontes=fontes, relogio=lambda: agora)

    def estado(self):
        return agente_vagas.novidades.carregar_estado(os.path.join(self.d, "estado_vagas.json"))

    def preparar_fila_antiga(self):
        a = self.app("2026-12-07T10:00:00-03:00", fontes=FONTES)
        self.assertIsNone(a.atualizar())
        a.marcar("um:2", fila.APLICADO, "enviei")
        a.marcar("um:1", fila.DESCARTADO, "", fila.MOTIVOS_DESCARTE[1])
        return copy.deepcopy(a.fila["vagas"])

    def test_primeira_consulta_entra_como_a_revisar_sem_virar_nova(self):
        antes = self.preparar_fila_antiga()
        a = self.app("2026-12-08T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]

        # Sem filtro por local: as 3 de Produto da EBANX entram (Brasil, remoto ligado à
        # Argentina e Singapura); o engenheiro não. Cidade e modalidade ficam intactas.
        ebanx = {k: v for k, v in vagas.items() if v["fonte"] == EBANX.chave}
        self.assertEqual(set(ebanx), {"greenhouse:ebanx:8001", "greenhouse:ebanx:8002",
                                      "greenhouse:ebanx:8003"})
        self.assertEqual(ebanx["greenhouse:ebanx:8001"]["localidade"], "Curitiba or São Paulo | Hybrid")
        self.assertEqual(ebanx["greenhouse:ebanx:8002"]["localidade"], "Buenos Aires | Remote")
        jus = {k: v for k, v in vagas.items() if v["fonte"] == JUS.chave}
        self.assertEqual({v["localidade"] for v in jus.values()}, {"Remoto", "Brasil"})

        for v in list(ebanx.values()) + list(jus.values()):
            self.assertEqual((v["status"], v["nova"]), (fila.A_REVISAR, False))
        self.assertFalse(any(v["nova"] for v in vagas.values()))
        self.assertEqual((vagas["um:2"]["status"], vagas["um:2"]["observacao"]), (fila.APLICADO, "enviei"))
        self.assertEqual((vagas["um:1"]["status"], vagas["um:1"]["motivo_descarte"]),
                         (fila.DESCARTADO, fila.MOTIVOS_DESCARTE[1]))
        self.assertTrue(set(antes) <= set(vagas))
        self.assertEqual(self.estado()["fontes"][EBANX.chave]["ids"], ["8001", "8002", "8003", "8004"])

    def test_falha_do_jusbrasil_preserva_a_dele_e_a_ebanx_roda(self):
        self.preparar_fila_antiga()
        self.app("2026-12-08T08:00:00-03:00").atualizar()
        a = self.app("2026-12-08T08:00:00-03:00")
        a.marcar("greenhouse:jusbrasil:9101", fila.APLICADO, "enviei pelo portal")
        ref_jus = self.estado()["fontes"][JUS.chave]

        self.respostas[JUS.chave] = urllib.error.URLError("timed out")
        self.respostas[EBANX.chave] = {"jobs": RESP_EBANX["jobs"] + [
            gh(8005, "ebanx", "Senior Product Manager | Financial Products", "Curitiba | On-site")]}
        a = self.app("2026-12-09T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]

        self.assertEqual(self.estado()["fontes"][JUS.chave], ref_jus)
        v = vagas["greenhouse:jusbrasil:9101"]
        self.assertEqual((v["status"], v["observacao"], v["situacao_busca"]),
                         (fila.APLICADO, "enviei pelo portal", fila.FONTE_FALHOU))
        self.assertEqual([p["empresa"] for p in a.fila["ultima_busca"]["problemas"]], ["Jusbrasil"])

        self.assertEqual(self.estado()["fontes"][EBANX.chave]["consultado_em"], "2026-12-09T08:00:00-03:00")
        self.assertEqual([k for k, x in vagas.items() if x["nova"]], ["greenhouse:ebanx:8005"])
        self.assertEqual(vagas["um:1"]["motivo_descarte"], fila.MOTIVOS_DESCARTE[1])


if __name__ == "__main__":
    unittest.main()
