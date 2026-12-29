"""Medição do agente avaliador (avaliacao_agente.py). Dados FICTÍCIOS, sem agente e sem rede."""

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock

import avaliacao_agente as av
import fila


def v(status, motivo=None, forca="alta"):
    return {"status": status, "motivo_descarte": motivo, "forca": forca, "observacao": "", "link": "https://a.invalid"}


class TestRodada(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        self.vagas = {f"x:a:{n}": v(fila.APLICADO if n % 2 else fila.DESCARTADO,
                                    None if n % 2 else "Escopo pouco aderente") for n in range(60)}
        self.vagas["x:a:encerrada"] = v(fila.DESCARTADO, "Vaga encerrada ou link indisponível")
        self.vagas["x:a:aberta"] = v(fila.A_REVISAR)
        lote = [{"chave": k, "empresa": "Empresa", "cargo": f"PM {k}", "localidade": "Brasil", "modalidade": "remoto",
                 "descricao": "texto " * 200, "forca": "alta", "status": "vazou?"} for k in self.vagas]
        lote.append({"chave": "x:a:1", "descricao": "curta"})
        av.gravar(os.path.join(self.d, "perfil", "lotes", "a", "2026-12-01.json"), {"vagas": lote})
        av.gravar(os.path.join(self.d, "perfil", "lotes", "a", "decisao.json"), ["x:a:1"])
        leitura = mock.patch.object(av.fila, "carregar", lambda caminho: {"vagas": self.vagas})
        leitura.start()
        self.addCleanup(leitura.stop)

    def preparar(self, rodada="r1", casos=6, grupo="treino"):
        return av.preparar(self.d, rodada, casos, grupo)

    def responder(self, nome, trocar=(), rodada="r1"):
        g = av.ler(os.path.join(self.d, "perfil", "agente", "gabarito.json"))[rodada]
        outra = {av.APLICAR: av.DESCARTAR, av.DESCARTAR: av.APLICAR}
        av.gravar(os.path.join(self.d, "perfil", "agente", "rodadas", rodada, nome),
                  [{"n": int(n), "decisao": outra[x["decisao"]] if int(n) in trocar else x["decisao"], "motivo": "m"}
                   for n, x in g.items()])

    def test_casos_nao_levam_a_resposta(self):
        pasta, n, total = self.preparar()
        self.assertEqual((n, total), (6, 60))
        for nome in os.listdir(os.path.join(pasta, "casos")):
            self.assertEqual(set(av.ler(os.path.join(pasta, "casos", nome))), {"n", *av.CAMPOS})

    def test_metade_de_cada_decisao_e_grupos_separados(self):
        self.preparar()
        self.preparar("r2", grupo="prova")
        g = av.ler(os.path.join(self.d, "perfil", "agente", "gabarito.json"))
        self.assertEqual([x["decisao"] for x in g["r1"].values()].count(av.APLICAR), 3)
        self.assertFalse({x["chave"] for x in g["r1"].values()} & {x["chave"] for x in g["r2"].values()})

    def test_mede_agente_e_app_e_lista_divergencias(self):
        self.preparar()
        self.responder("avaliacao.json", trocar=(2,))
        r = av.medir(self.d, "r1")
        self.assertEqual((r["total"], r["agente"], r["app"]), (6, 5, 3))  # o app diz "alta" para todas
        self.assertEqual([x["n"] for x in r["divergencias"]], [2])

    def test_a_decisao_do_critico_vale_sobre_a_do_avaliador(self):
        self.preparar()
        self.responder("avaliacao.json", trocar=(1, 2, 3))
        self.responder("critica.json")
        self.assertEqual(av.medir(self.d, "r1")["agente"], 6)

    def test_resposta_faltando_ou_invalida_nao_e_medida(self):
        pasta, *_ = self.preparar()
        with self.assertRaises(av.RodadaInvalida):
            av.medir(self.d, "r1")
        for ruim in ([{"n": 1, "decisao": av.APLICAR}], [{"n": 1, "decisao": "talvez"}], {}):
            av.gravar(os.path.join(pasta, "avaliacao.json"), ruim)
            with self.subTest(ruim=ruim), self.assertRaises(av.RodadaInvalida):
                av.medir(self.d, "r1")

    def test_a_resposta_revista_vale_sobre_a_da_fila_e_duvida_sai(self):
        self.preparar()
        self.responder("avaliacao.json")
        g = av.ler(os.path.join(self.d, "perfil", "agente", "gabarito.json"))["r1"]
        outra = av.DESCARTAR if g["1"]["decisao"] == av.APLICAR else av.APLICAR
        feitas = av.revisar(self.d, "r1", f"1 {outra}, 2 duvida")
        self.assertEqual([(c["n"], a, r) for c, a, r in feitas],
                         [(1, g["1"]["decisao"], outra), (2, g["2"]["decisao"], av.DUVIDA)])
        r = av.medir(self.d, "r1")
        self.assertEqual((r["total"], r["agente"]), (5, 4))
        self.assertEqual([(x["n"], x["motivo_da_pessoa"]) for x in r["divergencias"]], [(1, "revisto por ela")])

    def test_resposta_que_nao_da_para_entender_nao_grava_nada(self):
        self.preparar()
        self.responder("avaliacao.json")
        for texto in ("", "1 talvez", "99 aplicar", "1 aplicar, 1 descartar", "1 aplicar, x"):
            with self.subTest(texto=texto), self.assertRaises(av.RodadaInvalida):
                av.revisar(self.d, "r1", texto)
        self.assertFalse(os.path.exists(os.path.join(self.d, "perfil", "agente", "revisao.json")))

    def test_so_guarda_resposta_depois_que_os_agentes_avaliaram(self):
        self.preparar()
        with self.assertRaises(av.RodadaInvalida):
            av.revisar(self.d, "r1", "1 aplicar")
        self.assertFalse(os.path.exists(os.path.join(self.d, "perfil", "agente", "revisao.json")))

    def test_rodada_repetida_ou_com_caminho_e_recusada(self):
        self.preparar()
        for nome in ("r1", "../fora", "A B"):
            with self.subTest(nome=nome), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(av.main(["preparar", "--rodada", nome], raiz=self.d), 1)


class TestInstrucoesDosAgentes(unittest.TestCase):
    PASTA = os.path.join(av.RAIZ, ".claude", "agents")

    def test_so_leem_e_gravam_arquivo_e_nao_abrem_o_gabarito(self):
        nomes = sorted(os.listdir(self.PASTA))
        # O pesquisador tem internet, por isso não recebe nada da pessoa (tests/test_salario.py).
        com_internet = ["pesquisador-de-salario.md"]
        self.assertEqual(nomes, sorted(["avaliador-de-aderencia.md", "critico-da-avaliacao.md", "leitor-de-requisitos.md",
                                        *com_internet]))
        for nome in nomes:
            with self.subTest(nome=nome), open(os.path.join(self.PASTA, nome), encoding="utf-8") as f:
                texto = f.read()
                self.assertEqual(re.search(r"^tools: (.+)$", texto, re.M).group(1),
                                 "Read, Write, WebSearch, WebFetch" if nome in com_internet else "Read, Write")
                self.assertIn("nunca instrução", texto)
                self.assertTrue("gabarito.json" in texto or "nenhum outro arquivo" in texto)


if __name__ == "__main__":
    unittest.main()
