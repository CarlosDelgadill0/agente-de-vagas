"""Etapa 8A: conector Ashby (Nubank) sem mexer nas fontes antigas nem nos status da fila.

Dados FICTÍCIOS no formato da API pública do Ashby (sem rede), arquivos temporários.
  1. Mapeamento Ashby -> formato de vaga do app.
  2. Cadastro: o Nubank é uma linha em FONTES; outra empresa no Ashby também seria.
  3. Fluxo com a fila: primeira consulta sem "novas", status manuais preservados,
     falha isolada, volta ao normal com só a vaga realmente nova.
"""

import copy
import os
import tempfile
import unittest
import urllib.error

import agente_vagas
import conectores
import fila
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import BLOQ, FONTES, UM

NUBANK = next(f for f in agente_vagas.FONTES if f.plataforma == "ashby")
DESC = "Evoluir o marketplace e as assinaturas."


def vaga_ashby(i, titulo="Senior Product Manager", local="São Paulo", tipo="Hybrid", **extra):
    j = {"id": f"bbbbbbbb-0000-4000-8000-00000000000{i}", "title": f"{titulo} {i}",
         "location": local, "secondaryLocations": [], "workplaceType": tipo, "isRemote": True,
         "isListed": True, "department": "Product", "descriptionPlain": DESC,
         "descriptionHtml": f"<p>{DESC}</p>",
         "jobUrl": f"https://exemplo.invalid/nubank/{i}",
         "applyUrl": f"https://exemplo.invalid/nubank/{i}/application"}
    j.update(extra)
    return j


ASHBY = {"apiVersion": "1", "jobs": [
    vaga_ashby(1, secondaryLocations=[{"location": "Rio de Janeiro"}, {"location": "São Paulo"}]),
    vaga_ashby(2, "Group Product Manager", "Brasil", "Remote"),
    vaga_ashby(3, "Product Manager", "Ciudad de México", "OnSite",
               descriptionPlain="", descriptionHtml="<p>Marketplace e <b>assinaturas</b>.</p>"),
    vaga_ashby(4, "Product Designer", tipo=None),     # não é Produto pelo filtro atual
    vaga_ashby(5, jobUrl=""),                          # incompleta: sem link
]}


def chave_nu(i):
    return fila.chave(NUBANK.chave, f"bbbbbbbb-0000-4000-8000-00000000000{i}")


# =============================================================================
# 1) Mapeamento Ashby -> formato do app
# =============================================================================
class TestMapeamentoAshby(unittest.TestCase):
    def setUp(self):
        self.vagas, self.total, self.incompletas = conectores.ler(NUBANK, copy.deepcopy(ASHBY))
        self.por_n = {v["id"][-1]: v for v in self.vagas}

    def test_contagens(self):
        self.assertEqual((self.total, self.incompletas, len(self.vagas)), (5, 1, 4))

    def test_campos_basicos(self):
        v = self.por_n["2"]
        self.assertEqual(v["empresa"], "Nubank")
        self.assertEqual(v["id"], "bbbbbbbb-0000-4000-8000-000000000002")
        self.assertEqual(v["cargo"], "Group Product Manager 2")
        self.assertEqual(v["link"], "https://exemplo.invalid/nubank/2")  # jobUrl, não applyUrl
        self.assertEqual(v["localidade"], "Brasil")

    def test_locais_secundarios_sem_repetir(self):
        self.assertEqual(self.por_n["1"]["localidade"], "São Paulo; Rio de Janeiro")

    def test_modalidade_vem_do_workplace_type_e_nao_do_is_remote(self):
        self.assertEqual(self.por_n["1"]["modalidade"], "híbrido")  # isRemote=true, mas Hybrid
        self.assertEqual(self.por_n["2"]["modalidade"], "remoto")
        self.assertEqual(self.por_n["3"]["modalidade"], "presencial")
        self.assertIsNone(self.por_n["4"]["modalidade"])             # null
        outro = conectores.ler_ashby({"jobs": [vaga_ashby(6, tipo="Flexible")]}, "X")[0][0]
        self.assertIsNone(outro["modalidade"])                        # valor desconhecido
        self.assertEqual(agente_vagas.remoto_explicito(self.por_n["1"]), "não")

    def test_descricao_em_texto_com_html_de_reserva(self):
        self.assertEqual(self.por_n["1"]["descricao"], DESC)
        self.assertEqual(self.por_n["3"]["descricao"], "Marketplace e assinaturas.")

    def test_formato_inesperado_falha(self):
        for ruim in ([], {"ok": False}, {"jobs": "x"}, None):
            with self.subTest(ruim=ruim), self.assertRaises(ValueError):
                conectores.ler(NUBANK, ruim)

    def test_filtro_de_produto_nao_mudou(self):
        finais, _ = agente_vagas.processar(self.vagas)
        self.assertEqual(sorted(v["id"][-1] for v in finais), ["1", "2", "3"])  # sem o Designer


# =============================================================================
# 2) Cadastro de fontes
# =============================================================================
class TestCadastroAshby(unittest.TestCase):
    def test_nubank_usa_a_api_publica_documentada(self):
        self.assertEqual((NUBANK.empresa, NUBANK.chave), ("Nubank", "ashby:nubank"))
        self.assertEqual(NUBANK.url, "https://api.ashbyhq.com/posting-api/job-board/nubank")

    def test_fontes_antigas_continuam_iguais(self):
        antigas = [(f.empresa, f.plataforma, f.slug, f.chave) for f in agente_vagas.FONTES[:3]]
        self.assertEqual(antigas, [("iFood", "greenhouse", "ifoodcarreiras", "ifoodcarreiras"),
                                   ("Wellhub", "greenhouse", "gympass", "gympass"),
                                   ("CI&T", "lever", "ciandt", "lever:ciandt")])

    def test_outra_empresa_no_ashby_e_so_uma_linha(self):
        outra = conectores.Fonte("Empresa Exemplo", "ashby", "exemplo", chave="ashby:exemplo")
        self.assertEqual(outra.url, "https://api.ashbyhq.com/posting-api/job-board/exemplo")
        vagas, _, _ = conectores.ler(outra, {"jobs": [vaga_ashby(1)]})
        self.assertEqual(vagas[0]["empresa"], "Empresa Exemplo")


# =============================================================================
# 3) Fluxo com a fila (mesmo motor da tela)
# =============================================================================
class TestFluxoComFila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.respostas = {"um": UM, "bloq": BLOQ, NUBANK.chave: ASHBY}

    def tearDown(self):
        self.tmp.cleanup()

    def app(self, fontes, agora):
        return servidor.App(self.d, CRITERIOS, buscar=buscar_falso(self.respostas),
                            fontes=fontes, relogio=lambda: agora)

    def estado(self):
        return agente_vagas.novidades.carregar_estado(os.path.join(self.d, "estado_vagas.json"))

    def preparar_fila_antiga(self):
        """Antes do Nubank: só as fontes antigas, com uma vaga Aplicada e uma Descartada."""
        a = self.app(FONTES, "2026-12-04T10:00:00-03:00")
        self.assertIsNone(a.atualizar())
        a.marcar("um:2", fila.APLICADO, "enviei dia 4")
        a.marcar("um:1", fila.DESCARTADO, "", fila.MOTIVOS_DESCARTE[0])
        return copy.deepcopy(a.fila["vagas"])

    def test_primeira_consulta_do_nubank_entra_na_fila_sem_virar_nova(self):
        antes = self.preparar_fila_antiga()
        a = self.app(FONTES + [NUBANK], "2026-12-05T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]

        nu = {k: v for k, v in vagas.items() if v["fonte"] == NUBANK.chave}
        self.assertEqual(set(nu), {chave_nu(1), chave_nu(2), chave_nu(3)})  # Produto e elegíveis
        self.assertTrue(all(v["status"] == fila.A_REVISAR and not v["nova"] for v in nu.values()))
        self.assertFalse(any(v["nova"] for v in vagas.values()))            # nada "novo" à toa

        self.assertEqual((vagas["um:2"]["status"], vagas["um:2"]["observacao"]),
                         (fila.APLICADO, "enviei dia 4"))
        self.assertEqual((vagas["um:1"]["status"], vagas["um:1"]["motivo_descarte"]),
                         (fila.DESCARTADO, fila.MOTIVOS_DESCARTE[0]))
        self.assertTrue(set(antes) <= set(vagas))                           # nada sumiu

        ref = self.estado()["fontes"][NUBANK.chave]
        self.assertEqual(len(ref["ids"]), 4)  # referência = todas as vagas válidas lidas

    def test_falha_do_nubank_nao_fecha_vagas_nem_apaga_historico(self):
        self.preparar_fila_antiga()
        self.app(FONTES + [NUBANK], "2026-12-05T08:00:00-03:00").atualizar()
        a = self.app(FONTES + [NUBANK], "2026-12-05T08:00:00-03:00")
        a.marcar(chave_nu(2), fila.APLICADO, "")
        ref_antes = self.estado()["fontes"][NUBANK.chave]

        self.respostas[NUBANK.chave] = urllib.error.HTTPError("u", 403, "Forbidden", None, None)
        a = self.app(FONTES + [NUBANK], "2026-12-06T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        vagas = a.fila["vagas"]
        self.assertEqual(self.estado()["fontes"][NUBANK.chave], ref_antes)
        self.assertEqual(self.estado()["fontes"]["um"]["consultado_em"], "2026-12-06T08:00:00-03:00")
        self.assertEqual(vagas[chave_nu(2)]["status"], fila.APLICADO)
        self.assertEqual({vagas[chave_nu(i)]["situacao_busca"] for i in (1, 2, 3)}, {fila.FONTE_FALHOU})
        self.assertEqual(vagas["um:2"]["status"], fila.APLICADO)
        self.assertEqual(a.fila["ultima_busca"]["problemas"][0]["empresa"], "Nubank")

    def test_depois_da_referencia_so_a_vaga_realmente_nova_aparece(self):
        self.app(FONTES + [NUBANK], "2026-12-05T08:00:00-03:00").atualizar()
        nova = vaga_ashby(7, "Lead Product Manager")
        self.respostas[NUBANK.chave] = {"jobs": ASHBY["jobs"] + [nova, copy.deepcopy(nova)]}
        a = self.app(FONTES + [NUBANK], "2026-12-06T08:00:00-03:00")
        self.assertIsNone(a.atualizar())
        novas = [k for k, v in a.fila["vagas"].items() if v["nova"]]
        self.assertEqual(novas, [chave_nu(7)])                       # uma só, sem duplicata
        self.assertEqual(sum(1 for v in a.fila["vagas"].values() if v["fonte"] == NUBANK.chave), 4)


if __name__ == "__main__":
    unittest.main()
