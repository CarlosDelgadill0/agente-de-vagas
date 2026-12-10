"""Status "Reprovado": a negativa de uma candidatura, só a partir de "Aplicado".

Dados FICTÍCIOS, arquivos temporários, servidor em 127.0.0.1 numa porta livre.
"""

import unittest

import fila
from tests.test_em_espera import base
from tests.test_servidor import BaseServidor
from tests.test_vaga_por_link import AGORA


class TestMarcarReprovado(unittest.TestCase):
    def test_status_existe_entre_aplicado_e_descartado(self):
        s = fila.STATUS
        self.assertEqual(s.index("Reprovado"), s.index("Aplicado") + 1)
        self.assertEqual(s.index("Descartado"), s.index("Reprovado") + 1)

    def test_aplicado_vai_para_reprovado_e_e_contado(self):
        f, a, _ = base()
        f = fila.marcar(f, a, "Aplicado", "", AGORA)
        f = fila.marcar(f, a, "Reprovado", "negativa por e-mail", AGORA)
        self.assertEqual(f["vagas"][a]["status"], "Reprovado")
        self.assertEqual(fila.contagens(f)["Reprovado"], 1)
        fila.validar(f)

    def test_so_a_partir_de_aplicado(self):
        f, a, b = base()
        f = fila.marcar(f, b, "Em espera", "", AGORA)
        for k in (a, b):  # A revisar e Em espera
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "Aplicado"):
                fila.marcar(f, k, "Reprovado", "", AGORA)
        self.assertEqual(f["vagas"][a]["status"], "A revisar")

    def test_reprovado_pode_ser_salvo_de_novo_e_desfeito(self):
        f, a, _ = base()
        f = fila.marcar(f, a, "Aplicado", "", AGORA)
        f = fila.marcar(f, a, "Reprovado", "", AGORA)
        f = fila.marcar(f, a, "Reprovado", "nova nota", AGORA)  # editar a observação
        self.assertEqual(f["vagas"][a]["observacao"], "nova nota")
        f = fila.marcar(f, a, "Aplicado", "nova nota", AGORA)  # engano: volta
        self.assertEqual(f["vagas"][a]["status"], "Aplicado")

    def test_motivo_de_descarte_nao_vale_com_reprovado(self):
        f, a, _ = base()
        f = fila.marcar(f, a, "Aplicado", "", AGORA)
        with self.assertRaisesRegex(ValueError, "Descartado"):
            fila.marcar(f, a, "Reprovado", "", AGORA, motivo="Outro")


class TestPelaTela(BaseServidor):
    def test_reprovar_pela_rota_e_sobrevive_a_busca(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertIn("Reprovado", tela["status"])
        codigo, resp, _ = self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Reprovado",
                                                             "observacao": ""})
        self.assertEqual(codigo, 400)
        self.assertIn("Aplicado", resp["erro"])
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        codigo, tela, _ = self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Reprovado",
                                                             "observacao": "negativa"})
        self.assertEqual(codigo, 200)
        self.assertEqual(tela["contagens"]["Reprovado"], 1)
        self.agora = "2026-12-05T08:00:00-03:00"
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, "um:1")
        self.assertEqual((v["status"], v["observacao"]), ("Reprovado", "negativa"))


if __name__ == "__main__":
    unittest.main()
