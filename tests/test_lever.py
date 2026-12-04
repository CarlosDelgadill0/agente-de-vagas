"""Etapa 4: conector Lever (CI&T) sem quebrar o Greenhouse (iFood, Wellhub).

Dois blocos fáceis de ler:
  1. "Não quebrou o antigo": com os MESMOS dados fixos, o Greenhouse produz hoje a
     mesma saída que o código do main ee5df8b produzia (gabarito em tests/dados/antes/).
  2. "O novo funciona": mapeamento do Lever, primeira coleta da CI&T, falha isolada.
"""

import copy
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout

import agente_vagas
import conectores
from regras import classificar_remoto
from tests.test_agente import FONTES_GREENHOUSE, buscar_falso

DADOS = os.path.join(os.path.dirname(__file__), "dados")
ANTES = os.path.join(DADOS, "antes")
AGORA = "2026-12-05T09:00:00-03:00"   # mesmo horário usado para gerar o gabarito
DEPOIS = "2026-12-06T09:00:00-03:00"
# As três fontes da etapa 4 (as da etapa 8 têm testes em test_ashby.py e
# test_vtex_quintoandar.py).
FONTES_TODAS = [f for f in agente_vagas.FONTES
                if f.chave in ("ifoodcarreiras", "gympass", "lever:ciandt")]
CI = next(f for f in FONTES_TODAS if f.plataforma == "lever")


def carregar(nome, pasta=DADOS):
    with open(os.path.join(pasta, nome), encoding="utf-8") as f:
        return json.load(f)


def ler_csv(caminho):
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sem_modalidade(linhas):
    return [{k: v for k, v in l.items() if k != "modalidade"} for l in linhas]


IFOOD = carregar("greenhouse_ifood.json")
WELLHUB = carregar("greenhouse_wellhub.json")
LEVER = carregar("lever_ciandt.json")
FALHA_503 = urllib.error.HTTPError("u", 503, "Service Unavailable", None, None)
FALHA_500 = urllib.error.HTTPError("u", 500, "Internal Server Error", None, None)


class Execucao:
    """Roda o main numa pasta temporária, com vagas.csv e estado.json relativos
    (como no gabarito), partindo de uma cópia de tests/dados/estado_anterior.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        shutil.copy(os.path.join(DADOS, "estado_anterior.json"), os.path.join(self.dir, "estado.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def rodar(self, respostas, fontes, agora):
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            err, out = io.StringIO(), io.StringIO()
            with redirect_stderr(err), redirect_stdout(out):
                code = agente_vagas.main(["--saida", "vagas.csv", "--estado", "estado.json"],
                                         buscar=buscar_falso(respostas), agora=agora, fontes=fontes)
        finally:
            os.chdir(cwd)
        saida = f"codigo_saida={code}\n" + err.getvalue() + out.getvalue()
        return code, ler_csv(os.path.join(self.dir, "vagas.csv")), carregar("estado.json", self.dir), saida


# =============================================================================
# 1) Não quebrou o antigo: Greenhouse antes (ee5df8b) x depois, mesmos dados
# =============================================================================
class TestGreenhouseAntesDepois(Execucao, unittest.TestCase):
    CENARIOS = {
        "sucesso": {"ifoodcarreiras": IFOOD, "gympass": WELLHUB},
        "falha_wellhub": {"ifoodcarreiras": IFOOD, "gympass": FALHA_503},
    }

    def comparar_com_gabarito(self, nome):
        _, linhas, estado, saida = self.rodar(self.CENARIOS[nome], FONTES_GREENHOUSE, AGORA)
        with open(os.path.join(ANTES, f"{nome}_saida.txt"), encoding="utf-8") as f:
            self.assertEqual(saida, f.read())                             # relatório + novas
        self.assertEqual(estado, carregar(f"{nome}_estado.json", ANTES))  # referência
        self.assertEqual(sem_modalidade(linhas), ler_csv(os.path.join(ANTES, f"{nome}_vagas.csv")))
        self.assertTrue(all(l["modalidade"] == "" for l in linhas))       # única mudança: coluna nova vazia

    def test_sucesso_igual_ao_gabarito(self):
        self.comparar_com_gabarito("sucesso")

    def test_falha_do_wellhub_igual_ao_gabarito(self):
        self.comparar_com_gabarito("falha_wellhub")


# =============================================================================
# 2) Referências antigas com a CI&T junto: não reiniciam, avançam quando a fonte responde
# =============================================================================
class TestReferenciasComCiandt(Execucao, unittest.TestCase):
    def test_primeira_coleta_da_ciandt_nao_reinicia_as_antigas(self):
        code, linhas, estado, saida = self.rodar(
            {"ifoodcarreiras": IFOOD, "gympass": WELLHUB, "lever:ciandt": LEVER}, FONTES_TODAS, AGORA)
        self.assertEqual(code, 0)

        # iFood e Wellhub: comparados (não "referência inicial") e referência avançou
        self.assertEqual(saida.count("comparado com a consulta de 2026-12-04 09:00"), 2)
        self.assertEqual(estado["fontes"]["ifoodcarreiras"]["consultado_em"], AGORA)
        self.assertEqual(estado["fontes"]["ifoodcarreiras"]["ids"], ["9001", "9002", "9003", "9004"])
        self.assertEqual(estado["fontes"]["gympass"], carregar("sucesso_estado.json", ANTES)["fontes"]["gympass"])

        # Linhas antigas no CSV = gabarito (só com a coluna modalidade vazia)
        antigas = [l for l in linhas if l["empresa"] != "CI&T"]
        self.assertEqual(sem_modalidade(antigas), ler_csv(os.path.join(ANTES, "sucesso_vagas.csv")))

        # CI&T: primeira coleta = referência, nada novo
        self.assertIn("[OK]    CI&T (lever:ciandt): 7 vagas lidas, 5 de Produto no CSV, "
                      "1 ignoradas por dados incompletos", saida)
        self.assertIn("referência inicial salva (6 vagas)", saida)
        self.assertEqual([l for l in linhas if l["empresa"] == "CI&T" and l["nova"] == "sim"], [])
        self.assertEqual(estado["fontes"]["lever:ciandt"]["consultado_em"], AGORA)
        self.assertEqual(len(estado["fontes"]["lever:ciandt"]["ids"]), 6)

    def test_segunda_coleta_detecta_vaga_nova_da_ciandt(self):
        self.rodar({"ifoodcarreiras": IFOOD, "gympass": WELLHUB, "lever:ciandt": LEVER[:-2]},
                   FONTES_TODAS, AGORA)  # sem a London (06) e sem a incompleta (07)
        _, linhas, _, saida = self.rodar(
            {"ifoodcarreiras": IFOOD, "gympass": WELLHUB, "lever:ciandt": LEVER}, FONTES_TODAS, DEPOIS)
        novas = [(l["empresa"], l["cargo"]) for l in linhas if l["nova"] == "sim"]
        self.assertEqual(novas, [("CI&T", "[Job - 10006] Staff Product Manager, London")])
        self.assertIn("https://jobs.lever.co/ciandt/aaaaaaaa-0000-4000-8000-000000000006", saida)

    def test_fonte_antiga_que_falha_preserva_e_as_outras_avancam(self):
        _, _, estado, saida = self.rodar(
            {"ifoodcarreiras": IFOOD, "gympass": FALHA_503, "lever:ciandt": LEVER}, FONTES_TODAS, AGORA)
        anterior = carregar("estado_anterior.json")["fontes"]
        self.assertEqual(estado["fontes"]["gympass"], anterior["gympass"])         # preservada
        self.assertEqual(estado["fontes"]["ifoodcarreiras"]["consultado_em"], AGORA)  # avançou
        self.assertIn("lever:ciandt", estado["fontes"])


# =============================================================================
# 3) Falha isolada da CI&T
# =============================================================================
class TestFalhaIsoladaCiandt(Execucao, unittest.TestCase):
    def rodar_com_ciandt(self, resposta_ciandt, agora=AGORA):
        return self.rodar({"ifoodcarreiras": IFOOD, "gympass": WELLHUB, "lever:ciandt": resposta_ciandt},
                          FONTES_TODAS, agora)

    def verificar_antigas_intactas(self, linhas, estado, saida):
        self.assertEqual(saida.count("[OK]"), 2)
        self.assertEqual(sem_modalidade([l for l in linhas if l["empresa"] != "CI&T"]),
                         ler_csv(os.path.join(ANTES, "sucesso_vagas.csv")))
        gabarito = carregar("sucesso_estado.json", ANTES)["fontes"]
        self.assertEqual(estado["fontes"]["ifoodcarreiras"], gabarito["ifoodcarreiras"])
        self.assertEqual(estado["fontes"]["gympass"], gabarito["gympass"])

    def test_http_500_na_ciandt(self):
        code, linhas, estado, saida = self.rodar_com_ciandt(FALHA_500)
        self.assertEqual(code, 1)
        self.assertIn("[FALHA] CI&T (lever:ciandt): HTTP 500 Internal Server Error", saida)
        self.assertIn("ainda sem referência", saida)
        self.assertNotIn("lever:ciandt", estado["fontes"])
        self.assertFalse(any(l["empresa"] == "CI&T" for l in linhas))
        self.verificar_antigas_intactas(linhas, estado, saida)

    def test_rede_na_ciandt(self):
        code, linhas, estado, saida = self.rodar_com_ciandt(urllib.error.URLError("timed out"))
        self.assertEqual(code, 1)
        self.assertIn("[FALHA] CI&T (lever:ciandt): rede: timed out", saida)
        self.verificar_antigas_intactas(linhas, estado, saida)

    def test_formato_inesperado_na_ciandt(self):
        code, linhas, estado, saida = self.rodar_com_ciandt({"ok": False, "error": "Document not found"})
        self.assertEqual(code, 1)
        self.assertIn("[FALHA] CI&T (lever:ciandt): ValueError: resposta não é uma lista de vagas "
                      "do Lever (formato inesperado)", saida)
        self.verificar_antigas_intactas(linhas, estado, saida)

    def test_falha_depois_de_ter_referencia_preserva_a_da_ciandt(self):
        self.rodar_com_ciandt(LEVER, agora=AGORA)
        _, _, estado, saida = self.rodar_com_ciandt(FALHA_500, agora=DEPOIS)
        self.assertEqual(estado["fontes"]["lever:ciandt"]["consultado_em"], AGORA)
        self.assertIn("referência anterior preservada (consulta de 2026-12-05 09:00)", saida)

    def test_ciandt_vazia_depois_de_ter_vagas_gera_aviso(self):
        self.rodar_com_ciandt(LEVER, agora=AGORA)
        code, _, estado, saida = self.rodar_com_ciandt([], agora=DEPOIS)
        self.assertEqual(code, 1)
        self.assertIn("[AVISO] CI&T (lever:ciandt)", saida)
        self.assertEqual(len(estado["fontes"]["lever:ciandt"]["ids"]), 6)


# =============================================================================
# 4) Mapeamento Lever -> formato do app
# =============================================================================
class TestMapeamentoLever(unittest.TestCase):
    def setUp(self):
        self.vagas, self.total, self.incompletas = conectores.ler(CI, copy.deepcopy(LEVER))
        self.por_id = {v["id"][-1]: v for v in self.vagas}

    def test_contagens(self):
        self.assertEqual((self.total, self.incompletas, len(self.vagas)), (7, 1, 6))

    def test_campos_basicos(self):
        v = self.por_id["1"]
        self.assertEqual(v["empresa"], "CI&T")
        self.assertEqual(v["id"], "aaaaaaaa-0000-4000-8000-000000000001")
        self.assertEqual(v["cargo"], "[Job - 10001] Data Product Manager, Brazil")  # título oficial intacto
        self.assertEqual(v["link"], "https://jobs.lever.co/ciandt/aaaaaaaa-0000-4000-8000-000000000001")
        self.assertEqual(v["localidade"], "Brazil")

    def test_varias_localidades(self):
        self.assertEqual(self.por_id["3"]["localidade"], "São Paulo, SP; Campinas, SP")
        self.assertEqual(self.por_id["5"]["localidade"], "Brazil")  # sem allLocations -> location

    def test_modalidade(self):
        self.assertEqual(self.por_id["1"]["modalidade"], "remoto")
        self.assertEqual(self.por_id["2"]["modalidade"], "híbrido")
        self.assertEqual(self.por_id["3"]["modalidade"], "presencial")
        self.assertIsNone(self.por_id["5"]["modalidade"])  # ausente
        self.assertIsNone(self.por_id["6"]["modalidade"])  # "unspecified"
        on_site = conectores.ler_lever([dict(LEVER[0], workplaceType="on-site")], "CI&T")[0][0]
        self.assertEqual(on_site["modalidade"], "presencial")

    def test_resposta_que_nao_e_lista_falha(self):
        with self.assertRaises(ValueError):
            conectores.ler(CI, {"ok": False})

    def test_url_oficial(self):
        self.assertEqual(CI.url, "https://api.lever.co/v0/postings/ciandt?mode=json")


class TestClassificarRemoto(unittest.TestCase):
    def test_modalidade_declarada_manda(self):
        self.assertEqual(classificar_remoto("Brazil", "remoto"), "sim")
        self.assertEqual(classificar_remoto("Remote - Brazil", "híbrido"), "não")
        self.assertEqual(classificar_remoto("Campinas, SP", "presencial"), "não")

    def test_sem_modalidade_brasil_nao_vira_remoto(self):
        for loc in ["Brazil", "Brasil", "Campinas, SP", ""]:
            with self.subTest(loc=loc):
                self.assertEqual(classificar_remoto(loc, None), "não declarado")
        self.assertEqual(classificar_remoto("Brazil (Remote)", None), "sim")

    def test_csv_da_ciandt(self):
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "v.csv")
            vagas, _, _ = conectores.ler(CI, copy.deepcopy(LEVER))
            finais, _ = agente_vagas.processar(vagas)
            agente_vagas.escrever_csv(caminho, finais)
            linhas = {l["cargo"]: l for l in ler_csv(caminho)}
        self.assertNotIn("[Job - 10004] Product Analyst, São Paulo", linhas)  # filtro não mudou
        gpm = linhas["[Job - 10005] Group Product Manager, Brazil"]
        self.assertEqual((gpm["modalidade"], gpm["remoto_explicito"]), ("", "não declarado"))
        hib = linhas["[Job - 10002] Senior Product Manager, Campinas"]
        self.assertEqual((hib["modalidade"], hib["remoto_explicito"]), ("híbrido", "não"))


if __name__ == "__main__":
    unittest.main()
