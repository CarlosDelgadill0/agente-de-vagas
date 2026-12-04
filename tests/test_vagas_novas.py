"""Vagas novas desde a última consulta bem-sucedida de cada fonte (sem rede)."""

import json
import os
import unittest
import urllib.error

import novidades
from tests.test_agente import BaseFluxo

T1 = "2026-12-04T10:00:00-03:00"
T2 = "2026-12-05T10:00:00-03:00"
T3 = "2026-12-06T10:00:00-03:00"


def job(board, id_, titulo, local="Brasil"):
    return {"id": id_, "title": titulo, "location": {"name": local},
            "absolute_url": f"https://job-boards.greenhouse.io/{board}/jobs/{id_}"}


IFOOD_V1 = {"jobs": [job("ifoodcarreiras", 101, "Senior Product Manager"),
                     job("ifoodcarreiras", 103, "Product Designer")]}
IFOOD_V2 = {"jobs": IFOOD_V1["jobs"] + [job("ifoodcarreiras", 104, "Gerente de Produto"),
                                        job("ifoodcarreiras", 105, "Product Designer II")]}
WELLHUB_V1 = {"jobs": [job("gympass", 201, "Staff Product Manager", "Brazil (Remote)")]}
WELLHUB_V2 = {"jobs": WELLHUB_V1["jobs"] + [job("gympass", 202, "Group Product Manager")]}
FALHA_404 = urllib.error.HTTPError("u", 404, "Not Found", None, None)


def novas(linhas):
    return [(l["empresa"], l["id_vaga"]) for l in linhas if l["nova"] == "sim"]


class TestVagasNovas(BaseFluxo, unittest.TestCase):
    def ler_estado(self):
        with open(self.estado, encoding="utf-8") as f:
            return json.load(f)

    # 1) Primeira execução: salva referência, não marca nada como novo
    def test_primeira_execucao_salva_referencia_sem_marcar_novas(self):
        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V1}, agora=T1)
        self.assertEqual(code, 0)
        self.assertEqual(len(linhas), 2)            # CSV completo continua igual
        self.assertEqual(novas(linhas), [])         # nada é "novo" na 1ª vez
        self.assertIn("referência inicial salva", saida)
        self.assertIn("nada a comparar", saida)
        estado = self.ler_estado()
        # referência guarda TODAS as vagas lidas (inclusive o Designer), não só Produto
        self.assertEqual(estado["fontes"]["ifoodcarreiras"]["ids"], ["101", "103"])
        self.assertEqual(estado["fontes"]["gympass"]["consultado_em"], T1)

    # 2) Vaga nova aparece marcada, e só se for de Produto aparece na lista
    def test_vaga_nova_e_marcada_e_listada(self):
        self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V1}, agora=T1)
        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V1}, agora=T2)
        self.assertEqual(code, 0)
        self.assertEqual(novas(linhas), [("iFood", "104")])
        self.assertEqual(len(linhas), 3)  # 101, 104 (iFood) + 201 (Wellhub): CSV completo
        self.assertIn("2 vagas novas no board, 1 de Produto", saida)  # 105 é Designer
        self.assertIn("=== Vagas novas de Produto (1) ===", saida)
        self.assertIn("https://job-boards.greenhouse.io/ifoodcarreiras/jobs/104", saida)

    # 3) Vaga repetida não volta a ser nova
    def test_vaga_repetida_nao_e_nova(self):
        self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V1}, agora=T1)
        self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V1}, agora=T2)  # 104 nova aqui
        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V1}, agora=T3)
        self.assertEqual(code, 0)
        self.assertEqual(novas(linhas), [])  # 104 já estava na consulta de T2
        self.assertIn("Nenhuma vaga nova de Produto", saida)

    # 4) Falha parcial: preserva a referência da fonte que falhou
    def test_falha_parcial_preserva_referencia_da_fonte(self):
        self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V1}, agora=T1)

        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": FALHA_404}, agora=T2)
        self.assertEqual(code, 1)
        self.assertEqual(novas(linhas), [("iFood", "104")])  # a fonte que funcionou segue normal
        self.assertIn("[FALHA] Wellhub (gympass): HTTP 404 Not Found", saida)
        self.assertIn("referência anterior preservada (consulta de 2026-12-04 10:00)", saida)
        wellhub = self.ler_estado()["fontes"]["gympass"]
        self.assertEqual(wellhub, {"empresa": "Wellhub", "consultado_em": T1, "ids": ["201"]})

        # Quando o Wellhub volta, compara com a ÚLTIMA CONSULTA BEM-SUCEDIDA (T1), não com T2
        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V2}, agora=T3)
        self.assertEqual(code, 0)
        self.assertEqual(novas(linhas), [("Wellhub", "202")])
        self.assertIn("comparado com a consulta de 2026-12-04 10:00", saida)

    def test_fonte_que_falha_na_primeira_vez_vira_referencia_quando_volta(self):
        _, _, saida = self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": FALHA_404}, agora=T1)
        self.assertIn("ainda sem referência", saida)
        self.assertNotIn("gympass", self.ler_estado()["fontes"])
        _, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V2}, agora=T2)
        self.assertEqual(novas(linhas), [])  # 1ª consulta bem-sucedida do Wellhub = referência
        self.assertIn("referência inicial salva (2 vagas)", saida)

    # 5) Retorno vazio: vagas -> zero -> mesmas vagas. Na volta, nada é anunciado como novo.
    def test_retorno_vazio_preserva_referencia_e_volta_sem_novas(self):
        self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V1}, agora=T1)

        code, linhas, saida = self.rodar({"ifoodcarreiras": {"jobs": []}, "gympass": WELLHUB_V1},
                                         agora=T2)
        self.assertEqual(code, 1)  # resposta vazia suspeita conta como problema
        self.assertIn("[AVISO] iFood (ifoodcarreiras): respondeu com 0 vagas válidas, "
                      "mas a última consulta válida tinha 4", saida)
        self.assertIn("resposta vazia ignorada", saida)
        self.assertIn("o CSV está INCOMPLETO", saida)
        self.assertEqual(novas(linhas), [])
        ifood = self.ler_estado()["fontes"]["ifoodcarreiras"]
        self.assertEqual(ifood["consultado_em"], T1)                   # não avançou
        self.assertEqual(ifood["ids"], ["101", "103", "104", "105"])   # lista válida intacta

        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V2, "gympass": WELLHUB_V1},
                                         agora=T3)
        self.assertEqual(code, 0)
        self.assertEqual(novas(linhas), [])  # nenhuma vaga antiga anunciada como nova
        self.assertIn("comparado com a consulta de 2026-12-04 10:00: 0 vagas novas no board", saida)
        self.assertNotIn("[AVISO]", saida)

    def test_fonte_sem_vagas_desde_o_inicio_nao_gera_aviso(self):
        self.rodar({"ifoodcarreiras": {"jobs": []}, "gympass": WELLHUB_V1}, agora=T1)
        code, _, saida = self.rodar({"ifoodcarreiras": {"jobs": []}, "gympass": WELLHUB_V1}, agora=T2)
        self.assertEqual(code, 0)
        self.assertNotIn("[AVISO]", saida)

    def test_referencia_corrompida_para_sem_alterar_nada(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            f.write("{isto não é json")
        code, linhas, saida = self.rodar({"ifoodcarreiras": IFOOD_V1, "gympass": WELLHUB_V1})
        self.assertEqual(code, 3)
        self.assertIn("referência inválida", saida)
        self.assertEqual(linhas, [])  # nem o CSV foi gerado
        with open(self.estado, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{isto não é json")


class TestComparar(unittest.TestCase):
    """Testes diretos da função pura novidades.comparar."""

    def test_mesmo_id_em_outra_empresa_e_novo(self):
        estado = {"versao": 1, "fontes": {
            "ifoodcarreiras": {"empresa": "iFood", "consultado_em": T1, "ids": ["101"]},
            "gympass": {"empresa": "Wellhub", "consultado_em": T1, "ids": []},
        }}
        vagas = [{"empresa": "iFood", "id": 101}, {"empresa": "Wellhub", "id": 101}]
        relatorio = [{"empresa": "iFood", "token": "ifoodcarreiras", "ok": True},
                     {"empresa": "Wellhub", "token": "gympass", "ok": True}]
        chaves, _, _ = novidades.comparar(vagas, relatorio, estado, T2)
        self.assertEqual(chaves, {("Wellhub", "101")})

    def test_nao_modifica_o_estado_recebido(self):
        estado = {"versao": 1, "fontes": {
            "ifoodcarreiras": {"empresa": "iFood", "consultado_em": T1, "ids": ["101"]}}}
        antes = json.dumps(estado, sort_keys=True)
        novidades.comparar([{"empresa": "iFood", "id": 999}],
                           [{"empresa": "iFood", "token": "ifoodcarreiras", "ok": True}], estado, T2)
        self.assertEqual(json.dumps(estado, sort_keys=True), antes)

    def test_estado_com_formato_errado_e_rejeitado(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "e.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump({"fontes": {"x": {"ids": "não é lista"}}}, f)
            with self.assertRaises(novidades.EstadoInvalido):
                novidades.carregar_estado(caminho)


if __name__ == "__main__":
    unittest.main()
