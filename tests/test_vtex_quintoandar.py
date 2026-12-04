"""Etapa 8: VTEX e QuintoAndar pelo conector Greenhouse que já existe.

Dados FICTÍCIOS no formato do Greenhouse Job Board (sem rede), arquivos temporários.
  1. Cadastro: duas linhas em FONTES, URLs oficiais, fontes antigas iguais.
  2. Fluxo com a fila (mesmo motor da tela): primeira consulta sem "novas", status
     manuais preservados, falha de uma fonte isolada, depois só a vaga realmente nova.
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
VTEX = POR_CHAVE["greenhouse:vtex"]
QA = POR_CHAVE["greenhouse:quintoandar"]
DESC = "&lt;p&gt;Evoluir o marketplace e as assinaturas.&lt;/p&gt;"


def gh(id_vaga, slug, titulo="Senior Product Manager", local="Brazil"):
    return {"id": id_vaga, "title": f"{titulo} {id_vaga}", "location": {"name": local},
            "absolute_url": f"https://exemplo.invalid/{slug}/{id_vaga}", "content": DESC}


# O mesmo ID 7001 nas duas empresas NÃO é duplicata (empresa + ID).
RESP_VTEX = {"jobs": [gh(7001, "vtex"), gh(7002, "vtex", "Product Designer")]}
RESP_QA = {"jobs": [gh(7001, "qa", local="São Paulo, São Paulo, Brazil"),
                    gh(7003, "qa", "Group Product Manager", "Brasil"),
                    gh(7004, "qa", "Engenheiro de Software")]}
NOVAS_FONTES = FONTES + [VTEX, QA]


class TestCadastro(unittest.TestCase):
    def test_duas_linhas_com_o_conector_greenhouse(self):
        self.assertEqual((VTEX.empresa, VTEX.plataforma, VTEX.slug), ("VTEX", "greenhouse", "vtex"))
        self.assertEqual((QA.empresa, QA.plataforma, QA.slug),
                         ("QuintoAndar", "greenhouse", "quintoandar"))
        self.assertEqual(VTEX.url, "https://boards-api.greenhouse.io/v1/boards/vtex/jobs?content=true")
        self.assertEqual(QA.url,
                         "https://boards-api.greenhouse.io/v1/boards/quintoandar/jobs?content=true")

    def test_fontes_antigas_continuam_iguais(self):
        antigas = [(f.empresa, f.plataforma, f.slug, f.chave) for f in agente_vagas.FONTES[:4]]
        self.assertEqual(antigas, [("iFood", "greenhouse", "ifoodcarreiras", "ifoodcarreiras"),
                                   ("Wellhub", "greenhouse", "gympass", "gympass"),
                                   ("CI&T", "lever", "ciandt", "lever:ciandt"),
                                   ("Nubank", "ashby", "nubank", "ashby:nubank")])
        self.assertEqual(len({f.chave for f in agente_vagas.FONTES}), len(agente_vagas.FONTES))


class TestFluxoComFila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.respostas = {"um": UM, "bloq": BLOQ, VTEX.chave: RESP_VTEX, QA.chave: RESP_QA}

    def tearDown(self):
        self.tmp.cleanup()

    def app(self, fontes, agora):
        return servidor.App(self.d, CRITERIOS, buscar=buscar_falso(self.respostas),
                            fontes=fontes, relogio=lambda: agora)

    def estado(self):
        return agente_vagas.novidades.carregar_estado(os.path.join(self.d, "estado_vagas.json"))

    def da_fonte(self, a, fonte):
        return {k: v for k, v in a.fila["vagas"].items() if v["fonte"] == fonte.chave}

    def preparar_fila_antiga(self):
        a = self.app(FONTES, "2026-12-04T10:00:00-03:00")
        self.assertIsNone(a.atualizar())
        a.marcar("um:2", fila.APLICADO, "enviei dia 4")
        a.marcar("um:1", fila.DESCARTADO, "", fila.MOTIVOS_DESCARTE[2])
        return copy.deepcopy(a.fila["vagas"])

    def test_primeira_consulta_entra_como_a_revisar_sem_virar_nova(self):
        antes = self.preparar_fila_antiga()
        a = self.app(NOVAS_FONTES, "2026-12-05T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]

        self.assertEqual(set(self.da_fonte(a, VTEX)), {"greenhouse:vtex:7001"})  # sem o Designer
        self.assertEqual(set(self.da_fonte(a, QA)),
                         {"greenhouse:quintoandar:7001", "greenhouse:quintoandar:7003"})
        for v in list(self.da_fonte(a, VTEX).values()) + list(self.da_fonte(a, QA).values()):
            self.assertEqual((v["status"], v["nova"]), (fila.A_REVISAR, False))
        self.assertFalse(any(v["nova"] for v in vagas.values()))

        self.assertEqual((vagas["um:2"]["status"], vagas["um:2"]["observacao"]),
                         (fila.APLICADO, "enviei dia 4"))
        self.assertEqual((vagas["um:1"]["status"], vagas["um:1"]["motivo_descarte"]),
                         (fila.DESCARTADO, fila.MOTIVOS_DESCARTE[2]))
        self.assertTrue(set(antes) <= set(vagas))

        fontes = self.estado()["fontes"]
        self.assertEqual(fontes[VTEX.chave]["ids"], ["7001", "7002"])
        self.assertEqual(fontes[QA.chave]["ids"], ["7001", "7003", "7004"])
        self.assertEqual(a.fila["ultima_busca"]["problemas"], [])

    def test_falha_de_uma_preserva_a_dela_e_as_outras_rodam(self):
        self.preparar_fila_antiga()
        self.app(NOVAS_FONTES, "2026-12-05T08:00:00-03:00").atualizar()
        a = self.app(NOVAS_FONTES, "2026-12-05T08:00:00-03:00")
        a.marcar("greenhouse:vtex:7001", fila.DESCARTADO, "", fila.MOTIVOS_DESCARTE[1])
        ref_vtex = self.estado()["fontes"][VTEX.chave]

        self.respostas[VTEX.chave] = urllib.error.HTTPError("u", 503, "Service Unavailable", None, None)
        self.respostas[QA.chave] = {"jobs": RESP_QA["jobs"] + [gh(7005, "qa", "Lead Product Manager")]}
        a = self.app(NOVAS_FONTES, "2026-12-06T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]

        # VTEX: referência, vaga e status intactos; só marcada como "fonte falhou".
        self.assertEqual(self.estado()["fontes"][VTEX.chave], ref_vtex)
        v = vagas["greenhouse:vtex:7001"]
        self.assertEqual((v["status"], v["motivo_descarte"], v["situacao_busca"]),
                         (fila.DESCARTADO, fila.MOTIVOS_DESCARTE[1], fila.FONTE_FALHOU))
        self.assertEqual([p["empresa"] for p in a.fila["ultima_busca"]["problemas"]], ["VTEX"])

        # As outras rodaram: QuintoAndar avançou e só a vaga realmente nova aparece.
        self.assertEqual(self.estado()["fontes"][QA.chave]["consultado_em"], "2026-12-06T08:00:00-03:00")
        self.assertEqual([k for k, x in vagas.items() if x["nova"]], ["greenhouse:quintoandar:7005"])
        self.assertEqual(vagas["um:2"]["status"], fila.APLICADO)


if __name__ == "__main__":
    unittest.main()
