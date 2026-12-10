"""Recomendação de currículo por vaga (curriculos.py) e a etiqueta na tela.

Configuração do modelo FICTÍCIO (curriculos.exemplo.json) e empresas inventadas.
"""

import json
import os
import tempfile
import unittest

import curriculos
from tests.test_servidor import BaseServidor
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import FONTES

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXEMPLO = os.path.join(RAIZ, "curriculos.exemplo.json")


def cfg():
    return curriculos.carregar(EXEMPLO)


class TestRecomendar(unittest.TestCase):
    def test_palavra_do_cargo_na_ordem_do_arquivo(self):
        r = curriculos.recomendar({"cargo": "Product Lead, Agentic Payments Platform", "empresa": "X"}, cfg())
        self.assertEqual((r["id"], r["por"]), ("1", "cargo: «payments»"))  # 1 vem antes de 3
        r = curriculos.recomendar({"cargo": "Product Manager, API Platform", "empresa": "X"}, cfg())
        self.assertEqual(r["id"], "3")

    def test_palavra_inteira_e_sem_acento(self):
        # "ai" não casa dentro de "Retail"; "Integração" sem acento ainda casaria "integracao".
        r = curriculos.recomendar({"cargo": "Retail Product Manager", "empresa": "X"}, cfg())
        self.assertEqual(r["id"], "2")  # padrão

    def test_empresa_quando_o_cargo_nao_diz_nada(self):
        r = curriculos.recomendar({"cargo": "Senior Product Manager", "empresa": "fintech exemplo"}, cfg())
        self.assertEqual((r["id"], r["por"]), ("1", "empresa: fintech exemplo"))

    def test_padrao_e_sem_configuracao(self):
        r = curriculos.recomendar({"cargo": "Product Manager", "empresa": "Outra"}, cfg())
        self.assertTrue(r["por"].startswith("padrão"))
        self.assertIsNone(curriculos.recomendar({"cargo": "Payments"}, None))

    def test_arquivo_ausente_e_invalido(self):
        self.assertIsNone(curriculos.carregar(os.path.join(RAIZ, "nao-existe.json")))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            for conteudo in ["{", json.dumps({"categorias": []}),
                             json.dumps({"padrao": "9", "categorias": [{"id": "1", "nome": "a"}]})]:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(conteudo)
                with self.subTest(conteudo=conteudo[:20]), self.assertRaises(curriculos.CurriculosInvalidos):
                    curriculos.carregar(p)


class TestEtiquetaNaTela(BaseServidor):
    def ligar_com(self, config):
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=FONTES, relogio=lambda: self.agora, config_curriculos=config)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        import threading
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_cada_vaga_leva_a_recomendacao_sem_gravar_na_fila(self):
        self.ligar_com(cfg())
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertTrue(tela["vagas"])
        self.assertTrue(all(v["curriculo"]["id"] in {"1", "2", "3"} for v in tela["vagas"]))
        self.assertNotIn(b'"curriculo"', self.ler("fila_status.json"))

    def test_sem_configuracao_nao_ha_etiqueta(self):
        self.ligar_com(None)
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertTrue(all(v["curriculo"] is None for v in tela["vagas"]))


if __name__ == "__main__":
    unittest.main()
