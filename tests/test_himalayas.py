"""Agregador Himalayas, filtro por local da Lever e novidades por fonte. Dados FICTÍCIOS."""

import unittest
from urllib.parse import parse_qs, urlsplit

import agente_vagas
import conectores
import novidades
import portais
from conectores import Fonte
from localizacao import ALCANCA, alcance

FONTE = Fonte("Himalayas", "himalayas", "BR", chave="himalayas:BR")
DIRETA = Fonte("Empresa Direta", "greenhouse", "direta", chave="greenhouse:direta")
AGORA = 1_800_000_000


def job(n, titulo="Senior Product Manager", empresa="Empresa Remota", **extra):
    guid = f"https://himalayas.app/companies/empresa-remota/jobs/vaga-{n}"
    return {"guid": guid, "title": titulo, "companyName": empresa, "applicationLink": guid + "?utm_source=api",
            "locationRestrictions": ["Brazil"], "seniority": ["Senior"], "expiryDate": AGORA + 10**9,
            "description": "<p>Evoluir o marketplace.</p>", **extra}


class TestLeitura(unittest.TestCase):
    def ler(self, *jobs):
        return conectores.ler_himalayas({"jobs": list(jobs)}, "Himalayas", agora=AGORA)

    def test_empresa_link_local_e_modalidade(self):
        (v,), total, incompletas = self.ler(job(1))
        self.assertEqual((v["empresa"], v["id"], v["localidade"], v["modalidade"]),
                         ("Empresa Remota", "empresa-remota/vaga-1", "Brasil", "remoto"))
        # Condição de uso: o link de candidatura é o deles, sem troca.
        self.assertEqual(v["link"], "https://himalayas.app/companies/empresa-remota/jobs/vaga-1?utm_source=api")
        self.assertEqual((v["descricao"], total, incompletas), ("Evoluir o marketplace.", 1, 0))

    def test_faixa_salarial_so_quando_completa(self):
        casos = {(3000, 6000, "USD", "monthly"): {"min": 3000, "max": 6000, "moeda": "USD", "periodo": "mês"},
                 (5000, 10000, "BRL", "monthly"): {"min": 5000, "max": 10000, "moeda": "BRL", "periodo": "mês"},
                 (None, None, "USD", "annual"): None, (3000, None, "USD", "monthly"): None, (0, 5, "USD", "hourly"): None,
                 (60, 50, "USD", "hourly"): None, (1, 2, "GBP", "annual"): None, (1, 2, "USD", "weekly"): None}
        for (minimo, maximo, moeda, periodo), esperada in casos.items():
            with self.subTest(faixa=(minimo, maximo, moeda, periodo)):
                (v,), *_ = self.ler(job(1, minSalary=minimo, maxSalary=maximo, currency=moeda, salaryPeriod=periodo))
                self.assertEqual(v["faixa"], esperada)

    def test_paises(self):
        casos = {("Brazil",): "Brasil", (): "Remoto, global", ("Argentina", "Brazil"): "Brasil e mais 1 país",
                 ("Argentina", "Brazil", "Chile"): "Brasil e mais 2 países"}
        for paises, esperado in casos.items():
            with self.subTest(paises=paises):
                local = conectores.localidade_himalayas(list(paises))
                self.assertEqual(local, esperado)
                self.assertEqual(alcance(local, "remoto", "")[0], ALCANCA)

    def test_expirada_e_junior_ficam_fora_e_incompleta_e_contada(self):
        vagas, total, incompletas = self.ler(
            job(1), job(2, expiryDate=AGORA - 1), job(3, seniority=["Entry-level"]),
            job(4, seniority=["Entry-level", "Mid-level"]), job(5, applicationLink="https://outro.invalid/x"),
            job(6, companyName=""))
        self.assertEqual([v["id"][-1] for v in vagas], ["1", "4"])
        self.assertEqual((total, incompletas), (6, 2))

    def test_formato_inesperado_e_falha_visivel(self):
        for dados in ([], {}, {"jobs": None}):
            with self.assertRaises(ValueError):
                conectores.ler_himalayas(dados, "Himalayas")


class TestBusca(unittest.TestCase):
    def test_pagina_ate_a_vazia_e_nao_repete_vaga(self):
        pedidos = []

        def falso(url):
            q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
            pedidos.append((q["q"], q["page"]))
            self.assertEqual((q["country"], q["sort"]), ("BR", "recent"))
            return {"jobs": [job(1), job(int(q["page"]) + 1)] if int(q["page"]) < 3 else []}

        dados = conectores.buscar_himalayas(FONTE, falso)
        self.assertEqual(sorted(j["guid"][-1] for j in dados["jobs"]), ["1", "2", "3"])
        self.assertEqual(len(pedidos), 3 * len(conectores.HIMALAYAS_BUSCAS))

    def test_pagina_sem_lista_derruba_a_fonte(self):
        with self.assertRaises(ValueError):
            conectores.buscar_himalayas(FONTE, lambda url: {"erro": "x"})

    def test_filtro_documentado_da_lever_entra_na_url(self):
        f = Fonte("Intermediária", "lever", "exemplo", chave="lever:exemplo", filtro="&location=Brazil")
        self.assertEqual(f.url, "https://api.lever.co/v0/postings/exemplo?mode=json&location=Brazil")
        self.assertEqual(DIRETA.filtro, "")


class TestMotor(unittest.TestCase):
    def coletar(self, *jobs):
        respostas = {"himalayas:BR": {"jobs": list(jobs)}, "greenhouse:direta": {"jobs": [
            {"id": 9, "title": "Product Manager", "location": {"name": "Brasil"}, "absolute_url": "https://exemplo.invalid/9"}]}}
        return agente_vagas.coletar([DIRETA, FONTE], lambda f: respostas[f.chave])

    def test_empresa_com_quadro_proprio_nao_se_repete(self):
        vagas, _ = self.coletar(job(1), job(2, empresa="EMPRESA DIRETA"))
        self.assertEqual([(v["empresa"], v["fonte"]) for v in vagas],
                         [("Empresa Direta", "greenhouse:direta"), ("Empresa Remota", "himalayas:BR")])

    def test_fim_do_nome_da_empresa_nao_repete_a_vaga(self):
        vagas, _ = self.coletar(job(1, empresa="Empresa Direta S.A."), job(2, empresa="Empresa Direta Brasil"))
        self.assertEqual([v["fonte"] for v in vagas], ["greenhouse:direta"])

    def test_fim_do_nome_so_sai_quando_nao_distingue(self):
        for nome, esperado in (("Nubank S/A", "nubank"), ("Nubank do Brasil Ltda.", "nubank"), ("Brasil", "brasil"),
                               ("Brasil Paralelo", "brasil paralelo"), ("Visa", "visa")):
            with self.subTest(nome=nome):
                self.assertEqual(agente_vagas.nome_da_empresa(nome), esperado)

    def test_novidade_e_por_fonte_mesmo_com_varias_empresas(self):
        vagas, rel = self.coletar(job(1))
        _, estado, sit = novidades.comparar(vagas, rel, novidades.estado_vazio(), "2026-12-23T10:00:00-03:00")
        self.assertEqual(sit["himalayas:BR"]["tipo"], novidades.INICIAL)
        self.assertEqual(estado["fontes"]["himalayas:BR"]["ids"], ["empresa-remota/vaga-1"])
        vagas, rel = self.coletar(job(1), job(2, empresa="Outra Remota"))
        novas, _, sit = novidades.comparar(vagas, rel, estado, "2026-12-24T10:00:00-03:00")
        self.assertEqual(novas, {("Outra Remota", "empresa-remota/vaga-2")})
        self.assertEqual(sit["himalayas:BR"]["novas_no_board"], 1)

    def test_fontes_cadastradas(self):
        chaves = [f.chave for f in agente_vagas.FONTES]
        self.assertEqual(len(chaves), len(set(chaves)))
        for c in ("himalayas:BR", "ashby:kraken.com", "greenhouse:okx", "lever:jobgether"):
            self.assertIn(c, chaves)


class TestConfirmacao(unittest.TestCase):
    LINK = "https://himalayas.app/companies/empresa-remota/jobs/vaga-1?utm_source=api"

    def test_aberta_encerrada_e_falha(self):
        import json
        pedidos = []

        def abrir(status, corpo=""):
            def f(url, cabecalhos=None):
                pedidos.append(url)
                return status, corpo
            return f
        r = portais.confirmar(self.LINK, abrir(200, json.dumps({"job": job(1)})))
        self.assertEqual((r["estado"], r["cargo"], r["localidade"]), (portais.ABERTA, "Senior Product Manager", "Brasil"))
        self.assertEqual(pedidos, ["https://himalayas.app/jobs/api/companies/empresa-remota/jobs/vaga-1"])
        self.assertEqual(portais.confirmar(self.LINK, abrir(404))["estado"], portais.ENCERRADA)
        self.assertEqual(portais.confirmar(self.LINK, abrir(429))["estado"], portais.FALHOU)


if __name__ == "__main__":
    unittest.main()
