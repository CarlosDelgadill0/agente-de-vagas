"""Etapa 6: resumo diário (resumo.py + opção --resumo).

Todos os dados aqui são FICTÍCIOS. Roda o fluxo completo com respostas locais (sem rede)
e arquivos temporários.
"""

import csv
import io
import json
import os
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import agente_vagas
import conectores
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso

FONTES = [conectores.Fonte("Empresa Um", "greenhouse", "um", chave="um"),
          conectores.Fonte("Empresa Bloqueada", "greenhouse", "bloq", chave="bloq")]


def job(i, desc="&lt;p&gt;Evoluir o marketplace e as assinaturas.&lt;/p&gt;",
        titulo="Senior Product Manager"):
    return {"id": i, "title": f"{titulo} {i}", "location": {"name": "Brasil"},
            "absolute_url": f"https://exemplo.invalid/vaga/{i}", "content": desc}


# 7 elegíveis + 1 vetada por salário na Empresa Um; 1 vetada por contratante na bloqueada.
UM = {"jobs": [job(i) for i in range(1, 8)]
      + [job(8, "&lt;p&gt;Salário R$ 5.000 por mês, CLT.&lt;/p&gt;")]}
BLOQ = {"jobs": [{"id": 50, "title": "Product Manager", "location": {"name": "Brasil"},
                  "absolute_url": "https://exemplo.invalid/bloq/50",
                  "content": "&lt;p&gt;Marketplace e assinaturas.&lt;/p&gt;"}]}

PRIMEIRA = "2026-12-04T10:00:00-03:00"
SEGUNDA = "2026-12-05T08:00:00-03:00"


class BaseResumo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.crit = os.path.join(self.d, "criterios.json")
        with open(self.crit, "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f, ensure_ascii=False)
        self.csv = os.path.join(self.d, "v.csv")
        self.estado = os.path.join(self.d, "e.json")
        self.resumo = os.path.join(self.d, "resumo.md")

    def tearDown(self):
        self.tmp.cleanup()

    def rodar(self, respostas, agora=PRIMEIRA, extra=None, csv_=None, estado=None, resumo=None):
        args = ["--saida", csv_ or self.csv, "--estado", estado or self.estado]
        args += (["--criterios", self.crit, "--resumo", resumo or self.resumo] if extra is None
                 else extra)
        err, out = io.StringIO(), io.StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            code = agente_vagas.main(args, buscar=buscar_falso(respostas), agora=agora, fontes=FONTES)
        texto = ""
        if os.path.exists(self.resumo):
            with open(self.resumo, encoding="utf-8") as f:
                texto = f.read()
        return code, texto, err.getvalue() + out.getvalue()


class TestResumo(BaseResumo):

    def test_primeira_execucao_avisa_referencia_e_nada_e_novo(self):
        code, r, saida = self.rodar({"um": UM, "bloq": BLOQ})
        self.assertEqual(code, 0)
        self.assertTrue(r.startswith("# Vagas para preparar — 04/12/2026 10:00"))
        self.assertIn("ℹ Primeira consulta de Empresa Um, Empresa Bloqueada: referência criada", r)
        self.assertIn("## Vagas para preparar (referência inicial) (5)", r)
        self.assertNotIn("Novas desde", r)
        self.assertNotIn("RESULTADO PARCIAL", r)
        self.assertIn(f"Resumo: {self.resumo}", saida)

    def test_zero_novas_com_vagas_ja_vistas(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        code, r, _ = self.rodar({"um": UM, "bloq": BLOQ}, agora=SEGUNDA)
        self.assertEqual(code, 0)
        self.assertIn("## Novas desde a última consulta bem-sucedida (0)", r)
        self.assertIn("Nenhuma vaga nova elegível desde a última consulta.", r)
        self.assertIn("## Boas vagas já vistas (5)", r)
        self.assertNotIn("Primeira consulta", r)
        self.assertNotIn("RESULTADO PARCIAL", r)

    def test_falha_parcial_avisa_no_topo_e_nao_vira_nenhuma_novidade(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        erro = urllib.error.HTTPError("u", 503, "Service Unavailable", None, None)
        code, r, _ = self.rodar({"um": erro, "bloq": BLOQ}, agora=SEGUNDA)
        self.assertEqual(code, 1)
        linhas = r.splitlines()
        self.assertTrue(linhas[2].startswith("⚠ RESULTADO PARCIAL: Empresa Um falhou"))
        self.assertIn("NÃO", r.split("## ")[0])  # aviso vem antes de qualquer seção
        self.assertIn("Nenhuma vaga nova elegível desde a última consulta nas fontes que responderam.", r)
        self.assertIn("Empresa Um FALHOU", r)

    def test_vetadas_fora_da_lista_e_so_na_contagem(self):
        _, r, _ = self.rodar({"um": UM, "bloq": BLOQ})
        self.assertNotIn("https://exemplo.invalid/vaga/8", r)
        self.assertNotIn("https://exemplo.invalid/bloq/50", r)
        self.assertIn("Vetadas: 2 (1 salário abaixo do mínimo, 1 empresa bloqueada) — fora da lista", r)
        self.assertIn("Vagas de Produto: 9 · elegíveis: 7 · no resumo: 5 · fora do limite: 2", r)

    def test_bloco_da_vaga_tem_empresa_cargo_link_motivos_e_pendencias(self):
        _, r, _ = self.rodar({"um": UM, "bloq": BLOQ})
        self.assertIn("1. Empresa Um | Senior Product Manager", r)
        self.assertIn("   https://exemplo.invalid/vaga/", r)
        self.assertIn("   Por que: ", r)
        self.assertIn("   A confirmar: ", r)
        self.assertEqual(r.count("   Por que: "), 5)

    def forca_no_csv(self, id_vaga):
        with open(self.csv, encoding="utf-8-sig", newline="") as f:
            return {l["id_vaga"]: l["forca"] for l in csv.DictReader(f)}[id_vaga]

    def test_nova_fraca_nao_tira_ja_vista_forte_do_top_5(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        um2 = {"jobs": UM["jobs"] + [job(9, "&lt;p&gt;Cuidar do roadmap.&lt;/p&gt;")]}
        _, r, _ = self.rodar({"um": um2, "bloq": BLOQ}, agora=SEGUNDA)
        self.assertEqual(self.forca_no_csv("9"), "baixa")
        self.assertEqual(self.forca_no_csv("1"), "alta")
        self.assertNotIn("vaga/9", r)  # nova, mas abaixo do top 5 na ordem de preparo
        self.assertIn("## Novas desde a última consulta bem-sucedida (0)", r)
        self.assertIn("+ 1 vaga(s) nova(s) elegível(is) abaixo do top 5", r)
        self.assertNotIn("Nenhuma vaga nova elegível", r)  # existe nova, só não entrou no top
        self.assertIn("## Boas vagas já vistas (5)", r)
        for i in range(1, 6):
            self.assertIn(f"vaga/{i}\n", r)

    def test_secoes_so_organizam_a_exibicao_do_top_5(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        # Nova mais forte (bônus de IA): sobe no ranking e entra no top 5 por isso.
        forte = "&lt;p&gt;Evoluir o marketplace e as assinaturas com LLM.&lt;/p&gt;"
        um2 = {"jobs": UM["jobs"] + [job(11, forte)]}
        _, r, _ = self.rodar({"um": um2, "bloq": BLOQ}, agora=SEGUNDA)
        self.assertIn("## Novas desde a última consulta bem-sucedida (1)", r)
        self.assertIn("## Boas vagas já vistas (4)", r)
        self.assertIn("1. Empresa Um | Senior Product Manager 11", r)
        self.assertNotIn("vaga/5\n", r)  # a 5ª já vista saiu porque a nova ficou acima dela
        self.assertNotIn("abaixo do top 5", r)

    def test_falha_ao_gravar_resumo_preserva_referencia_e_vaga_segue_nova(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        with open(self.estado, "rb") as f:
            antes = f.read()
        forte = "&lt;p&gt;Evoluir o marketplace e as assinaturas com LLM.&lt;/p&gt;"
        um2 = {"jobs": UM["jobs"] + [job(11, forte)]}
        invalido = os.path.join(self.d, "pasta_que_nao_existe", "resumo.md")
        code, _, saida = self.rodar({"um": um2, "bloq": BLOQ}, agora=SEGUNDA, resumo=invalido)
        self.assertEqual(code, 5)
        self.assertIn("[ERRO] não foi possível gravar o resumo", saida)
        self.assertIn("NÃO foi atualizada", saida)
        with open(self.estado, "rb") as f:
            self.assertEqual(f.read(), antes)  # referência intacta, byte a byte
        # Nova tentativa, agora com caminho válido: a vaga 11 ainda aparece como nova.
        code, r, _ = self.rodar({"um": um2, "bloq": BLOQ}, agora="2026-12-05T09:00:00-03:00")
        self.assertEqual(code, 0)
        self.assertIn("## Novas desde a última consulta bem-sucedida (1)", r)
        self.assertIn("vaga/11\n", r)
        self.assertLess(r.index("vaga/11"), r.index("## Boas vagas"))

    def test_falha_ao_gravar_mantem_resumo_anterior_e_nao_deixa_tmp(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        with open(self.resumo, encoding="utf-8") as f:
            anterior = f.read()
        with mock.patch("resumo.os.replace", side_effect=OSError("disco cheio")):
            code, r, _ = self.rodar({"um": UM, "bloq": BLOQ}, agora=SEGUNDA)
        self.assertEqual(code, 5)
        self.assertEqual(r, anterior)
        self.assertFalse(os.path.exists(self.resumo + ".tmp"))

    def test_resumo_sem_criterios_para_antes_de_tudo(self):
        code, r, saida = self.rodar({"um": UM, "bloq": BLOQ}, extra=["--resumo", self.resumo])
        self.assertEqual(code, 4)
        self.assertIn("--resumo precisa de --criterios", saida)
        self.assertEqual(r, "")
        self.assertFalse(os.path.exists(self.csv))
        self.assertFalse(os.path.exists(self.estado))

    def test_csv_identico_com_ou_sem_resumo(self):
        self.rodar({"um": UM, "bloq": BLOQ})
        sem_csv, sem_estado = os.path.join(self.d, "sem.csv"), os.path.join(self.d, "sem.json")
        self.rodar({"um": UM, "bloq": BLOQ}, extra=["--criterios", self.crit],
                   csv_=sem_csv, estado=sem_estado)
        with open(self.csv, "rb") as a, open(sem_csv, "rb") as b:
            self.assertEqual(a.read(), b.read())
        with open(self.estado, "rb") as a, open(sem_estado, "rb") as b:
            self.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
