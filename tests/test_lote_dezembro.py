"""Lote de dezembro (2026-12-16): conector Teamtailor (feed RSS documentado), novas fontes
Greenhouse/Ashby/Lever/InHire e a coleta em paralelo.

Dados FICTÍCIOS (sem rede), arquivos temporários, servidor em 127.0.0.1 numa porta livre.
"""

import json
import os
import threading
import time
import unittest
from unittest import mock

import agente_vagas
import conectores
import fila
import localizacao
import portais
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_descoberta_ampla import NOVAS_CHAVES
from tests.test_inhire import TENANTS
from tests.test_melhorias import FakeAbrir
from tests.test_resumo import BLOQ, FONTES, UM
from tests.test_servidor import BaseServidor

TT = conectores.Fonte("Empresa TT", "teamtailor", "empresa-tt", chave="teamtailor:empresa-tt")
GREENHOUSE = ["openfx", "exame", "lumimeds", "charterup", "aestudio", "coderoad", "arionkoder", "alpaca"]
ASHBY = ["enter-ai", "ppro", "oscilar", "avra"]
LEVER = ["bv", "oowlish", "remedyproductstudio"]
TEAMTAILOR = ["loft", "swile"]
INHIRE = ["mottu", "brq", "jeitto", "makasi", "upflux", "algar", "sicredi", "bancobs2",
          "toroinvestimentos", "vortx", "foxbit", "matera", "transfero", "cerc", "b3", "hubla",
          "kiwify", "nomadglobal", "pier", "azos", "piposaude", "mevo", "sanar", "medway", "orizon",
          "alice", "tera", "amaro", "westwing", "frete", "queropassagem", "omnibees", "housi",
          "estapar", "paytrack", "instacarro", "vammo", "nibo", "involves", "neogrid", "venturus",
          "dtidigital", "objective", "southsystem"]
LOTE = ([f"greenhouse:{s}" for s in GREENHOUSE] + [f"ashby:{s}" for s in ASHBY]
        + [f"lever:{s}" for s in LEVER] + [f"teamtailor:{s}" for s in TEAMTAILOR]
        + [f"inhire:{s}" for s in INHIRE])


def item(n, titulo="Senior Product Manager", cidade="São Paulo", pais="Brazil", remoto="hybrid",
         desc="&lt;p&gt;Evoluir o &lt;strong&gt;checkout&lt;/strong&gt; e os pagamentos.&lt;/p&gt;",
         link=None, locais=None):
    link = link if link is not None else f"https://empresa-tt.teamtailor.com/jobs/{n}-vaga-{n}"
    if locais is None:
        locais = [(f"Escritório {cidade}", cidade, pais)]
    xml_locais = "".join(
        f"<tt:location><tt:name>{nome}</tt:name><tt:city>{c}</tt:city><tt:country>{p}</tt:country>"
        "</tt:location>" for nome, c, p in locais)
    return (f"<item><title>{titulo}</title><description>{desc}</description>"
            f"<link>{link}</link><guid>guid-{n}</guid><remoteStatus>{remoto}</remoteStatus>"
            f"<tt:locations>{xml_locais}</tt:locations></item>")


def feed(*itens):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" '
            'xmlns:tt="https://teamtailor.com/locations"><channel><title>Empresa TT</title>'
            f'<link>https://empresa-tt.teamtailor.com/jobs</link>{"".join(itens)}</channel></rss>')


class TestCadastro(unittest.TestCase):
    def test_lote_vem_depois_do_lote_inhire_com_chave_unica(self):
        chaves = [f.chave for f in agente_vagas.FONTES]
        inicio = 10 + len(NOVAS_CHAVES) + 1 + len(TENANTS)
        self.assertEqual(chaves[inicio:inicio + len(LOTE)], LOTE)
        self.assertEqual(len(set(chaves)), len(chaves))

    def test_urls_das_rotas_publicas_documentadas(self):
        por_chave = {f.chave: f for f in agente_vagas.FONTES}
        self.assertEqual(por_chave["teamtailor:loft"].url, "https://loft.teamtailor.com/jobs.rss?per_page=200")
        self.assertEqual(TT.url, "https://empresa-tt.teamtailor.com/jobs.rss?per_page=200")
        self.assertEqual(por_chave["ashby:enter-ai"].url, "https://api.ashbyhq.com/posting-api/job-board/enter-ai")
        self.assertEqual(por_chave["lever:bv"].url, "https://api.lever.co/v0/postings/bv?mode=json")
        self.assertEqual(por_chave["greenhouse:openfx"].url,
                         "https://boards-api.greenhouse.io/v1/boards/openfx/jobs?content=true")
        self.assertEqual(por_chave["inhire:mottu"].url, "https://api.inhire.app/job-posts/public/pages")

    def test_nenhuma_contratante_vetada_pela_pessoa(self):
        # Os nomes ficam só nos critérios pessoais, fora do Git; sem eles não há o que conferir.
        caminho = os.path.join(os.path.dirname(os.path.abspath(agente_vagas.__file__)), "perfil", "criterios.json")
        if not os.path.exists(caminho):
            self.skipTest("critérios pessoais não estão neste computador")
        with open(caminho, encoding="utf-8") as f:
            vetadas = json.load(f).get("empresas_bloqueadas", [])
        nomes = {f.empresa.lower() for f in agente_vagas.FONTES} | {f.slug.lower() for f in agente_vagas.FONTES}
        palavras = {p for n in nomes for p in n.replace("-", " ").split()}
        for vetada in {v.lower() for v in vetadas} | {v.lower().replace(" ", "") for v in vetadas}:
            with self.subTest():  # nome inteiro ou palavra; a mensagem não mostra o nome
                self.assertFalse(vetada in nomes | palavras, "há uma contratante vetada nas fontes")

    def test_nenhum_quadro_de_outra_empresa(self):
        # "next" na InHire é a InHire Next, não o Banco Next; "globo" no Ashby é outra empresa.
        slugs = {f.chave for f in agente_vagas.FONTES}
        self.assertFalse({"inhire:next", "ashby:globo", "lever:azul"} & slugs)


class TestLerTeamtailor(unittest.TestCase):
    def test_converte_campos(self):
        vagas, total, inc = conectores.ler(TT, feed(item(101)))
        self.assertEqual((total, inc), (1, 0))
        self.assertEqual(vagas[0], {
            "empresa": "Empresa TT", "id": "101", "cargo": "Senior Product Manager",
            "localidade": "São Paulo, Brazil", "link": "https://empresa-tt.teamtailor.com/jobs/101-vaga-101",
            "modalidade": "híbrido", "descricao": "Evoluir o checkout e os pagamentos."})

    def test_modalidade_so_o_que_o_feed_declara(self):
        vagas, _, _ = conectores.ler(TT, feed(item(1, remoto="fully"), item(2, remoto="onsite"),
                                              item(3, remoto="none"), item(4, remoto="")))
        self.assertEqual([v["modalidade"] for v in vagas], ["remoto", "presencial", None, None])

    def test_varios_locais_sem_repetir_e_nome_quando_falta_cidade(self):
        vagas, _, _ = conectores.ler(TT, feed(item(1, locais=[("SP", "São Paulo", "Brazil"),
                                                              ("Osasco", "Osasco", "Brazil"),
                                                              ("SP de novo", "São Paulo", "Brazil"),
                                                              ("Remoto", "", "")]), item(2, locais=[])))
        self.assertEqual(vagas[0]["localidade"], "São Paulo, Brazil; Osasco, Brazil; Remoto")
        self.assertEqual(vagas[1]["localidade"], "")
        self.assertEqual(localizacao.grupo(vagas[0]["localidade"], vagas[0]["modalidade"]),
                         localizacao.LOCAL_BRASIL)

    def test_id_vem_do_link_e_sem_link_valido_e_incompleta(self):
        vagas, total, inc = conectores.ler(TT, feed(
            item(1), item(2, titulo=""), item(3, link="javascript:alert(1)"),
            item(4, link="https://empresa-tt.teamtailor.com/pt-BR/jobs/444-pm")))
        self.assertEqual(([v["id"] for v in vagas], total, inc), (["1", "444"], 4, 2))

    def test_aceita_bytes(self):
        vagas, _, _ = conectores.ler(TT, feed(item(7)).encode("utf-8"))
        self.assertEqual(vagas[0]["id"], "7")

    def test_formato_inesperado_e_erro(self):
        for dados in ("", "não é xml", "<html><body>oi</body></html>", {"jobs": []}, None,
                      '<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x "y">]><rss><channel/></rss>'):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                conectores.ler(TT, dados)

    def test_feed_vazio_nao_e_erro(self):
        self.assertEqual(conectores.ler(TT, feed()), ([], 0, 0))


class TestBusca(unittest.TestCase):
    def test_teamtailor_busca_texto_e_nao_json(self):
        with mock.patch.object(agente_vagas, "buscar_texto",
                               return_value=feed(item(101), item(102, titulo=""))) as texto, \
                mock.patch.object(agente_vagas, "buscar_json") as js:
            dados = agente_vagas.buscar_fonte(TT)
        self.assertEqual(conectores.ler(TT, dados), conectores.ler(TT, feed(item(101), item(102, titulo=""))))
        texto.assert_called_once_with(TT.url)
        js.assert_not_called()

    def test_quadro_com_mais_de_uma_pagina_vem_inteiro_e_sem_repetir(self):
        paginas = {TT.url: feed(*(item(n) for n in range(1, 201))),
                   TT.url + "&offset=200": feed(*(item(n) for n in range(200, 231)))}  # a 200 repete
        vagas, total, inc = conectores.ler(TT, conectores.buscar_teamtailor(TT, paginas.__getitem__))
        self.assertEqual(([v["id"] for v in vagas], total, inc), ([str(n) for n in range(1, 231)], 230, 0))

    def test_pagina_que_falha_derruba_a_fonte(self):
        paginas = {TT.url: feed(*(item(n) for n in range(1, 201))), TT.url + "&offset=200": "<html/>"}
        with self.assertRaises(ValueError):
            conectores.buscar_teamtailor(TT, paginas.__getitem__)

    def test_coleta_em_paralelo_mantem_a_ordem_e_isola_falhas(self):
        fontes = [conectores.Fonte(f"E{i}", "greenhouse", f"e{i}", chave=f"e{i}") for i in range(12)]
        resposta = {"jobs": [{"id": 1, "title": "Product Manager", "absolute_url": "https://x/1",
                              "location": {"name": "São Paulo"}}]}

        def buscar(fonte):
            i = int(fonte.slug[1:])
            time.sleep(0.02 * (12 - i))  # as primeiras demoram mais: terminam por último
            if i == 5:
                raise OSError("rede caiu")
            return resposta
        vagas, rel = agente_vagas.coletar(fontes, buscar)
        self.assertEqual([r["token"] for r in rel], [f.chave for f in fontes])
        self.assertEqual([r["ok"] for r in rel], [i != 5 for i in range(12)])
        self.assertIn("rede caiu", rel[5]["erro"])
        self.assertEqual([v["fonte"] for v in vagas], [f.chave for f in fontes if f.chave != "e5"])

    def test_resposta_ilegivel_continua_falha_so_da_fonte(self):
        vagas, rel = agente_vagas.coletar([TT, FONTES[0]], buscar_falso({TT.chave: "<html/>", "um": {"jobs": []}}))
        self.assertEqual([(r["token"], r["ok"]) for r in rel], [(TT.chave, False), ("um", True)])


class TestConfirmarLink(unittest.TestCase):
    RSS = "https://empresa-tt.teamtailor.com/jobs.rss?per_page=200"

    def test_identifica_links_do_teamtailor(self):
        for link, esperado in [("https://empresa-tt.teamtailor.com/jobs/101-vaga", ("empresa-tt", "101")),
                               ("https://empresa-tt.teamtailor.com/pt-BR/jobs/202-pm", ("empresa-tt", "202")),
                               ("https://empresa-tt.teamtailor.com/en/jobs/303", ("empresa-tt", "303"))]:
            with self.subTest(link=link):
                self.assertEqual(portais.identificar(link), ("teamtailor", esperado))
        self.assertEqual(portais.identificar("https://empresa-tt.teamtailor.com/jobs")[0], "pagina")

    def test_aberta_quando_esta_no_feed(self):
        abrir = FakeAbrir({self.RSS: (200, feed(item(101), item(102, "Analista")))})
        r = portais.confirmar("https://empresa-tt.teamtailor.com/jobs/101-vaga-101", abrir)
        self.assertEqual((r["estado"], r["cargo"], r["localidade"]),
                         (portais.ABERTA, "Senior Product Manager", "São Paulo, Brazil"))
        self.assertIn("checkout", r["descricao"])
        self.assertEqual(abrir.pedidos, [(self.RSS, None)])

    def test_fora_do_feed_nao_e_encerrada(self):
        abrir = FakeAbrir({self.RSS: (200, feed(item(102)))})
        r = portais.confirmar("https://empresa-tt.teamtailor.com/jobs/101-vaga", abrir)
        self.assertEqual(r["estado"], portais.NAO_LISTADA)
        self.assertEqual(portais.disponibilidade(r["estado"]), portais.DISP_A_CONFIRMAR)

    def test_procura_nas_outras_paginas_do_quadro(self):
        cheia, link = feed(*(item(n) for n in range(1, 201))), "https://empresa-tt.teamtailor.com/jobs/{}-vaga"
        seguinte = self.RSS + "&offset=200"
        abrir = FakeAbrir({self.RSS: (200, cheia), seguinte: (200, feed(item(777)))})
        self.assertEqual(portais.confirmar(link.format(777), abrir)["estado"], portais.ABERTA)
        self.assertEqual(portais.confirmar(link.format(778), abrir)["estado"], portais.NAO_LISTADA)
        for resposta in ((404, ""), (500, ""), (None, "timeout")):  # o quadro existe: nunca "encerrada"
            r = portais.confirmar(link.format(777), FakeAbrir({self.RSS: (200, cheia), seguinte: resposta}))
            self.assertEqual(r["estado"], portais.FALHOU)

    def test_quadro_404_falha_e_formato_estranho(self):
        link = "https://empresa-tt.teamtailor.com/jobs/101-vaga"
        self.assertEqual(portais.confirmar(link, FakeAbrir({self.RSS: (404, "")}))["estado"], portais.ENCERRADA)
        self.assertEqual(portais.confirmar(link, FakeAbrir({self.RSS: (None, "timeout")}))["estado"], portais.FALHOU)
        self.assertEqual(portais.confirmar(link, FakeAbrir({self.RSS: (200, "<html/>")}))["estado"], portais.FALHOU)


class TestNaTela(BaseServidor):
    def setUp(self):
        super().setUp()
        self.respostas = {"um": UM, "bloq": BLOQ,
                          TT.chave: feed(item(101), item(102, "Analista Financeiro"),
                                         item(103, "Product Manager", cidade="", pais="", remoto="fully",
                                              locais=[("Remoto", "", "Brazil")]))}

    def ligar(self):
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=FONTES + [TT], relogio=lambda: self.agora)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_vagas_de_produto_entram_a_revisar_com_link_oficial(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, "teamtailor:empresa-tt:101")
        self.assertEqual((v["status"], v["grupo_local"], v["link"], v["empresa"]),
                         (fila.A_REVISAR, "local_brasil", "https://empresa-tt.teamtailor.com/jobs/101-vaga-101",
                          "Empresa TT"))
        self.assertEqual(self.status_de(tela, "teamtailor:empresa-tt:103")["grupo_local"], "remoto_brasil")
        self.assertNotIn("teamtailor:empresa-tt:102", {x["chave"] for x in tela["vagas"]})


if __name__ == "__main__":
    unittest.main()
