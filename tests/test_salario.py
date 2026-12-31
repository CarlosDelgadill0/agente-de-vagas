"""Pretensão por vaga (salario.py). Dados e valores FICTÍCIOS, sem agente e sem rede."""

import contextlib
import io
import os
import tempfile
import unittest

import salario as s

PESSOA = {"clt": 8000, "pj": 10000, "exterior": 1500, "minimo_clt": 5000, "minimo_pj": 6000}


def faixa(minimo, maximo, moeda="BRL", periodo="mês"):
    return {"min": minimo, "max": maximo, "moeda": moeda, "periodo": periodo}


def fonte(minimo, maximo, site="a", metodo=True, **k):
    return {"url": f"https://{site}.invalid/x", "diz": "", "metodo": metodo, "faixa": faixa(minimo, maximo, **k)}


def resposta(n=1, *fontes, **k):
    return {"n": n, "lugar": "brasil", "contrato": None, "anuncio": None, "fontes": list(fontes), "confianca": "alta",
            "motivo": "m", **k}


def caso(n=1, **k):
    return {"n": n, "chave": f"x:a:{n}", "empresa": "Empresa", "cargo": "PM", "contrato": None, "faixa_da_fonte": None,
            "trechos": [], **k}


def sugestao(c=None, *fontes, **k):
    return s.sugerir(s.conferir(c or caso(), resposta(1, *fontes, **k)), PESSOA)


class TestLeitura(unittest.TestCase):
    def test_trechos_so_com_o_que_importa_e_dinheiro_primeiro(self):
        texto = ("Somos uma empresa incrível.\nExperiência de 5 anos em produto.\nContratação CLT. "
                 "Compensation: USD $3,500–$4,100 per month.\nTemos café.")
        self.assertEqual(s.trechos(texto), ["Compensation: USD $3,500–$4,100 per month.", "Experiência de 5 anos em produto.",
                                            "Contratação CLT."])
        self.assertEqual(s.trechos(None), [])
        self.assertLessEqual(max(map(len, s.trechos("a" * 900 + " CLT " + "b" * 900))), s.MAX_TAMANHO)

    def test_numeros_nos_formatos_dos_anuncios(self):
        self.assertEqual(s.numeros("USD $3,500–$4,100 per month"), {3500, 4100})
        self.assertEqual(s.numeros("R$ 7.500,00 a R$ 9 mil"), {7500, 9000})
        self.assertEqual(s.numeros("$102K–$200K; $35 to $45/hour; €60,000"), {102000, 200000, 35, 45, 60000})


class TestRegras(unittest.TestCase):
    def test_faixa_do_anuncio_vira_o_meio_na_mesma_unidade(self):
        c = caso(trechos=["$35 to $45/hour"])
        x = sugestao(c, anuncio=faixa(35, 45, "USD", "hora"), lugar="exterior")
        self.assertEqual((x["valor"], x["moeda"], x["periodo"], x["origem"]), (40, "USD", "hora", "anúncio"))

    def test_faixa_da_fonte_tambem_vale_e_faixa_inventada_nao(self):
        ok = caso(faixa_da_fonte={"min": 3000, "max": 6000})
        self.assertEqual(sugestao(ok, anuncio=faixa(3000, 6000, "USD"), lugar="exterior")["valor"], 4500)
        with self.assertRaises(s.RodadaInvalida):
            sugestao(caso(trechos=["pagamos bem"]), anuncio=faixa(3000, 6000, "USD"), lugar="exterior")

    def test_sem_faixa_usa_o_meio_do_mercado(self):
        self.assertEqual(sugestao(None, fonte(6000, 7310))["valor"], 6500)
        self.assertEqual(sugestao(None, fonte(6000, 12000))["valor"], 9000)  # pode passar do padrão
        self.assertEqual(sugestao(None, fonte(2000, 3000, moeda="USD"), lugar="exterior")["valor"], 2500)

    def test_pj_usa_a_proporcao_da_pessoa(self):
        self.assertEqual(sugestao(caso(contrato="PJ"), fonte(6000, 8000))["valor"], 9000)  # 7.000 x 1,25 = 8.750

    def test_com_os_dois_contratos_ou_nenhum_vale_clt(self):
        for dito in (None, "CLT", "CLT ou PJ"):
            with self.subTest(dito=dito):
                self.assertEqual(s.conferir(caso(), resposta(contrato=dito))["contrato"], "CLT")

    def test_nunca_abaixo_do_minimo(self):
        for fraca in (fonte(3000, 4000), fonte(3000, 6000)):  # a segunda só passa do mínimo no topo
            x = sugestao(None, fraca)
            self.assertEqual((x["valor"], bool(x["aviso"])), (5000, True))
        c = caso(trechos=["R$ 4.000 a R$ 5.500"])
        self.assertEqual(sugestao(c, anuncio=faixa(4000, 5500))["valor"], 5000)
        x = sugestao(caso(trechos=["R$ 3.000 a R$ 4.000"]), anuncio=faixa(3000, 4000))
        self.assertEqual((x["valor"], bool(x["aviso"])), (None, True))

    def test_pesquisa_fraca_fica_no_padrao(self):
        self.assertEqual(sugestao(None, fonte(6000, 7000), confianca="baixa")["valor"], 8000)
        self.assertEqual(sugestao(None, fonte(6000, 7000, metodo=False))["origem"], "padrão")
        self.assertEqual(sugestao(caso(contrato="PJ"))["valor"], 10000)
        self.assertEqual(sugestao(lugar="exterior")["valor"], 1500)

    def test_pesquisas_diferentes_viram_a_media_e_blog_nao_entra(self):
        fontes = fonte(6000, 7000), fonte(8000, 11000, "b"), fonte(20000, 30000, "blog", metodo=False)
        r = s.conferir(caso(), resposta(1, *fontes))
        self.assertEqual((r["mercado"]["min"], r["mercado"]["max"], r["confianca"]), (7000, 9000, "média"))
        self.assertEqual(sugestao(None, *fontes)["valor"], 8000)

    def test_confianca_alta_pede_duas_pesquisas_proximas(self):
        for fontes, dita, esperada in (
                ([fonte(6000, 7000), fonte(6000, 7500, "b")], "alta", "alta"),
                ([fonte(6000, 7000), fonte(6000, 7500, "b")], "média", "média"),  # o agente só pode baixar
                ([fonte(6000, 7000), fonte(6000, 7500)], "alta", "média"),  # duas páginas do mesmo site
                ([fonte(6000, 7000), fonte(6000, 12000, "b")], "alta", "média"),
                ([], "alta", "baixa")):
            with self.subTest(fontes=fontes, dita=dita):
                self.assertEqual(s.conferir(caso(), resposta(1, *fontes, confianca=dita))["confianca"], esperada)

    def test_faixa_no_anuncio_nao_depende_de_fonte(self):
        r = s.conferir(caso(trechos=["$35 to $45/hour"]), resposta(anuncio=faixa(35, 45, "USD", "hora"), lugar="exterior"))
        self.assertEqual(r["confianca"], "alta")

    def test_resposta_malformada_e_recusada(self):
        ruins = (resposta(confianca="certeza"), resposta(lugar=None), resposta(1, fonte(9000, 6000)),
                 resposta(1, {"url": "https://a.invalid", "metodo": True, "faixa": {"min": 1}}),
                 resposta(1, {"metodo": True, "faixa": faixa(6000, 7000)}), resposta(1, fonte(90000, 200000)),
                 resposta(1, fonte(6000, 7000, moeda="USD")), resposta(1, fonte("6000", 7000)),
                 resposta(1, {"url": "https://a.invalid", "diz": ""}), resposta(1, fonte(6000, 7000, metodo=None)),
                 resposta(1, fonte(6000, 7000, moeda="USD"), fonte(6000, 7000, "b"), lugar="exterior"))
        for ruim in ruins:
            with self.subTest(ruim=ruim), self.assertRaises(s.RodadaInvalida):
                s.conferir(caso(), ruim)


class TestLinha(unittest.TestCase):
    def linha(self, c, r):
        certa = s.conferir(c, r)
        certa["sugestao"] = s.sugerir(certa, PESSOA)
        return s.linha(certa, PESSOA)

    def test_anuncio_exterior_e_pj_informado(self):
        c = caso(faixa_da_fonte={"min": 3000, "max": 6000})
        self.assertEqual(self.linha(c, resposta(anuncio=faixa(3000, 6000, "USD"), lugar="exterior")),
                         "US$ 4.500 por mês · faixa do anúncio: US$ 3.000 a US$ 6.000 por mês · confiança alta")
        f = {**fonte(6000, 8000), "nome": "Consultoria"}
        self.assertEqual(self.linha(caso(contrato="PJ"), resposta(1, f)),
                         "R$ 9.000 por mês (PJ) · mercado CLT: R$ 6.000 a R$ 8.000 por mês (Consultoria) · confiança média")

    def test_valor_por_ano_mostra_tambem_o_mes_e_media_unica_entra_na_conta(self):
        fontes = fonte(46000, 50000, moeda="USD", periodo="ano"), fonte(64000, 64000, "b", moeda="USD", periodo="ano")
        self.assertEqual(self.linha(caso(), resposta(1, *fontes, lugar="exterior")),
                         "US$ 56.000 por ano (US$ 4.650 por mês) · mercado: US$ 55.000 a US$ 57.000 por ano "
                         "(a.invalid, b.invalid) · confiança média")

    def test_faixa_toda_abaixo_do_minimo_nao_sugere_e_avisa(self):
        texto = self.linha(caso(trechos=["R$ 3.000 a R$ 4.000"]), resposta(anuncio=faixa(3000, 4000)))
        self.assertTrue(texto.startswith("sem sugestão") and "abaixo do seu mínimo" in texto, texto)


class TestRodada(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        perfil = os.path.join(self.d, "perfil")
        s.gravar(os.path.join(perfil, "respostas_candidatura.json"),
                 {"salario": {"clt_mensal_brl": 8000, "pj_mensal_brl": 10000, "exterior_mensal_usd": 1500}})
        s.gravar(os.path.join(perfil, "criterios.json"),
                 {"remuneracao": {"minimos": [{"regime": "CLT", "valor": 5000}, {"regime": "PJ", "valor": 6000}]}})
        s.gravar(os.path.join(perfil, "salarios", "informados.json"), {"x:a:1": {"valor": "R$ 8.000", "desfecho": "recusada"}})
        self.vagas = os.path.join(self.d, "vagas.json")
        s.gravar(self.vagas, {"vagas": [
            {"chave": "x:a:1", "empresa": "Empresa", "cargo": "PO", "localidade": "Brasil", "modalidade": "remoto",
             "descricao": "Vaga CLT.", "status": "vazou?", "pretensao": "vazou?"},
            {"chave": "x:a:2", "empresa": "Outra", "cargo": "PM", "descricao": "texto"}]})

    def rodar(self, *args):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = s.main([*args, "--rodada", "r1"], raiz=self.d)
        return codigo, saida.getvalue() + erro.getvalue()

    def test_do_preparo_a_sugestao(self):
        self.assertEqual(self.rodar("preparar", "--vagas", self.vagas)[0], 0)
        pasta = os.path.join(self.d, "perfil", "salarios", "rodadas", "r1")
        self.assertEqual(set(s.ler(os.path.join(pasta, "casos", "01.json"))),
                         {"n", "chave", "empresa", "cargo", "localidade", "modalidade", "contrato", "faixa_da_fonte", "trechos"})
        self.assertEqual(self.rodar("calcular")[0], 1)  # o agente ainda não gravou
        s.gravar(os.path.join(pasta, "pesquisa.json"), [resposta(1)])
        self.assertEqual(self.rodar("calcular")[0], 1)  # falta um caso
        s.gravar(os.path.join(pasta, "pesquisa.json"), [resposta(1, fonte(6000, 7000)), resposta(2)])
        codigo, texto = self.rodar("calcular")
        self.assertEqual(codigo, 0)
        self.assertIn("Pretensão: R$ 6.500 por mês (CLT); se for PJ, R$ 8.000 por mês · mercado CLT: "
                      "R$ 6.000 a R$ 7.000 por mês (a.invalid) · confiança média", texto)
        self.assertIn("Pretensão: R$ 8.000 por mês (CLT); se for PJ, R$ 10.000 por mês · seu valor padrão", texto)
        self.assertIn("Informado antes: R$ 8.000 (recusada)", texto)
        self.assertEqual([r["sugestao"]["valor"] for r in s.ler(os.path.join(pasta, "resultado.json"))], [6500, 8000])

    def test_so_as_vagas_escolhidas_e_chave_errada_e_recusada(self):
        self.assertEqual(self.rodar("preparar", "--vagas", self.vagas, "--so", "x:a:2", "x:a:9")[0], 1)
        self.assertEqual(self.rodar("preparar", "--vagas", self.vagas, "--so", "x:a:2")[0], 0)
        casos = os.path.join(self.d, "perfil", "salarios", "rodadas", "r1", "casos")
        self.assertEqual([s.ler(os.path.join(casos, nome))["chave"] for nome in os.listdir(casos)], ["x:a:2"])

    def test_rodada_repetida_sem_arquivo_ou_com_caminho_e_recusada(self):
        self.assertEqual(self.rodar("preparar")[0], 1)
        self.assertEqual(self.rodar("preparar", "--vagas", self.vagas)[0], 0)
        self.assertEqual(self.rodar("preparar", "--vagas", self.vagas)[0], 1)
        with self.assertRaises(s.RodadaInvalida):
            s._pasta(self.d, "../fora")


if __name__ == "__main__":
    unittest.main()
