"""Google (feed XML) e portais lidos pelo mapa do site: Uber, Eightfold e Workday. Dados FICTÍCIOS."""

import gzip
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import agente_vagas  # noqa: E402
import conectores  # noqa: E402
import mapas  # noqa: E402
import portais  # noqa: E402
from conectores import Fonte  # noqa: E402

UBER = Fonte("Empresa U", "uber", "uber", chave="uber:uber")
EIGHT = Fonte("Empresa E", "eightfold", "ficticia", chave="eightfold:ficticia", filtro="?domain=ficticia.invalid")
WORK = Fonte("Empresa W", "workday", "ficticia.wd1.myworkdayjobs.com/vagas",
             chave="workday:ficticia.wd1.myworkdayjobs.com/vagas")
POR_CHAVE = {f.chave: f for f in agente_vagas.FONTES}


def url_uber(n):
    return f"https://jobs.uber.com/en/jobs/{n}/"


def mapa(*paginas):
    urls = "".join(f"<url><loc>{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for u, d in paginas)
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'


def local(pais="Brazil", cidade="São Paulo", estado="SP"):
    return {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": cidade,
                                          "addressRegion": estado, "addressCountry": pais}}


def pagina(titulo="Product Manager", **campos):
    dados = {"@type": "JobPosting", "title": titulo, "description": "<p>Requisitos:</p><li>SQL</li>",
             "jobLocation": local(), **campos}
    return f'<html><script type="application/ld+json">{json.dumps(dados)}</script></html>'


def http(codigo):
    return urllib.error.HTTPError("https://exemplo.invalid", codigo, "x", {}, None)


class Site:
    """Substitui a rede: endereço -> texto ou exceção. Guarda os pedidos."""

    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def __call__(self, url):
        self.pedidos.append(url)
        r = self.respostas[url]
        if isinstance(r, Exception):
            raise r
        return r


class ComPasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = tmp.name
        sem_espera = mock.patch.object(mapas, "INTERVALO", 0)
        sem_espera.start()
        self.addCleanup(sem_espera.stop)


class TestFontes(unittest.TestCase):
    def test_enderecos_publicos(self):
        self.assertEqual({c: POR_CHAVE[c].url for c in (
            "google:google", "uber:uber", "eightfold:mercadolibre", "smartrecruiters:FEMSA",
            "workday:coke.wd1.myworkdayjobs.com/coca-cola-careers")}, {
            "google:google": "https://www.google.com/about/careers/applications/jobs/feed.xml",
            "uber:uber": "https://jobs.uber.com/en/jobs/sitemap.xml",
            "eightfold:mercadolibre":
                "https://mercadolibre.eightfold.ai/careers/sitemap.xml?domain=mercadolibre.com",
            "smartrecruiters:FEMSA": "https://api.smartrecruiters.com/v1/companies/FEMSA/postings?country=br",
            "workday:coke.wd1.myworkdayjobs.com/coca-cola-careers":
                "https://coke.wd1.myworkdayjobs.com/coca-cola-careers/siteMap.xml"})

    def test_portal_com_regras_que_proibem_nao_entra(self):
        for f in agente_vagas.FONTES:
            self.assertNotRegex(f.url, r"apple\.com|metacareers\.com|facebook\.com|gupy\.io")


class TestGoogle(unittest.TestCase):
    def feed(self, *jobs):
        return f"<?xml version='1.0'?><jobs><updated>x</updated>{''.join(jobs)}</jobs>"

    def job(self, n=1, titulo="Product Manager", pais="Brazil", hibrida="No", remota="No"):
        return (f"<job><jobid>{n}</jobid><title>{titulo}</title><description>&lt;p&gt;SQL&lt;/p&gt;</description>"
                f"<url>https://careers.google.com/jobs/results/{n}-pm/</url><isRemote>{remota}</isRemote>"
                f"<isHybrid>{hibrida}</isHybrid><locations><location><city>São Paulo</city>"
                f"<state>State of São Paulo</state><country>{pais}</country></location></locations></job>")

    def test_so_as_do_brasil_e_com_modalidade_declarada(self):
        vagas, total, inc = conectores.ler_google(self.feed(
            self.job(1), self.job(2, pais="United States"), self.job(3, hibrida="Yes", remota="Yes"),
            self.job(4, remota="Yes"), self.job(5, titulo="")), "Google")
        self.assertEqual((total, inc, [v["id"] for v in vagas]), (4, 1, ["1", "3", "4"]))
        self.assertEqual(vagas[0], {
            "empresa": "Google", "id": "1", "cargo": "Product Manager", "localidade": "São Paulo, Brasil",
            "link": "https://careers.google.com/jobs/results/1-pm/", "modalidade": None, "descricao": "SQL"})
        self.assertEqual([v["modalidade"] for v in vagas[1:]], ["híbrido", "remoto"])

    def test_formato_inesperado_e_erro(self):
        for texto in ("<html>", "", None, "<outra/>"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                conectores.ler_google(texto, "Google")

    def test_confirmar_pelo_feed(self):
        link = "https://careers.google.com/jobs/results/1-pm/"
        def abrir(status, texto):
            return lambda url: (status, texto) if url == portais.FEED_GOOGLE else self.fail(url)
        r = portais.confirmar(link, abrir(200, self.feed(self.job(1))))
        self.assertEqual((r["estado"], r["cargo"], r["localidade"]),
                         ("aberta", "Product Manager", "São Paulo, Brasil"))
        outro = "https://www.google.com/about/careers/applications/jobs/results/9-x"
        self.assertEqual(portais.confirmar(outro, abrir(200, self.feed(self.job(1))))["estado"], "nao_listada")
        for status, texto in ((404, ""), (503, ""), (None, "x"), (200, "<html>")):
            self.assertEqual(portais.confirmar(link, abrir(status, texto))["estado"], "falhou")


class TestMapa(ComPasta):
    def test_endereco_de_outro_site_ou_que_nao_e_vaga_fica_fora(self):
        texto = mapa((url_uber(1), "2026-12-01"), (url_uber(1), ""), ("https://jobs.uber.com/en/teams/", ""),
                     ("https://jobs.uber.com.invalid/en/jobs/2/", ""), ("http://jobs.uber.com/en/jobs/3/", ""))
        self.assertEqual([p["id"] for p in mapas.paginas_do_mapa(texto, "uber", "jobs.uber.com")], ["1"])
        outro = mapa(("https://outra.eightfold.ai/careers/job/1-product-manager-brazil", ""))
        self.assertEqual(mapas.paginas_do_mapa(outro, "eightfold", "ficticia.eightfold.ai"), [])

    def test_mapa_ilegivel_e_erro(self):
        for texto in ("<html><p>", "", "<sitemapindex/>"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                mapas.paginas_do_mapa(texto, "uber", "jobs.uber.com")

    def test_endereco_evita_abrir_pagina_a_toa(self):
        base = "https://ficticia.eightfold.ai/careers/job/"
        abre = {base + "1-gerente-s%C3%AAnior-de-produto-sudeste-brazil?domain=x": True,
                base + "2-product-specialist-brazil?domain=x": True,
                base + "3-product-manager-buenos-aires-argentina?domain=x": False,
                base + "4-analista-de-dados-brazil?domain=x": False,
                base + "5-production-operator-brazil?domain=x": False}
        lidas = mapas.paginas_do_mapa(mapa(*[(u, "") for u in abre]), "eightfold", "ficticia.eightfold.ai")
        self.assertEqual([mapas.vale_abrir("eightfold", p) for p in lidas], list(abre.values()))
        w = "https://ficticia.wd1.myworkdayjobs.com/vagas/job/"
        lidas = mapas.paginas_do_mapa(mapa((w + "Brazil---Rio/Product-Owner--Digital_R-10", ""),
                                           (w + "Production-Operator_R-11", "")),
                                      "workday", "ficticia.wd1.myworkdayjobs.com")
        self.assertEqual([(p["id"], mapas.vale_abrir("workday", p)) for p in lidas], [("R-10", True), ("R-11", False)])

    def test_le_a_vaga_e_guarda_o_que_ja_leu(self):
        site = Site({UBER.url: mapa((url_uber(1), "2026-12-01"), (url_uber(2), "2026-12-02")),
                     url_uber(1): pagina(), url_uber(2): pagina(jobLocation=local("India", "Bengaluru", "KA"))})
        vagas, total, inc = conectores.ler(UBER, mapas.buscar(UBER, site, self.pasta))
        self.assertEqual((total, inc), (2, 0))
        self.assertEqual(vagas, [{"empresa": "Empresa U", "id": "1", "cargo": "Product Manager",
                                  "localidade": "São Paulo, SP, Brasil", "link": url_uber(1),
                                  "modalidade": None, "descricao": "Requisitos:\n- SQL"}])
        site.pedidos.clear()
        self.assertEqual(conectores.ler(UBER, mapas.buscar(UBER, site, self.pasta))[0], vagas)
        self.assertEqual(site.pedidos, [UBER.url])  # nenhuma página reaberta

    def test_data_nova_no_mapa_rele_e_vaga_que_saiu_do_mapa_some(self):
        site = Site({UBER.url: mapa((url_uber(1), "2026-12-01"), (url_uber(2), "2026-12-01")),
                     url_uber(1): pagina(), url_uber(2): pagina("Product Owner")})
        mapas.buscar(UBER, site, self.pasta)
        site.respostas.update({UBER.url: mapa((url_uber(1), "2026-12-09")), url_uber(1): pagina("Group PM")})
        site.pedidos.clear()
        dados = mapas.buscar(UBER, site, self.pasta)
        self.assertEqual([v["cargo"] for v in dados["vagas"]], ["Group PM"])
        self.assertEqual(site.pedidos, [UBER.url, url_uber(1)])

    def test_vaga_de_fora_do_brasil_nao_e_reaberta_nem_com_data_nova(self):
        site = Site({UBER.url: mapa((url_uber(1), "2026-12-01")),
                     url_uber(1): pagina(jobLocation=local("India", "Bengaluru", "KA"))})
        self.assertEqual(mapas.buscar(UBER, site, self.pasta)["vagas"], [])
        site.respostas[UBER.url] = mapa((url_uber(1), "2026-12-09"))
        site.pedidos.clear()
        self.assertEqual(mapas.buscar(UBER, site, self.pasta)["pendentes"], 0)
        self.assertEqual(site.pedidos, [UBER.url])

    def test_leitura_e_lenta_de_proposito(self):
        site = Site({UBER.url: mapa(*[(url_uber(n), "") for n in (1, 2, 3)]),
                     **{url_uber(n): pagina() for n in (1, 2, 3)}})
        with mock.patch.object(mapas, "INTERVALO", 1.5), mock.patch.object(mapas.time, "sleep") as dormir:
            mapas.buscar(UBER, site, self.pasta)
        self.assertEqual([c.args for c in dormir.call_args_list], [(1.5,)] * 3)

    def test_teto_por_busca_comeca_pelas_mais_recentes(self):
        site = Site({UBER.url: mapa(*[(url_uber(n), f"2026-12-0{n}") for n in (1, 2, 3)]),
                     **{url_uber(n): pagina(f"PM {n}") for n in (1, 2, 3)}})
        with mock.patch.object(mapas, "PAGINAS_POR_BUSCA", 2):
            primeira = mapas.buscar(UBER, site, self.pasta)
            self.assertEqual(({v["id"] for v in primeira["vagas"]}, primeira["pendentes"]), ({"2", "3"}, 1))
            segunda = mapas.buscar(UBER, site, self.pasta)
            self.assertEqual(({v["id"] for v in segunda["vagas"]}, segunda["pendentes"]), ({"1", "2", "3"}, 0))

    def test_bloqueio_para_a_leitura_e_nao_parece_em_dia(self):
        site = Site({UBER.url: mapa(*[(url_uber(n), "") for n in range(1, 40)]),
                     **{url_uber(n): http(429) for n in range(1, 40)}})
        with self.assertRaises(urllib.error.HTTPError):
            mapas.buscar(UBER, site, self.pasta)
        self.assertLessEqual(len(site.pedidos), 1 + 2 * mapas.PAGINAS_EM_PARALELO)
        self.assertEqual(os.listdir(self.pasta), [])

    def test_falha_de_uma_pagina_fica_para_a_proxima_busca(self):
        site = Site({UBER.url: mapa(*[(url_uber(n), "") for n in (1, 2, 3)]), url_uber(1): pagina(),
                     url_uber(2): TimeoutError("demorou"), url_uber(3): http(404)})
        dados = mapas.buscar(UBER, site, self.pasta)
        self.assertEqual(([v["id"] for v in dados["vagas"]], dados["pendentes"]), (["1"], 1))
        site.respostas[url_uber(2)] = pagina("Product Owner")
        site.pedidos.clear()
        self.assertEqual(mapas.buscar(UBER, site, self.pasta)["pendentes"], 0)
        self.assertEqual(site.pedidos, [UBER.url, url_uber(2)])  # a 404 não é reaberta

    def test_paginas_sem_os_dados_viram_erro_e_uma_avulsa_nao(self):
        site = Site({UBER.url: mapa((url_uber(1), ""), (url_uber(2), "")),
                     url_uber(1): "<html></html>", url_uber(2): "<html></html>"})
        with self.assertRaises(ValueError):
            mapas.buscar(UBER, site, self.pasta)
        site.respostas[url_uber(2)] = pagina()
        self.assertEqual(mapas.buscar(UBER, site, self.pasta)["pendentes"], 0)

    def test_arquivo_guardado_estragado_e_relido(self):
        site = Site({UBER.url: mapa((url_uber(1), "")), url_uber(1): pagina()})
        for conteudo in ("{quebrado", "[]"):
            with open(os.path.join(self.pasta, "uber_uber.json"), "w", encoding="utf-8") as f:
                f.write(conteudo)
            self.assertEqual(len(mapas.buscar(UBER, site, self.pasta)["vagas"]), 1)

    def test_nada_a_abrir_e_resposta_valida(self):
        site = Site({WORK.url: mapa(("https://ficticia.wd1.myworkdayjobs.com/vagas/job/US/Operator_R-1", ""))})
        self.assertEqual(mapas.buscar(WORK, site, self.pasta), {"vagas": [], "total": 1, "pendentes": 0})


class TestVagaEstruturada(unittest.TestCase):
    def ler(self, **campos):
        return mapas.locais_da_vaga(mapas.vaga_da_pagina(pagina(**campos)))

    def test_paises_e_locais(self):
        casos = [
            (local({"@type": "Country", "name": "BR"}, "", "MG,BR"), (["MG, Brasil"], True, False)),
            (local("Brazil", "Brazil - Rio de Janeiro", ""), (["Rio de Janeiro, Brasil"], True, False)),
            (local("Brasil", "", ""), (["Brasil"], True, False)),
            ([local("United States", "Austin", "TX"), local()], (["São Paulo, SP, Brasil"], True, False)),
            (local("Chile", "Santiago", "Santiago"), (["Santiago, Chile"], False, False)),
            (None, ([], False, False)), ("texto", ([], False, False)),
        ]
        for jl, esperado in casos:
            with self.subTest(local=jl):
                self.assertEqual(self.ler(jobLocation=jl), esperado)

    def test_remota_do_exterior_so_quando_aceita_o_brasil(self):
        fora = local("United States", "Austin", "TX")
        aceita = self.ler(jobLocation=fora, jobLocationType="TELECOMMUTE",
                          applicantLocationRequirements=[{"@type": "Country", "name": "Brazil"}])
        self.assertEqual(aceita, (["Brasil"], True, True))
        self.assertEqual(self.ler(jobLocation=fora, jobLocationType="TELECOMMUTE"),
                         (["Austin, TX, United States"], False, True))

    def test_acha_o_jobposting_entre_outros_blocos(self):
        blocos = ('<script type="application/ld+json">{quebrado</script>'
                  '<script type="application/ld+json">["x", {"@type": "WebSite"}]</script>'
                  '<script type="application/ld+json">{"@graph": [{"@type": ["JobPosting"], "title": "PM"}]}</script>')
        self.assertEqual(mapas.vaga_da_pagina(blocos)["title"], "PM")
        for html in ("", None, "<html>", pagina(titulo=""), '<script type="application/ld+json">null</script>'):
            self.assertIsNone(mapas.vaga_da_pagina(html))

    def test_descricao_em_texto_mantem_as_linhas(self):
        self.assertEqual(conectores.descricao_estruturada("Sobre\n\n  Requisitos: &amp; SQL  \n<b"),
                         "Sobre\nRequisitos: & SQL\n<b")

    def test_formato_inesperado_e_erro(self):
        for dados in (None, [], {}, {"vagas": None}):
            with self.assertRaises(ValueError):
                conectores.ler_mapa(dados, "X")


class TestConfirmarPelaPagina(unittest.TestCase):
    LINKS = (url_uber(1), "https://ficticia.eightfold.ai/careers/job/1-pm-brazil?domain=x",
             "https://ficticia.wd1.myworkdayjobs.com/vagas/job/Brazil/PM_R-1")

    def test_estados(self):
        for link in self.LINKS:
            for resposta, estado in (((200, pagina()), "aberta"), ((200, "<html></html>"), "nao_listada"),
                                     ((404, ""), "encerrada"), ((403, ""), "falhou"), ((None, "x"), "falhou")):
                with self.subTest(link=link, estado=estado):
                    r = portais.confirmar(link, lambda url: resposta if url == link else self.fail(url))
                    self.assertEqual(r["estado"], estado)
        self.assertEqual((r["cargo"], r["localidade"]), ("", ""))


class TestBuscarPagina(unittest.TestCase):
    def resposta(self, corpo, codificacao=None):
        r = mock.MagicMock()
        r.__enter__.return_value = r
        r.read.side_effect = lambda n: corpo[:n]
        r.headers = {"Content-Encoding": codificacao} if codificacao else {}
        return mock.patch("urllib.request.urlopen", return_value=r)

    def test_le_compactado_ou_nao(self):
        with self.resposta("olá".encode()):
            self.assertEqual(agente_vagas.buscar_pagina("https://exemplo.invalid"), "olá")
        with self.resposta(gzip.compress("olá".encode()), "gzip"):
            self.assertEqual(agente_vagas.buscar_pagina("https://exemplo.invalid"), "olá")

    def test_resposta_grande_demais_e_erro_mesmo_compactada(self):
        for corpo, cod in ((b"x" * 200, None), (gzip.compress(b"x" * 5000), "gzip")):
            with self.resposta(corpo, cod), self.assertRaises(ValueError):
                agente_vagas.buscar_pagina("https://exemplo.invalid", limite=100)

    def test_buscar_fonte_escolhe_o_caminho(self):
        with mock.patch.object(agente_vagas, "buscar_pagina", return_value="<jobs/>") as b:
            self.assertEqual(agente_vagas.buscar_fonte(POR_CHAVE["google:google"]), "<jobs/>")
            b.assert_called_once_with(POR_CHAVE["google:google"].url)
        with mock.patch.object(mapas, "buscar", return_value={}) as m:
            agente_vagas.buscar_fonte(UBER)
            m.assert_called_once_with(UBER, agente_vagas.buscar_pagina, agente_vagas.PASTA_MAPAS)


if __name__ == "__main__":
    unittest.main()
