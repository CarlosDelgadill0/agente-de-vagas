"""Etapa 8: status "Em espera" com vínculo opcional à vaga ou empresa aguardada.

Dados FICTÍCIOS, arquivos temporários, servidor em 127.0.0.1 numa porta livre.
"""

import json
import unittest

import fila
from tests.test_servidor import BaseServidor
from tests.test_vaga_por_link import AGORA, adicionar, coleta


def base():
    f, a, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/1", empresa="Empresa Um",
                        cargo="Head of Product")
    f, b, _ = adicionar(f, "https://exemplo.invalid/vaga/2", empresa="Empresa Um",
                        cargo="Product Manager", localidade="Bogotá")
    return f, a, b


class TestMarcarEmEspera(unittest.TestCase):
    def test_status_existe_e_e_contado(self):
        self.assertIn("Em espera", fila.STATUS)
        f, a, b = base()
        f = fila.marcar(f, b, "Em espera", "", AGORA)
        self.assertEqual(fila.contagens(f)["Em espera"], 1)
        self.assertIsNone(f["vagas"][b]["aguardando"])  # sem vínculo é válido
        fila.validar(f)

    def test_aguardando_outra_vaga_aparece_com_o_status_atual(self):
        f, a, b = base()
        f = fila.marcar(f, a, "Aplicado", "", AGORA)
        f = fila.marcar(f, b, "Em espera", "se não passar no Head", AGORA, aguardando={"vaga": a})
        self.assertEqual(f["vagas"][b]["aguardando"], {"vaga": a})
        info = {v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"]
        self.assertEqual(info, {"tipo": "vaga", "chave": a, "existe": True, "cargo": "Head of Product",
                                "empresa": "Empresa Um", "localidade": "", "status": "Aplicado"})
        f = fila.marcar(f, a, "Descartado", "", AGORA)  # a tela mostra o status novo
        info = {v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"]
        self.assertEqual(info["status"], "Descartado")
        fila.validar(f)

    def test_aguardando_empresa_normaliza_espacos(self):
        f, a, b = base()
        f = fila.marcar(f, b, "Em espera", "", AGORA, aguardando={"empresa": "  Empresa   Um "})
        self.assertEqual(f["vagas"][b]["aguardando"], {"empresa": "Empresa Um"})
        info = {v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"]
        self.assertEqual(info, {"tipo": "empresa", "empresa": "Empresa Um"})

    def test_vinculo_so_vale_com_em_espera(self):
        f, a, b = base()
        for status in ["A revisar", "Aplicado", "Descartado"]:
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "Em espera"):
                fila.marcar(f, b, status, "", AGORA, aguardando={"vaga": a})

    def test_sair_de_em_espera_apaga_o_vinculo_e_mantem_observacao(self):
        f, a, b = base()
        f = fila.marcar(f, b, "Em espera", "nota", AGORA, aguardando={"vaga": a})
        f = fila.marcar(f, b, "A revisar", "nota", AGORA)
        self.assertEqual((f["vagas"][b]["aguardando"], f["vagas"][b]["observacao"]), (None, "nota"))
        self.assertIsNone({v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"])

    def test_vinculos_invalidos_sao_recusados_sem_mudar_nada(self):
        f, a, b = base()
        ruins = [{"vaga": b}, {"vaga": "um:999"}, {"empresa": "   "}, {"outro": "x"},
                 {"vaga": a, "empresa": "Empresa Um"}, {"empresa": "Empresa Um", "vaga": a},
                 {"vaga": 5}, "Empresa Um", {"empresa": "x" * (fila.LIMITE_CAMPO + 1)}]
        for ag in ruins:
            with self.subTest(aguardando=ag), self.assertRaises(ValueError):
                fila.marcar(f, b, "Em espera", "", AGORA, aguardando=ag)
        self.assertEqual(f["vagas"][b]["status"], "A revisar")

    def test_validar_recusa_formato_ruim_e_aceita_fila_antiga(self):
        f, a, b = base()
        fila.validar(f)  # entradas sem o campo 'aguardando' (filas antigas) continuam válidas
        for ruim in [{"vaga": ""}, {"tipo": "vaga"}, "texto", ["x"]]:
            g = json.loads(json.dumps(f))
            g["vagas"][b]["aguardando"] = ruim
            with self.subTest(aguardando=ruim), self.assertRaises(fila.FilaInvalida):
                fila.validar(g)

    def test_vaga_aguardada_que_some_da_fila_e_avisada(self):
        f, a, b = base()
        f = fila.marcar(f, b, "Em espera", "", AGORA, aguardando={"vaga": a})
        del f["vagas"][a]
        info = {v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"]
        self.assertEqual(info, {"tipo": "vaga", "chave": a, "existe": False})


class TestColeta(unittest.TestCase):
    def juntar(self, f, links_ids):
        finais, av, rel, sit = coleta(links_ids)
        return fila.juntar(f, finais, av, set(), rel, sit, "2026-12-08T09:00:00-03:00")

    def test_atualizar_preserva_em_espera_e_vinculo(self):
        f = self.juntar(fila.vazia(), [(1, "https://exemplo.invalid/a/1"), (2, "https://exemplo.invalid/a/2")])
        f = fila.marcar(f, "um:1", "Aplicado", "", AGORA)
        f = fila.marcar(f, "um:2", "Em espera", "nota", AGORA, aguardando={"vaga": "um:1"})
        f = self.juntar(f, [(1, "https://exemplo.invalid/a/1"), (2, "https://exemplo.invalid/a/2")])
        e = f["vagas"]["um:2"]
        self.assertEqual((e["status"], e["aguardando"], e["observacao"]), ("Em espera", {"vaga": "um:1"}, "nota"))

    def test_vaga_manual_aguardada_que_vira_da_fonte_continua_apontada(self):
        f, a, b = base()  # a = vaga/1 adicionada por link
        f = fila.marcar(f, b, "Em espera", "", AGORA, aguardando={"vaga": a})
        f = self.juntar(f, [(1, "https://exemplo.invalid/vaga/1")])
        self.assertNotIn(a, f["vagas"])
        self.assertEqual(f["vagas"][b]["aguardando"], {"vaga": "um:1"})
        info = {v["chave"]: v for v in fila.listar(f)}[b]["aguardando_info"]
        self.assertTrue(info["existe"])
        fila.validar(f)


class TestPelaTela(BaseServidor):
    def test_marcar_em_espera_reabrir_e_atualizar(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertIn("Em espera", tela["status"])
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        codigo, tela, _ = self.pedir("POST", "/api/marcar", {"chave": "um:2", "status": "Em espera",
                                                             "observacao": "depois do um:1",
                                                             "aguardando": {"vaga": "um:1"}})
        self.assertEqual(codigo, 200)
        self.assertEqual(self.status_de(tela, "um:2")["aguardando_info"]["status"], "Aplicado")
        self.desligar()
        self.ligar()
        self.agora = "2026-12-05T08:00:00-03:00"
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, "um:2")
        self.assertEqual((v["status"], v["aguardando"], v["observacao"]),
                         ("Em espera", {"vaga": "um:1"}, "depois do um:1"))
        self.assertEqual(tela["contagens"]["Em espera"], 1)

    def test_vinculo_invalido_e_recusado_pela_rota(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        codigo, resp, _ = self.pedir("POST", "/api/marcar", {"chave": "um:2", "status": "Aplicado",
                                                             "observacao": "", "aguardando": {"vaga": "um:1"}})
        self.assertEqual(codigo, 400)
        self.assertIn("Em espera", resp["erro"])
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:2")["status"], "A revisar")


if __name__ == "__main__":
    unittest.main()
