"""Agregador 4dayweek, repetição entre agregadores e cadastro da expansão. Dados FICTÍCIOS."""

import json
import unittest
import urllib.error
from unittest import mock

import agente_vagas
import conectores
import fila
import novidades
import portais
from conectores import Fonte
from localizacao import ALCANCA, CONFIRMAR, alcance

FONTE = Fonte("4dayweek", "4dayweek", "Brazil", chave="4dayweek:Brazil")
HIMALAYAS = Fonte("Himalayas", "himalayas", "BR", chave="himalayas:BR")
DIRETA = Fonte("Empresa Direta", "greenhouse", "direta", chave="greenhouse:direta")


def local(pais="Brazil", cidade="São Paulo", arranjo="hybrid"):
    return {"city": cidade, "country": pais, "work_arrangement": arranjo}


def job(n, titulo="Senior Product Manager", empresa="Empresa Flexível", mundo=False, **extra):
    return {"id": f"id-{n}", "slug": f"vaga-{n}", "title": titulo, "url": f"https://4dayweek.io/job/vaga-{n}",
            "company": {"name": empresa, "hires_worldwide": mundo}, "work_arrangement": "hybrid",
            "locations": [local()], "description": "**Você vai:** evoluir o [checkout](https://x.invalid)", **extra}


class TestLeitura(unittest.TestCase):
    def test_empresa_link_local_modalidade_e_descricao(self):
        (v,), total, incompletas = conectores.ler(FONTE, {"data": [job(1)]})
        self.assertEqual(v, {"empresa": "Empresa Flexível", "id": "vaga-1", "cargo": "Senior Product Manager",
                             "localidade": "São Paulo, Brazil", "link": "https://4dayweek.io/job/vaga-1",
                             "modalidade": "híbrido", "descricao": "Você vai: evoluir o checkout"})
        self.assertEqual((total, incompletas), (1, 0))

    def test_o_local_do_brasil_vem_primeiro_e_manda_na_modalidade(self):
        j = job(1, work_arrangement="remote", locations=[local("Mexico", "Mexico City", "remote"), local()])
        self.assertEqual(conectores.local_4dayweek(j), ("São Paulo, Brazil; Mexico City, Mexico", "híbrido"))

    def test_sem_local_so_e_global_quando_a_empresa_declara(self):
        for mundo, esperado, resultado in ((True, "Remoto, global", ALCANCA), (False, "", CONFIRMAR)):
            with self.subTest(mundo=mundo):
                lugar, modalidade = conectores.local_4dayweek(job(1, mundo=mundo, locations=None,
                                                                  work_arrangement="remote"))
                self.assertEqual((lugar, modalidade), (esperado, "remoto"))
                self.assertEqual(alcance(lugar, modalidade, "")[0], resultado)

    def test_presencial_sem_local_nao_vira_global(self):
        j = job(1, mundo=True, locations=[], work_arrangement="onsite")
        self.assertEqual(conectores.local_4dayweek(j), ("", "presencial"))

    def test_incompleta_e_contada_e_link_de_fora_nao_entra(self):
        vagas, total, incompletas = conectores.ler(FONTE, {"data": [
            job(1), job(2, title=""), job(3, company=None), job(4, url="https://outro.invalid/4")]})
        self.assertEqual(([v["id"] for v in vagas], total, incompletas), (["vaga-1"], 4, 3))

    def test_formato_inesperado_e_falha_visivel(self):
        for dados in ([], {}, {"data": None}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                conectores.ler(FONTE, dados)

    def test_markdown_vira_uma_linha_por_bloco(self):
        self.assertEqual(conectores.markdown_para_texto("## Requisitos\n\n* **5 anos** de `SQL`\n- Inglês\n"),
                         "Requisitos\n- 5 anos de SQL\n- Inglês")
        self.assertEqual(conectores.markdown_para_texto(None), "")


class TestBusca(unittest.TestCase):
    def test_segue_as_paginas_ate_acabar(self):
        pedidos = []

        def falso(url):
            pedidos.append(url)
            return {"data": [job(len(pedidos))], "has_more": len(pedidos) < 3}

        dados = conectores.buscar_4dayweek(FONTE, falso)
        self.assertEqual([j["slug"] for j in dados["data"]], ["vaga-1", "vaga-2", "vaga-3"])
        base = "https://4dayweek.io/api/v2/jobs?country=Brazil&category=product&limit=100&page="
        self.assertEqual(pedidos, [base + p for p in "123"])

    def test_pagina_sem_lista_derruba_a_fonte(self):
        with self.assertRaises(ValueError):
            conectores.buscar_4dayweek(FONTE, lambda url: {"error": "x"})


class TestMotor(unittest.TestCase):
    def coletar(self, fontes, *jobs):
        guid = "https://himalayas.app/companies/remota/jobs/pm"
        respostas = {
            "4dayweek:Brazil": {"data": list(jobs)},
            "greenhouse:direta": {"jobs": []},
            "smartrecruiters:Experian": {"content": []},
            "himalayas:BR": {"jobs": [{"guid": guid, "title": "Product Manager", "companyName": "Remota",
                                       "applicationLink": guid, "locationRestrictions": ["Brazil"]}]}}
        vagas, rel = agente_vagas.coletar(fontes, lambda f: respostas[f.chave])
        self.assertEqual([r["erro"] for r in rel], [None] * len(fontes))
        return [(v["empresa"], v["cargo"], v["fonte"]) for v in vagas]

    def test_empresa_com_quadro_proprio_nao_se_repete(self):
        self.assertEqual(self.coletar([DIRETA, FONTE], job(1, empresa="EMPRESA DIRETA")), [])

    def test_empresa_que_o_agregador_chama_por_outro_nome(self):
        serasa = next(f for f in agente_vagas.FONTES if f.chave == "smartrecruiters:Experian")
        self.assertEqual(self.coletar([serasa, FONTE], job(1, empresa="Experian")), [])
        self.assertEqual(len(self.coletar([DIRETA, FONTE], job(1, empresa="Experian"))), 1)  # só se ela está na lista

    def test_a_mesma_vaga_em_dois_agregadores_entra_uma_vez(self):
        vagas = self.coletar([HIMALAYAS, FONTE], job(1, "product manager", "REMOTA"), job(2, "Head of Product", "Remota"))
        self.assertEqual(vagas, [("Remota", "Product Manager", "himalayas:BR"),
                                 ("Remota", "Head of Product", "4dayweek:Brazil")])

    def test_duas_vagas_iguais_no_mesmo_agregador_continuam_duas(self):
        self.assertEqual(len(self.coletar([FONTE], job(1), job(2))), 2)


class TestNovaTentativa(unittest.TestCase):
    FONTE = conectores.Fonte("Empresa", "lever", "empresa", chave="lever:empresa")

    def coletar(self, *respostas):
        buscar = mock.Mock(side_effect=respostas)
        with mock.patch.object(agente_vagas.time, "sleep"):
            _, rel = agente_vagas.coletar([self.FONTE], buscar)
        return rel[0]["ok"], buscar.call_count

    def http(self, codigo):
        return urllib.error.HTTPError("https://x.invalid", codigo, "erro", {}, None)

    def test_erro_passageiro_tem_uma_segunda_chance(self):
        for erro in (self.http(502), TimeoutError("demorou"), urllib.error.URLError(TimeoutError("demorou"))):
            with self.subTest(erro=erro):
                self.assertEqual(self.coletar(erro, []), (True, 2))
        self.assertEqual(self.coletar(self.http(503), self.http(503), []), (False, 2))

    def test_bloqueio_e_quadro_inexistente_nao_sao_repetidos(self):
        for erro in (self.http(403), self.http(404), self.http(429), OSError("rede caiu")):
            with self.subTest(erro=erro):
                self.assertEqual(self.coletar(erro, []), (False, 1))


class TestTrocaDeFonte(unittest.TestCase):
    """A empresa entra na lista com quadro próprio: a decisão já tomada acompanha a vaga."""
    ANTIGA = "himalayas:BR:direta/pm"

    def setUp(self):
        self.fila = fila.vazia()
        self.fila["vagas"][self.ANTIGA] = {
            "status": fila.APLICADO, "observacao": "enviada", "marcado_em": "2026-12-20", "primeira_vez": "2026-12-19",
            "fonte": "himalayas:BR", "id": "direta/pm", "empresa": "Empresa Direta®", "cargo": "Product Manager",
            "link": "https://himalayas.app/x", "localidade": "Brasil", "modalidade": "remoto",
            "nova": False, "situacao_busca": fila.PRESENTE}

    def juntar(self, *vagas):
        finais = [{"fonte": "inhire:direta", "empresa": "Empresa Direta", "cargo": "Product Manager",
                   "localidade": "Brasil", "modalidade": "remoto", "link": f"https://direta.invalid/{i}",
                   "id": str(i), **v} for i, v in enumerate(vagas, 1)]
        avaliacao = {"vale": fila.SIM, "forca": "média", "ordem": 1, "sinais": [], "pendencias": []}
        rel = [{"empresa": "Empresa Direta", "token": "inhire:direta", "ok": True, "erro": None}]
        return fila.juntar(self.fila, finais, [avaliacao] * len(finais), set(), rel,
                           {"inhire:direta": {"tipo": novidades.INICIAL}}, "2026-12-26")

    def test_um_cartao_so_com_a_marcacao_e_o_link_oficial(self):
        self.fila["vagas"]["lever:x:9"] = {**self.fila["vagas"][self.ANTIGA], "fonte": "lever:x", "id": "9",
                                           "empresa": "Outra", "status": fila.EM_ESPERA,
                                           "aguardando": {"vaga": self.ANTIGA}}
        vagas = self.juntar({})["vagas"]
        self.assertEqual(set(vagas), {"inhire:direta:1", "lever:x:9"})
        v = vagas["inhire:direta:1"]
        self.assertEqual((v["status"], v["observacao"], v["primeira_vez"], v["link"], v["fonte"]),
                         (fila.APLICADO, "enviada", "2026-12-19", "https://direta.invalid/1", "inhire:direta"))
        self.assertEqual(vagas["lever:x:9"]["aguardando"], {"vaga": "inhire:direta:1"})

    def test_na_duvida_ficam_dois_cartoes(self):
        for caso, vagas in {"outro cargo": [{"cargo": "Product Owner"}], "outra modalidade": [{"modalidade": "híbrido"}],
                            "outra empresa": [{"empresa": "Direta"}], "duas iguais no quadro": [{}, {}]}.items():
            with self.subTest(caso=caso):
                r = self.juntar(*vagas)["vagas"]
                self.assertEqual(r[self.ANTIGA]["status"], fila.APLICADO)
                self.assertEqual({e["status"] for k, e in r.items() if k != self.ANTIGA}, {fila.A_REVISAR})
                self.assertEqual(len(r), 1 + len(vagas))

    def test_modalidade_distingue_e_quadro_sem_modalidade_vale(self):
        r = self.juntar({"modalidade": "híbrido"}, {})["vagas"]
        self.assertEqual({k: e["status"] for k, e in r.items()},
                         {"inhire:direta:1": fila.A_REVISAR, "inhire:direta:2": fila.APLICADO})
        self.assertEqual(list(self.juntar({"modalidade": None})["vagas"]), ["inhire:direta:1"])

    def test_vaga_de_quadro_oficial_nunca_troca_de_chave(self):
        self.fila["vagas"][self.ANTIGA]["fonte"] = "lever:outra"
        self.assertEqual(len(self.juntar({})["vagas"]), 2)


class TestConfirmacao(unittest.TestCase):
    LINK = "https://4dayweek.io/job/vaga-1?ref=x"

    def confirmar(self, status, corpo=""):
        pedidos = []

        def abrir(url, cabecalhos=None):
            pedidos.append(url)
            return status, corpo
        r = portais.confirmar(self.LINK, abrir)
        self.assertEqual(pedidos, ["https://4dayweek.io/api/v2/jobs/vaga-1"])  # a API, nunca a página
        return r

    def test_aberta(self):
        r = self.confirmar(200, json.dumps(job(1)))
        self.assertEqual((r["estado"], r["cargo"], r["localidade"]),
                         (portais.ABERTA, "Senior Product Manager", "São Paulo, Brazil"))

    def test_sair_do_agregador_nao_prova_que_a_empresa_encerrou(self):
        r = self.confirmar(404)
        self.assertEqual(r["estado"], portais.NAO_LISTADA)
        self.assertEqual(portais.disponibilidade(r["estado"]), portais.DISP_A_CONFIRMAR)

    def test_falhas(self):
        for status, corpo in ((None, "tempo esgotado"), (429, ""), (200, "{}"), (200, "não é json")):
            with self.subTest(status=status, corpo=corpo):
                self.assertEqual(self.confirmar(status, corpo)["estado"], portais.FALHOU)


class TestCadastro(unittest.TestCase):
    def test_expansao_cadastrada_sem_repetir_chave(self):
        chaves = [f.chave for f in agente_vagas.FONTES]
        self.assertEqual(len(chaves), len(set(chaves)))
        for c in ("4dayweek:Brazil", "inhire:solfacil", "ashby:careers.mural", "greenhouse:intercom", "lever:distru"):
            self.assertIn(c, chaves)

    def test_fora_apostas_paginas_internas_e_quadros_de_outra_empresa(self):
        chaves = {f.chave.lower() for f in agente_vagas.FONTES}
        self.assertFalse(chaves & {
            "inhire:estrelabet", "inhire:stellargaming", "inhire:flutterbrazil", "inhire:betmgm", "inhire:reidopitaco",
            "ashby:growetalents", "greenhouse:sportygroup",  # apostas
            "inhire:azion", "inhire:cayena", "inhire:frameworkdigital",  # página marcada como interna
            "inhire:asa"})  # indústria de alimentos, não o banco ASA

    def test_outros_nomes_apontam_para_fontes_da_lista(self):
        self.assertLessEqual(set(agente_vagas.OUTROS_NOMES), {f.chave for f in agente_vagas.FONTES})


if __name__ == "__main__":
    unittest.main()
