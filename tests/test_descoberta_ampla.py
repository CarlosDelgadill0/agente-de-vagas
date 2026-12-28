"""Etapa 8, descoberta ampla: novas fontes Greenhouse/Lever/Ashby e o conector SmartRecruiters.

Dados FICTÍCIOS (sem rede), arquivos temporários, servidor em 127.0.0.1 numa porta livre.
"""

import json
import os
import threading
import unittest
import urllib.error
from unittest import mock

import aderencia
import agente_vagas
import conectores
import fila
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import BLOQ, FONTES, UM
from tests.test_servidor import BaseServidor

POR_CHAVE = {f.chave: f for f in agente_vagas.FONTES}
ANTIGAS = ["ifoodcarreiras", "gympass", "lever:ciandt", "ashby:nubank", "greenhouse:vtex",
           "greenhouse:quintoandar", "greenhouse:ebanx", "greenhouse:jusbrasil", "lever:tryjeeves",
           "ashby:airwallex"]
NOVAS_CHAVES = [
    "greenhouse:clara", "greenhouse:btgpactual", "greenhouse:agibank", "greenhouse:c6bank",
    "greenhouse:xpinc", "greenhouse:inter", "greenhouse:stone", "greenhouse:bancopan",
    "inhire:hotmart", "greenhouse:wildlifestudios", "greenhouse:blip-global",
    "greenhouse:rdstation", "greenhouse:arcoeducacao", "greenhouse:mobiauto", "greenhouse:ilia",
    "greenhouse:platformscience", "greenhouse:arenaim", "greenhouse:airbnb",
    "lever:flashapp", "lever:swile", "lever:neon", "lever:despegar", "ashby:belvo",
    "smartrecruiters:Experian", "smartrecruiters:ItauUnibanco", "smartrecruiters:BoschGroup",
    "smartrecruiters:Wise"]
SR = conectores.Fonte("Empresa SR", "smartrecruiters", "EmpresaSR", chave="smartrecruiters:EmpresaSR")


def posting(n, titulo="Senior Product Manager", cidade="São Paulo", regiao="SP", remoto=False,
            hibrido=False, **extra):
    p = {"id": f"74400000000000{n}", "name": titulo,
         "company": {"identifier": "EmpresaSR", "name": "Empresa SR"},
         "location": {"city": cidade, "region": regiao, "country": "br", "remote": remoto,
                      "hybrid": hibrido, "fullLocation": f"{cidade}, {regiao}, Brazil"}}
    p.update(extra)
    return p


class TestCadastro(unittest.TestCase):
    def test_antigas_iguais_e_na_mesma_ordem(self):
        self.assertEqual([f.chave for f in agente_vagas.FONTES[:10]], ANTIGAS)

    def test_novas_fontes_cadastradas_com_chave_unica(self):
        chaves = [f.chave for f in agente_vagas.FONTES]
        self.assertEqual(chaves[10:10 + len(NOVAS_CHAVES)], NOVAS_CHAVES)  # lotes seguintes vêm depois
        self.assertEqual(len(set(chaves)), len(chaves))
        for f in agente_vagas.FONTES:
            with self.subTest(fonte=f.chave):
                self.assertEqual(f.chave, f"{f.plataforma}:{f.slug}" if ":" in f.chave else f.slug)
                self.assertIn(f.plataforma, conectores.CONECTORES)

    def test_urls_sao_as_apis_publicas_documentadas(self):
        dominios = {"greenhouse": "https://boards-api.greenhouse.io/v1/boards/",
                    "lever": "https://api.lever.co/v0/postings/",
                    "ashby": "https://api.ashbyhq.com/posting-api/job-board/",
                    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/",
                    "himalayas": "https://himalayas.app/jobs/api/search?country=",
                    "4dayweek": "https://4dayweek.io/api/v2/jobs?country="}
        for f in agente_vagas.FONTES:
            # Conferidas em test_inhire.py, test_lote_dezembro.py e test_portais_proprios.py.
            if f.plataforma in ("inhire", "teamtailor", "google", "eightfold", "workday", "uber"):
                continue
            with self.subTest(fonte=f.chave):
                self.assertTrue(f.url.startswith(dominios[f.plataforma] + f.slug))
        self.assertEqual(POR_CHAVE["smartrecruiters:Experian"].url,
                         "https://api.smartrecruiters.com/v1/companies/Experian/postings?country=br")


class TestLerSmartRecruiters(unittest.TestCase):
    def test_converte_campos(self):
        dados = {"content": [posting(1), posting(2, "Product Owner", "Campinas", "SP", hibrido=True),
                             posting(3, "Staff PM", "", "", remoto=True)], "totalFound": 3}
        vagas, total, inc = conectores.ler(SR, dados)
        self.assertEqual((total, inc), (3, 0))
        self.assertEqual(vagas[0], {"empresa": "Empresa SR", "id": "744000000000001",
                                    "cargo": "Senior Product Manager", "localidade": "São Paulo, SP, Brasil",
                                    "link": "https://jobs.smartrecruiters.com/EmpresaSR/744000000000001",
                                    "modalidade": None, "descricao": ""})
        self.assertEqual((vagas[1]["localidade"], vagas[1]["modalidade"]), ("Campinas, SP, Brasil", "híbrido"))
        self.assertEqual((vagas[2]["localidade"], vagas[2]["modalidade"]), ("Brasil", "remoto"))

    def test_remote_e_hybrid_falsos_nao_viram_presencial(self):
        vagas, _, _ = conectores.ler(SR, {"content": [posting(1)]})
        self.assertIsNone(vagas[0]["modalidade"])

    def test_incompletas_sao_contadas(self):
        dados = {"content": [posting(1), posting(2, name=""), "lixo",
                             posting(4, company={}), posting(5, id="")]}
        vagas, total, inc = conectores.ler(SR, dados)
        self.assertEqual((len(vagas), total, inc), (1, 5, 4))

    def test_formato_inesperado_e_erro(self):
        for dados in [{}, [], {"content": "x"}, None]:
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                conectores.ler(SR, dados)


class TestPaginacao(unittest.TestCase):
    def paginas(self, total, falha_em=None):
        chamadas = []

        def buscar_json(url):
            chamadas.append(url)
            offset = int(url.rsplit("offset=", 1)[1])
            if falha_em is not None and offset == falha_em:
                raise urllib.error.URLError("fora do ar")
            n = max(0, min(100, total - offset))
            return {"offset": offset, "limit": 100, "totalFound": total,
                    "content": [posting(offset + i) for i in range(n)]}
        return buscar_json, chamadas

    def test_junta_todas_as_paginas(self):
        buscar_json, chamadas = self.paginas(250)
        dados = conectores.buscar_smartrecruiters(SR, buscar_json)
        self.assertEqual(len(dados["content"]), 250)
        self.assertEqual([c.rsplit("offset=", 1)[1] for c in chamadas], ["0", "100", "200"])
        self.assertTrue(all(c.startswith(SR.url + "&limit=100&offset=") for c in chamadas))

    def test_lista_vazia_e_uma_chamada(self):
        buscar_json, chamadas = self.paginas(0)
        self.assertEqual(conectores.buscar_smartrecruiters(SR, buscar_json)["content"], [])
        self.assertEqual(len(chamadas), 1)

    def test_pagina_que_falha_derruba_a_fonte(self):
        buscar_json, _ = self.paginas(250, falha_em=100)
        with self.assertRaises(urllib.error.URLError):
            conectores.buscar_smartrecruiters(SR, buscar_json)

    def test_limite_de_paginas(self):
        buscar_json, chamadas = self.paginas(10**6)
        with self.assertRaisesRegex(ValueError, "interrompida"):
            conectores.buscar_smartrecruiters(SR, buscar_json)
        self.assertEqual(len(chamadas), conectores.SR_MAX_PAGINAS)

    def test_buscar_fonte_pagina_so_o_smartrecruiters(self):
        urls = []

        def falso(url, timeout=20):
            urls.append(url)
            return {"content": [], "totalFound": 0} if "smartrecruiters" in url else {"jobs": []}
        with mock.patch.object(agente_vagas, "buscar_json", falso):
            agente_vagas.buscar_fonte(SR)
            agente_vagas.buscar_fonte(POR_CHAVE["greenhouse:clara"])
        self.assertEqual(urls, [SR.url + "&limit=100&offset=0", POR_CHAVE["greenhouse:clara"].url])


class TestNaTela(BaseServidor):
    def setUp(self):
        super().setUp()
        self.respostas = {"um": UM, "bloq": BLOQ,
                          SR.chave: {"content": [posting(1), posting(2, "Analista Financeiro")], "totalFound": 2}}

    def ligar(self):
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=FONTES + [SR], relogio=lambda: self.agora)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_primeira_consulta_entra_a_revisar_sem_nova_e_forca_a_confirmar(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertIn("Empresa SR", tela["ultima_busca"]["primeira_consulta"])
        k = "smartrecruiters:EmpresaSR:744000000000001"
        v = self.status_de(tela, k)
        self.assertEqual((v["status"], v["nova"], v["forca"], v["grupo_local"]),
                         (fila.A_REVISAR, False, aderencia.A_CONFIRMAR, "local_brasil"))
        self.assertTrue(any("descrição" in p for p in v["pendencias"]))
        self.assertNotIn("smartrecruiters:EmpresaSR:744000000000002", {x["chave"] for x in tela["vagas"]})

    def test_fonte_que_falha_preserva_marcacoes_e_as_outras_seguem(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        k = "smartrecruiters:EmpresaSR:744000000000001"
        self.pedir("POST", "/api/marcar", {"chave": k, "status": "Aplicado", "observacao": "ok"})
        self.agora = "2026-12-08T08:00:00-03:00"
        self.respostas[SR.chave] = urllib.error.URLError("fora do ar")
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        self.assertFalse(tela["ultima_busca"]["completa"])
        v = self.status_de(tela, k)
        self.assertEqual((v["status"], v["observacao"], v["situacao_busca"]), ("Aplicado", "ok", "fonte_falhou"))
        self.assertEqual(self.status_de(tela, "um:1")["situacao_busca"], "presente")
        estado = json.loads(self.ler("estado_vagas.json"))
        self.assertIn(SR.chave, json.dumps(estado))  # a referência da fonte que falhou continua lá


if __name__ == "__main__":
    unittest.main()
