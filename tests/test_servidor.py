"""Etapa 7: tela local (servidor.py) testada por HTTP de verdade, em 127.0.0.1 e porta livre.

Dados FICTÍCIOS, sem rede externa (a busca é falsa), arquivos temporários.
"""

import http.client
import io
import json
import os
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import agente_vagas
import fila
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import BLOQ, FONTES, UM, job

FORTE = "&lt;p&gt;Evoluir o marketplace e as assinaturas com LLM.&lt;/p&gt;"


class BaseServidor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.agora = "2026-12-04T10:00:00-03:00"
        self.respostas = {"um": UM, "bloq": BLOQ}
        self.srv = None

    def tearDown(self):
        self.desligar()
        self.tmp.cleanup()

    def ligar(self):
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=FONTES, relogio=lambda: self.agora)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def desligar(self):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()
            self.srv = None

    def pedir(self, metodo, caminho, corpo=None, tela=True, host=None):
        con = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        cab = {"Host": host or f"127.0.0.1:{self.porta}"}
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode("utf-8")
            cab["Content-Type"] = "application/json"
            if tela:
                cab["X-Fila-Vagas"] = "1"
        con.request(metodo, caminho, body=dados, headers=cab)
        r = con.getresponse()
        texto = r.read().decode("utf-8")
        con.close()
        corpo_resp = json.loads(texto) if r.getheader("Content-Type", "").startswith("application/json") else texto
        return r.status, corpo_resp, r

    def status_de(self, tela, k):
        return {v["chave"]: v for v in tela["vagas"]}[k]

    def ler(self, nome):
        with open(os.path.join(self.d, nome), "rb") as f:
            return f.read()


class TestServidor(BaseServidor):

    def test_pagina_abre_sem_nada_externo(self):
        self.ligar()
        codigo, html, r = self.pedir("GET", "/")
        self.assertEqual(codigo, 200)
        self.assertIn("Fila de vagas", html)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        self.assertNotIn("http://", html.replace("http://127.0.0.1", ""))
        self.assertNotIn("<script src", html)

    def test_sem_fila_e_sem_csv_comeca_vazia_e_pede_atualizar(self):
        self.ligar()
        codigo, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(codigo, 200)
        self.assertEqual((tela["vagas"], tela["ultima_busca"]), ([], None))
        self.assertFalse(os.path.exists(os.path.join(self.d, "fila_status.json")))

    def test_primeira_carga_usa_o_csv_ja_coletado(self):
        crit = os.path.join(self.d, "crit.json")
        with open(crit, "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f, ensure_ascii=False)
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            agente_vagas.main(["--saida", os.path.join(self.d, "vagas_produto.csv"),
                               "--estado", os.path.join(self.d, "estado_vagas.json"),
                               "--criterios", crit],
                              buscar=buscar_falso(self.respostas), agora=self.agora, fontes=FONTES)
        self.ligar()
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(len(tela["vagas"]), 7)
        self.assertEqual(tela["contagens"], {"A revisar": 7, "Em espera": 0, "Aplicado": 0, "Reprovado": 0, "Descartado": 0})
        self.assertEqual(tela["ultima_busca"]["origem"], "csv")
        self.assertTrue(os.path.exists(os.path.join(self.d, "fila_status.json")))

    def test_marcar_fechar_reabrir_e_atualizar_sem_perder_o_status(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertTrue(tela["ultima_busca"]["completa"])
        self.assertEqual([v["chave"] for v in tela["vagas"]][:3], ["um:1", "um:2", "um:3"])
        codigo, tela, _ = self.pedir("POST", "/api/marcar", {"chave": "um:2", "status": "Aplicado",
                                                             "observacao": "enviei dia 4"})
        self.assertEqual(codigo, 200)
        self.assertEqual(tela["contagens"]["Aplicado"], 1)
        # "Fechar a tela": desliga o servidor e liga outro, lendo só o arquivo.
        self.desligar()
        self.ligar()
        _, tela, _ = self.pedir("GET", "/api/fila")
        v = self.status_de(tela, "um:2")
        self.assertEqual((v["status"], v["observacao"]), ("Aplicado", "enviei dia 4"))
        # Atualizar a busca, com uma vaga nova: a marcação continua.
        self.agora = "2026-12-05T08:00:00-03:00"
        self.respostas = {"um": {"jobs": UM["jobs"] + [job(11, FORTE)]}, "bloq": BLOQ}
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertEqual(self.status_de(tela, "um:2")["status"], "Aplicado")
        self.assertEqual(self.status_de(tela, "um:11")["status"], "A revisar")
        self.assertTrue(self.status_de(tela, "um:11")["nova"])

    def test_fonte_que_falha_aparece_na_tela_e_marcacoes_ficam(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Descartado", "observacao": ""})
        self.respostas = {"um": urllib.error.URLError("timed out"), "bloq": BLOQ}
        self.agora = "2026-12-05T08:00:00-03:00"
        codigo, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertEqual(codigo, 200)
        self.assertFalse(tela["ultima_busca"]["completa"])
        self.assertEqual(tela["ultima_busca"]["problemas"][0]["empresa"], "Empresa Um")
        self.assertEqual(len(tela["vagas"]), 7)
        self.assertEqual(self.status_de(tela, "um:1")["status"], "Descartado")
        self.assertEqual(self.status_de(tela, "um:3")["situacao_busca"], "fonte_falhou")

    def test_falha_ao_gravar_a_fila_preserva_marcacoes_e_referencia(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": "um:4", "status": "Aplicado", "observacao": ""})
        estado_antes, fila_antes = self.ler("estado_vagas.json"), self.ler("fila_status.json")
        self.respostas = {"um": {"jobs": UM["jobs"] + [job(11, FORTE)]}, "bloq": BLOQ}
        self.agora = "2026-12-05T08:00:00-03:00"
        with mock.patch("fila.os.replace", side_effect=OSError("arquivo travado")):
            codigo, resp, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertEqual(codigo, 500)
        self.assertIn("Não foi possível gravar a fila", resp["erro"])
        self.assertEqual(self.ler("estado_vagas.json"), estado_antes)
        self.assertEqual(self.ler("fila_status.json"), fila_antes)
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:4")["status"], "Aplicado")
        # Nova tentativa: a vaga 11 ainda aparece como nova.
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertTrue(self.status_de(tela, "um:11")["nova"])

    def test_falha_ao_salvar_marcacao_mantem_a_anterior(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        with mock.patch("fila.os.replace", side_effect=OSError("arquivo travado")):
            codigo, resp, _ = self.pedir("POST", "/api/marcar",
                                         {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        self.assertEqual(codigo, 500)
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:1")["status"], "A revisar")

    def test_pedidos_de_fora_da_tela_sao_recusados(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        marcar = {"chave": "um:1", "status": "Descartado", "observacao": ""}
        self.assertEqual(self.pedir("POST", "/api/marcar", marcar, tela=False)[0], 403)
        self.assertEqual(self.pedir("POST", "/api/marcar", marcar, host="evil.example:80")[0], 403)
        self.assertEqual(self.pedir("GET", "/api/fila", host="evil.example")[0], 403)
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:1")["status"], "A revisar")

    def test_recusa_chega_mesmo_com_corpo_grande(self):
        # Sem ler o corpo antes de recusar, o Windows cortava a conexão e o cliente perdia a
        # resposta (WinError 10053): com 300 KB, em cerca de 2 de cada 3 pedidos.
        self.ligar()
        grande = {"chave": "um:1", "status": "Descartado", "observacao": "x" * 300_000}
        for _ in range(5):
            self.assertEqual(self.pedir("POST", "/api/marcar", grande, tela=False)[0], 403)
            self.assertEqual(self.pedir("POST", "/api/marcar", grande, host="evil.example:80")[0], 403)
            self.assertEqual(self.pedir("POST", "/api/marcar", grande)[:2],
                             (400, {"erro": "pedido inválido"}))
        self.assertFalse(os.path.exists(os.path.join(self.d, "fila_status.json")))

    def test_conexao_parada_nao_prende_a_tela(self):
        # O servidor atende um pedido por vez e lê o corpo antes de responder: um pedido que
        # anuncia um corpo e não o manda é largado depois de ESPERA_CONEXAO segundos.
        with mock.patch.object(servidor, "ESPERA_CONEXAO", 0.5):
            self.ligar()
        for tela in [False, True]:
            with self.subTest(tela=tela):
                parada = socket.create_connection(("127.0.0.1", self.porta), timeout=10)
                try:
                    parada.sendall((f"POST /api/marcar HTTP/1.1\r\nHost: 127.0.0.1:{self.porta}\r\n"
                                    "Content-Type: application/json\r\n"
                                    + ("X-Fila-Vagas: 1\r\n" if tela else "")
                                    + "Content-Length: 100\r\n\r\n").encode())
                    inicio = time.monotonic()
                    self.assertEqual(self.pedir("GET", "/api/fila")[0], 200)
                    self.assertLess(time.monotonic() - inicio, 5)
                finally:
                    parada.close()

    def test_status_invalido_e_recusado(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        codigo, resp, _ = self.pedir("POST", "/api/marcar",
                                     {"chave": "um:1", "status": "Enviado", "observacao": ""})
        self.assertEqual(codigo, 400)
        self.assertIn("status inválido", resp["erro"])

    def test_descartar_com_motivo_reabrir_atualizar_e_voltar(self):
        self.ligar()
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertIn("Vaga duplicada", tela["motivos_descarte"])
        self.pedir("POST", "/api/atualizar", {})
        codigo, _, _ = self.pedir("POST", "/api/marcar", {"chave": "um:3", "status": "Descartado",
                                                          "observacao": "igual à um:2",
                                                          "motivo": "Vaga duplicada"})
        self.assertEqual(codigo, 200)
        self.desligar()
        self.ligar()
        self.agora = "2026-12-05T08:00:00-03:00"
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, "um:3")
        self.assertEqual((v["status"], v["motivo_descarte"], v["observacao"]),
                         ("Descartado", "Vaga duplicada", "igual à um:2"))
        _, tela, _ = self.pedir("POST", "/api/marcar", {"chave": "um:3", "status": "A revisar",
                                                        "observacao": "igual à um:2"})
        v = self.status_de(tela, "um:3")
        self.assertEqual((v["status"], v["motivo_descarte"], v["observacao"]),
                         ("A revisar", None, "igual à um:2"))

    def test_motivo_invalido_e_recusado(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        codigo, resp, _ = self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Descartado",
                                                             "observacao": "", "motivo": "inventado"})
        self.assertEqual(codigo, 400)
        self.assertIn("motivo de descarte inválido", resp["erro"])
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:1")["status"], "A revisar")

    def rodar_main(self, porta):
        crit = os.path.join(self.d, "crit.json")
        with open(crit, "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f, ensure_ascii=False)
        err = io.StringIO()
        with redirect_stderr(err), mock.patch("servidor.webbrowser.open") as abrir:
            codigo = servidor.main(["--dados", self.d, "--criterios", crit, "--porta", str(porta)])
        return codigo, err.getvalue(), abrir

    def test_segundo_clique_com_a_tela_aberta_so_abre_o_navegador(self):
        self.ligar()
        codigo, saida, abrir = self.rodar_main(self.porta)
        self.assertEqual(codigo, 0)
        self.assertIn("já está aberta", saida)
        abrir.assert_called_once_with(f"http://127.0.0.1:{self.porta}")

    def test_porta_ocupada_por_outro_programa_e_erro(self):
        import socket
        outro = socket.socket()
        outro.bind(("127.0.0.1", 0))
        outro.listen(1)
        try:
            codigo, saida, abrir = self.rodar_main(outro.getsockname()[1])
        finally:
            outro.close()
        self.assertEqual(codigo, 1)
        self.assertIn("não foi possível usar a porta", saida)
        abrir.assert_not_called()

    def test_fila_ilegivel_impede_abrir_sem_sobrescrever(self):
        caminho = os.path.join(self.d, "fila_status.json")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("{ quebrado")
        with self.assertRaises(fila.FilaInvalida):
            self.ligar()
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{ quebrado")

    def test_csv_exportado_pela_tela_e_identico_ao_da_linha_de_comando(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        outra = os.path.join(self.d, "cli")
        os.makedirs(outra)
        crit = os.path.join(outra, "crit.json")
        with open(crit, "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f, ensure_ascii=False)
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            agente_vagas.main(["--saida", os.path.join(outra, "v.csv"),
                               "--estado", os.path.join(outra, "e.json"), "--criterios", crit],
                              buscar=buscar_falso(self.respostas), agora=self.agora, fontes=FONTES)
        with open(os.path.join(outra, "v.csv"), "rb") as f:
            self.assertEqual(self.ler("vagas_produto.csv"), f.read())
        with open(os.path.join(outra, "e.json"), "rb") as f:
            self.assertEqual(self.ler("estado_vagas.json"), f.read())


if __name__ == "__main__":
    unittest.main()
