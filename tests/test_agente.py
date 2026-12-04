"""Testa o fluxo completo com respostas locais (sem rede)."""

import csv
import io
import os
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout

import agente_vagas

# Formato igual ao da API do Greenhouse (campos relevantes).
RESPOSTA_IFOOD = {
    "jobs": [
        {"id": 101, "title": "Senior Product Manager", "location": {"name": "Osasco, Brasil"},
         "absolute_url": "https://job-boards.greenhouse.io/ifoodcarreiras/jobs/101"},
        {"id": 101, "title": "Senior Product Manager", "location": {"name": "Osasco, Brasil"},
         "absolute_url": "https://job-boards.greenhouse.io/ifoodcarreiras/jobs/101"},  # duplicata
        {"id": 102, "title": "Gerente de Produto Sênior", "location": {"name": "Remoto - Brasil"},
         "absolute_url": "https://job-boards.greenhouse.io/ifoodcarreiras/jobs/102"},
        {"id": 103, "title": "Product Designer", "location": {"name": "Brasil"},
         "absolute_url": "https://job-boards.greenhouse.io/ifoodcarreiras/jobs/103"},
        {"id": None, "title": "Product Manager", "location": {"name": "Brasil"},
         "absolute_url": None},  # incompleta
    ]
}
RESPOSTA_WELLHUB = {
    "jobs": [
        {"id": 101, "title": "Group Product Manager", "location": {"name": "Brazil"},
         "absolute_url": "https://job-boards.greenhouse.io/gympass/jobs/101"},  # mesmo ID, outra empresa
    ]
}


def buscar_falso(respostas):
    """respostas: {chave da fonte: resposta bruta ou exceção}."""
    def buscar(fonte):
        r = respostas[fonte.chave]
        if isinstance(r, Exception):
            raise r
        return r
    return buscar


# Os testes da etapa 1-3 rodam só com as duas fontes Greenhouse, como antes.
# iFood e Wellhub, as fontes Greenhouse das etapas 1 a 3 (VTEX e QuintoAndar, da etapa 8,
# têm testes em test_vtex_quintoandar.py).
FONTES_GREENHOUSE = [f for f in agente_vagas.FONTES if f.chave in ("ifoodcarreiras", "gympass")]


class BaseFluxo:
    """Pasta temporária + helper para rodar o main. Reutilizado em test_vagas_novas.py."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.csv = os.path.join(self.dir.name, "saida.csv")
        # Cada teste usa sua própria referência temporária (nunca o estado_vagas.json real).
        self.estado = os.path.join(self.dir.name, "estado.json")

    def tearDown(self):
        self.dir.cleanup()

    def rodar(self, respostas, *extra, agora="2026-12-04T10:00:00-03:00", fontes=None):
        """Roda o main com respostas locais. Retorna (código, linhas do CSV, stderr+stdout)."""
        err, out = io.StringIO(), io.StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            code = agente_vagas.main(["--saida", self.csv, "--estado", self.estado, *extra],
                                     buscar=buscar_falso(respostas), agora=agora,
                                     fontes=FONTES_GREENHOUSE if fontes is None else fontes)
        linhas = []
        if os.path.exists(self.csv):
            with open(self.csv, encoding="utf-8-sig", newline="") as f:
                linhas = list(csv.DictReader(f))
        return code, linhas, err.getvalue() + out.getvalue()


class TestFluxo(BaseFluxo, unittest.TestCase):

    def test_sucesso_filtra_e_deduplica(self):
        code, linhas, rel = self.rodar({"ifoodcarreiras": RESPOSTA_IFOOD, "gympass": RESPOSTA_WELLHUB})
        self.assertEqual(code, 0)
        self.assertEqual(
            [(l["empresa"], l["id_vaga"]) for l in linhas],
            [("iFood", "101"), ("iFood", "102"), ("Wellhub", "101")],
        )
        self.assertEqual(list(linhas[0].keys()), agente_vagas.COLUNAS)
        self.assertIn("Duplicatas removidas (empresa+ID): 1", rel)
        self.assertIn("1 ignoradas por dados incompletos", rel)

    def test_brasil_nao_vira_remoto(self):
        _, linhas, _ = self.rodar({"ifoodcarreiras": RESPOSTA_IFOOD, "gympass": RESPOSTA_WELLHUB})
        remoto = {(l["empresa"], l["id_vaga"]): l["remoto_explicito"] for l in linhas}
        self.assertEqual(remoto[("iFood", "101")], "não declarado")  # Osasco, Brasil
        self.assertEqual(remoto[("Wellhub", "101")], "não declarado")  # Brazil
        self.assertEqual(remoto[("iFood", "102")], "sim")  # Remoto - Brasil

    def test_somente_remoto(self):
        _, linhas, _ = self.rodar({"ifoodcarreiras": RESPOSTA_IFOOD, "gympass": RESPOSTA_WELLHUB},
                                  "--somente-remoto")
        self.assertEqual([l["id_vaga"] for l in linhas], ["102"])

    def test_falha_de_uma_fonte_e_reportada_e_nao_derruba_a_outra(self):
        erro = urllib.error.HTTPError("u", 404, "Not Found", None, None)
        code, linhas, rel = self.rodar({"ifoodcarreiras": RESPOSTA_IFOOD, "gympass": erro})
        self.assertEqual(code, 1)
        self.assertIn("[FALHA] Wellhub (gympass): HTTP 404 Not Found", rel)
        self.assertIn("INCOMPLETO", rel)
        self.assertEqual({l["empresa"] for l in linhas}, {"iFood"})

    def test_formato_inesperado_conta_como_falha(self):
        code, _, rel = self.rodar({"ifoodcarreiras": {"erro": "x"}, "gympass": ["lista"]})
        self.assertEqual(code, 2)
        self.assertEqual(rel.count("[FALHA]"), 2)
        self.assertIn("formato inesperado", rel)

    def test_falha_de_rede(self):
        erro = urllib.error.URLError("timed out")
        code, _, rel = self.rodar({"ifoodcarreiras": erro, "gympass": RESPOSTA_WELLHUB})
        self.assertEqual(code, 1)
        self.assertIn("[FALHA] iFood (ifoodcarreiras): rede: timed out", rel)


if __name__ == "__main__":
    unittest.main()
