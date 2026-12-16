"""Lote InHire + Getnet: conector da rota pública documentada da InHire e os cadastros.

Dados FICTÍCIOS (sem rede), arquivos temporários, servidor em 127.0.0.1 numa porta livre.
"""

import threading
import unittest
from unittest import mock

import aderencia
import agente_vagas
import conectores
import fila
import localizacao
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_descoberta_ampla import NOVAS_CHAVES
from tests.test_resumo import BLOQ, FONTES, UM
from tests.test_servidor import BaseServidor

IH = conectores.Fonte("Empresa IH", "inhire", "empresa-ih", chave="inhire:empresa-ih")
TENANTS = ["alelo", "nuvemshop-tiendanube", "loggi", "olist", "webmotors", "neoway", "sympla",
           "contaazul", "avenue", "daki", "dock", "livelo", "cielo", "qitech", "dafiti", "enjoei",
           "magalu", "appmax", "vr", "celcoin", "cora", "unico"]


def job(n, titulo="Product Manager Sênior", local="São Paulo, SP, BR", tipo="Hybrid", **extra):
    j = {"jobId": f"0000-ih-{n}", "displayName": titulo, "status": "published",
         "workplaceType": tipo, "location": local, "careerPageId": "default"}
    j.update(extra)
    return j


def resposta(*jobs, tenant="empresa-ih"):
    return {"tenantName": "Empresa IH", "jobsPage": list(jobs), "_tenant": tenant}


class TestCadastro(unittest.TestCase):
    def test_lote_vem_depois_das_fontes_antigas_com_chave_unica(self):
        chaves = [f.chave for f in agente_vagas.FONTES]
        inicio = 10 + len(NOVAS_CHAVES)
        lote = ["greenhouse:getnet"] + [f"inhire:{t}" for t in TENANTS]
        self.assertEqual(chaves[inicio:inicio + len(lote)], lote)  # lotes seguintes vêm depois
        self.assertEqual(len(set(chaves)), len(chaves))

    def test_url_e_a_rota_publica_documentada(self):
        self.assertEqual(IH.url, "https://api.inhire.app/job-posts/public/pages")
        por_chave = {f.chave: f for f in agente_vagas.FONTES}
        self.assertEqual(por_chave["greenhouse:getnet"].url,
                         "https://boards-api.greenhouse.io/v1/boards/getnet/jobs?content=true")


class TestLerInhire(unittest.TestCase):
    def test_converte_campos_e_monta_o_link_oficial(self):
        vagas, total, inc = conectores.ler(IH, resposta(job(1)))
        self.assertEqual((total, inc), (1, 0))
        self.assertEqual(vagas[0], {"empresa": "Empresa IH", "id": "0000-ih-1", "cargo": "Product Manager Sênior",
                                    "localidade": "São Paulo, SP, Brasil",
                                    "link": "https://empresa-ih.inhire.app/vagas/0000-ih-1/product-manager-senior",
                                    "modalidade": "híbrido", "descricao": ""})

    def test_br_vira_brasil_so_no_local_e_nao_vira_remoto(self):
        vagas, _, _ = conectores.ler(IH, resposta(job(1, local="BR", tipo=""), job(2, local="BR", tipo="Remote"),
                                                  job(3, local="Brasília, DF, BR", tipo="On-site")))
        self.assertEqual([(v["localidade"], v["modalidade"]) for v in vagas],
                         [("Brasil", None), ("Brasil", "remoto"), ("Brasília, DF, Brasil", "presencial")])
        self.assertEqual(localizacao.grupo(vagas[0]["localidade"], vagas[0]["modalidade"]), localizacao.LOCAL_BRASIL)
        self.assertEqual(localizacao.grupo(vagas[1]["localidade"], vagas[1]["modalidade"]), localizacao.REMOTO_BRASIL)
        # "BR" no meio de outra palavra ou fora do fim do campo não é tocado.
        self.assertEqual(conectores.localidade_inhire("BRB, Lisboa"), "BRB, Lisboa")

    def test_trecho_do_link_igual_ao_do_quadro(self):
        # Exemplos fictícios no formato observado nos quadros públicos.
        for titulo, esperado in [("Consultor(a) Comercial III - Região Sul", "consultora-comercial-iii-regiao-sul"),
                                 ("Consultor (a) Comercial", "consultor-a-comercial"),
                                 ("Analista SR- Pessoa Desenvolvedora", "analista-sr-pessoa-desenvolvedora"),
                                 ("Product Manager Senior| Remoto", "product-manager-senior-remoto"),
                                 ("Gestão de Operações", "gestao-de-operacoes"), ("???", "vaga")]:
            with self.subTest(titulo=titulo):
                self.assertEqual(conectores.slug_inhire(titulo), esperado)

    def test_incompletas_e_nao_publicadas(self):
        vagas, total, inc = conectores.ler(IH, resposta(job(1), job(2, displayName=""), "x",
                                                        job(4, status="draft")))
        self.assertEqual(([v["id"] for v in vagas], total, inc), (["0000-ih-1"], 4, 2))

    def test_formato_inesperado_e_erro(self):
        for dados in ({"jobsPage": None, "_tenant": "t"}, {"jobsPage": []}, []):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                conectores.ler(IH, dados)

    def test_buscar_manda_o_tenant_no_cabecalho(self):
        chamadas = []

        def falso(url, timeout=20, cabecalhos=None):
            chamadas.append((url, cabecalhos))
            return {"jobsPage": []}
        with mock.patch.object(agente_vagas, "buscar_json", falso):
            dados = agente_vagas.buscar_fonte(IH)
        self.assertEqual(chamadas, [(IH.url, {"X-Tenant": "empresa-ih"})])
        self.assertEqual(dados["_tenant"], "empresa-ih")


class TestNaTela(BaseServidor):
    def setUp(self):
        super().setUp()
        self.respostas = {"um": UM, "bloq": BLOQ,
                          IH.chave: resposta(job(1), job(2, "Analista Financeiro"),
                                             job(3, "Product Manager Pleno", local="BR", tipo="Remote"))}

    def ligar(self):
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=FONTES + [IH], relogio=lambda: self.agora)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_vagas_de_produto_entram_a_revisar_com_forca_a_confirmar(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, "inhire:empresa-ih:0000-ih-1")
        self.assertEqual((v["status"], v["forca"], v["grupo_local"], v["link"]),
                         (fila.A_REVISAR, aderencia.A_CONFIRMAR, "local_brasil",
                          "https://empresa-ih.inhire.app/vagas/0000-ih-1/product-manager-senior"))
        self.assertEqual(self.status_de(tela, "inhire:empresa-ih:0000-ih-3")["grupo_local"], "remoto_brasil")
        self.assertNotIn("inhire:empresa-ih:0000-ih-2", {x["chave"] for x in tela["vagas"]})

    def test_mesmo_titulo_com_outro_id_nao_e_descartado(self):
        self.respostas[IH.chave] = resposta(job(1), job(9))  # mesmo cargo e empresa, IDs e links diferentes
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        chaves = {x["chave"] for x in tela["vagas"]}
        self.assertTrue({"inhire:empresa-ih:0000-ih-1", "inhire:empresa-ih:0000-ih-9"} <= chaves)


if __name__ == "__main__":
    unittest.main()
