"""Confirma no portal oficial se uma vaga está aberta, pelo link dela.

Só rotas públicas e documentadas de cada plataforma, as mesmas famílias dos conectores:
  Greenhouse:      GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{id}
  Lever:           GET https://api.lever.co/v0/postings/{site}/{id}
  SmartRecruiters: GET https://api.smartrecruiters.com/v1/companies/{empresa}/postings/{id}
  Ashby:           a lista pública do quadro (posting-api/job-board/{quadro})
  InHire:          a lista pública da página de carreira (cabeçalho X-Tenant)
  Teamtailor:      o feed RSS público da página de vagas ({empresa}.teamtailor.com/jobs.rss)
  Google:          o feed XML público com todas as vagas
  Uber, Eightfold e Workday: a página da vaga, só pelos dados estruturados JobPosting (mapas.py)
Sem credenciais, sem rotas internas, sem contornar bloqueios.

Portais que montam a vaga no navegador (Amazon, Meta, Apple e outros) não têm
rota pública documentada: o resultado é NAO_VERIFICAVEL, nunca "aberta". Um link de outro
site que responde 404/410 é só "link quebrado" (NAO_VERIFICAVEL): sem a palavra do portal
oficial, a vaga não é dada como encerrada.

Estados:
  ABERTA          a plataforma devolveu a vaga
  ENCERRADA       a API oficial da plataforma respondeu 404/410 ou "vaga inativa" (definitivo)
  NAO_LISTADA     a lista pública do quadro não tem a vaga (pode ser vaga não listada)
  NAO_VERIFICAVEL não há como confirmar por rota pública (inclui link quebrado fora das plataformas)
  FALHOU          erro de rede, bloqueio (403), 5xx, formato inesperado: nada se conclui

Disponibilidade mostrada na tela: ABERTA -> "Aberta", ENCERRADA -> "Encerrada", o resto ->
"A confirmar" (ver disponibilidade()).
"""

import json
import re
import urllib.error
import urllib.request

from conectores import (descricao_lever, html_para_texto, local_4dayweek, localidade_himalayas,
                        descricao_estruturada, itens_google, localidade_inhire, markdown_para_texto,
                        paginas_teamtailor)
from conectores import CONECTORES
from mapas import ENDERECO_DA_VAGA, locais_da_vaga, vaga_da_pagina

ABERTA, ENCERRADA, NAO_LISTADA, NAO_VERIFICAVEL, FALHOU = (
    "aberta", "encerrada", "nao_listada", "nao_verificavel", "falhou")
DISP_ABERTA, DISP_ENCERRADA, DISP_A_CONFIRMAR = "Aberta", "Encerrada", "A confirmar"


def disponibilidade(estado):
    """Estado da confirmação -> disponibilidade. Só a plataforma oficial encerra."""
    return {ABERTA: DISP_ABERTA, ENCERRADA: DISP_ENCERRADA}.get(estado, DISP_A_CONFIRMAR)
AGENTE = "agente-vagas-prototipo/0.1"

_PORTAIS_NO_NAVEGADOR = {
    "atoz.amazon": "Amazon", "amazon.jobs": "Amazon", "metacareers.com": "Meta",
    "mercadolibre.com": "Mercado Livre", "mercadolivre.com": "Mercado Livre",
    "mercadolibre.com.br": "Mercado Livre", "mercadolivre.com.br": "Mercado Livre",
    "careers.google.com": "Google", "google.com": "Google", "jobs.apple.com": "Apple",
    "careers.microsoft.com": "Microsoft", "linkedin.com": "LinkedIn",
}
_RE_GREENHOUSE = re.compile(r"^https://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_app\?for=)?"
                            r"([\w-]+)/jobs/(\d+)")
_RE_LEVER = re.compile(r"^https://jobs\.(eu\.)?lever\.co/([\w.-]+)/([0-9a-f-]{36})")
_RE_ASHBY = re.compile(r"^https://jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})")
_RE_SMART = re.compile(r"^https://(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)/(\d+)")
_RE_INHIRE = re.compile(r"^https://([\w-]+)\.inhire\.app/vagas/([0-9a-f-]{36})")
_RE_HIMALAYAS = re.compile(r"^https://himalayas\.app/companies/([\w.-]+)/jobs/([\w.-]+)")
_RE_4DAYWEEK = re.compile(r"^https://4dayweek\.io/job/([\w-]+)")
_RE_TEAMTAILOR = re.compile(r"^https://([\w-]+)\.teamtailor\.com/(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?jobs/(\d+)")


_RE_GOOGLE = re.compile(r"^https://(?:careers\.google\.com|www\.google\.com/about/careers/applications)"
                        r"/jobs/results/(\d+)")
FEED_GOOGLE = CONECTORES["google"]["url"]
_LIMITES = {FEED_GOOGLE: 60_000_000}  # as outras respostas são pequenas


def abrir(url, cabecalhos=None, timeout=20):
    """GET simples. Devolve (status, texto); status None = falha de rede (texto = erro).
    Não lança exceção."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, **(cabecalhos or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(_LIMITES.get(url, 2_000_000)).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception as exc:  # noqa: BLE001 - rede, TLS, tempo esgotado
        return None, str(exc)


def identificar(link):
    """(plataforma, partes) para links de plataformas conhecidas; ("navegador", nome) para
    portais sem rota pública; ("pagina", None) para os demais."""
    link = (link or "").strip()
    for nome, regex in (("greenhouse", _RE_GREENHOUSE), ("smartrecruiters", _RE_SMART),
                        ("ashby", _RE_ASHBY), ("inhire", _RE_INHIRE), ("teamtailor", _RE_TEAMTAILOR),
                        ("himalayas", _RE_HIMALAYAS), ("4dayweek", _RE_4DAYWEEK),
                        ("google", _RE_GOOGLE), *ENDERECO_DA_VAGA.items()):
        m = regex.match(link)
        if m:
            return nome, m.groups()
    m = _RE_LEVER.match(link)
    if m:
        return "lever", (bool(m.group(1)), m.group(2), m.group(3))
    host = re.sub(r"^https?://", "", link).split("/", 1)[0].split(":")[0].lower()
    for dominio, empresa in _PORTAIS_NO_NAVEGADOR.items():
        if host == dominio or host.endswith("." + dominio):
            return "navegador", empresa
    return "pagina", None


def _json(texto):
    try:
        return json.loads(texto)
    except ValueError:
        return None


def _resultado(estado, motivo, cargo="", localidade="", descricao=""):
    return {"estado": estado, "motivo": motivo, "cargo": cargo, "localidade": localidade,
            "descricao": descricao}


def _por_status(status, texto, onde):
    if status in (404, 410):
        return _resultado(ENCERRADA, f"{onde} respondeu HTTP {status}")
    if status is None:
        return _resultado(FALHOU, f"falha de rede em {onde} ({texto[:80]})")
    return _resultado(FALHOU, f"{onde} respondeu HTTP {status}")


def _local_da_lista(plataforma, job):
    local = job.get("location") if isinstance(job.get("location"), str) else ""
    return localidade_inhire(local) if plataforma == "inhire" else local.strip()


def confirmar(link, abrir_url=abrir):
    """Confirma a vaga do link. Devolve {estado, motivo, cargo, localidade, descricao}."""
    plataforma, partes = identificar(link)
    if plataforma == "greenhouse":
        board, id_vaga = partes
        status, texto = abrir_url(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{id_vaga}")
        dados = _json(texto) if status == 200 else None
        if isinstance(dados, dict) and dados.get("title"):
            return _resultado(ABERTA, "Greenhouse (API pública do quadro)", dados["title"].strip(),
                              ((dados.get("location") or {}).get("name") or "").strip(),
                              html_para_texto(dados.get("content")))
        return _por_status(status, texto, "Greenhouse") if status != 200 else \
            _resultado(FALHOU, "Greenhouse: formato inesperado")
    if plataforma == "lever":
        eu, site, id_vaga = partes
        base = "https://api.eu.lever.co" if eu else "https://api.lever.co"
        status, texto = abrir_url(f"{base}/v0/postings/{site}/{id_vaga}")
        dados = _json(texto) if status == 200 else None
        if isinstance(dados, dict) and dados.get("text"):
            cat = dados.get("categories") if isinstance(dados.get("categories"), dict) else {}
            return _resultado(ABERTA, "Lever (API pública de vagas)", dados["text"].strip(),
                              (cat.get("location") or "").strip(), descricao_lever(dados))
        return _por_status(status, texto, "Lever") if status != 200 else \
            _resultado(FALHOU, "Lever: formato inesperado")
    if plataforma == "smartrecruiters":
        empresa, id_vaga = partes
        status, texto = abrir_url(f"https://api.smartrecruiters.com/v1/companies/{empresa}/postings/{id_vaga}")
        dados = _json(texto) if status == 200 else None
        if isinstance(dados, dict) and dados.get("name"):
            loc = dados.get("location") if isinstance(dados.get("location"), dict) else {}
            local = ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x)
            secs = ((dados.get("jobAd") or {}).get("sections") or {})
            desc = "\n".join(html_para_texto((secs.get(s) or {}).get("text"))
                             for s in ("jobDescription", "qualifications", "additionalInformation"))
            if dados.get("active") is False:
                return _resultado(ENCERRADA, "SmartRecruiters: vaga inativa")
            return _resultado(ABERTA, "SmartRecruiters (API pública de vagas)", dados["name"].strip(),
                              local, desc.strip())
        return _por_status(status, texto, "SmartRecruiters") if status != 200 else \
            _resultado(FALHOU, "SmartRecruiters: formato inesperado")
    if plataforma == "himalayas":
        # A documentação pede este endereço para saber se a vaga segue aberta (404 = saiu).
        status, texto = abrir_url("https://himalayas.app/jobs/api/companies/{}/jobs/{}".format(*partes))
        job = (_json(texto) or {}).get("job") if status == 200 else None
        if isinstance(job, dict) and job.get("title"):
            return _resultado(ABERTA, "Himalayas (API pública)", job["title"].strip(),
                              localidade_himalayas(job.get("locationRestrictions")),
                              html_para_texto(job.get("description")))
        return _por_status(status, texto, "Himalayas") if status != 200 else \
            _resultado(FALHOU, "Himalayas: formato inesperado")
    if plataforma == "4dayweek":
        status, texto = abrir_url(f"https://4dayweek.io/api/v2/jobs/{partes[0]}")
        job = _json(texto) if status == 200 else None
        if isinstance(job, dict) and isinstance(job.get("title"), str) and job["title"].strip():
            return _resultado(ABERTA, "4dayweek (API pública)", job["title"].strip(), local_4dayweek(job)[0],
                              markdown_para_texto(job.get("description")))
        if status in (404, 410):  # a documentação não diz que 404 é vaga encerrada na empresa
            return _resultado(NAO_LISTADA, "4dayweek: a vaga não está mais na lista deles")
        return _por_status(status, texto, "4dayweek") if status != 200 else \
            _resultado(FALHOU, "4dayweek: formato inesperado")
    if plataforma in ("ashby", "inhire"):
        if plataforma == "ashby":
            quadro, id_vaga = partes
            status, texto = abrir_url(f"https://api.ashbyhq.com/posting-api/job-board/{quadro}")
            lista = (_json(texto) or {}).get("jobs") if status == 200 else None
            campo_id, campo_titulo = "id", "title"
        else:
            tenant, id_vaga = partes
            status, texto = abrir_url("https://api.inhire.app/job-posts/public/pages",
                                      {"X-Tenant": tenant})
            lista = (_json(texto) or {}).get("jobsPage") if status == 200 else None
            campo_id, campo_titulo = "jobId", "displayName"
        nome = "Ashby" if plataforma == "ashby" else "InHire"
        if status != 200:
            return _por_status(status, texto, nome)
        if not isinstance(lista, list):
            return _resultado(FALHOU, f"{nome}: formato inesperado")
        job = next((j for j in lista if isinstance(j, dict) and str(j.get(campo_id)) == id_vaga), None)
        if job is None:
            return _resultado(NAO_LISTADA, f"{nome}: a vaga não está na lista pública do quadro")
        if plataforma == "inhire" and (job.get("status") or "published") != "published":
            return _resultado(NAO_LISTADA, "InHire: vaga não publicada")
        desc = (job.get("descriptionPlain") or html_para_texto(job.get("descriptionHtml"))) if plataforma == "ashby" else ""
        return _resultado(ABERTA, f"{nome} (lista pública do quadro)", (job.get(campo_titulo) or "").strip(),
                          _local_da_lista(plataforma, job), desc or "")
    if plataforma == "teamtailor":
        empresa, id_vaga = partes
        respostas = []

        def abrir_pagina(url):
            respostas.append(abrir_url(url))
            status, texto = respostas[-1]
            return texto if status == 200 else ""  # vazio: a leitura recusa e cai no except

        try:
            item = next((i for itens in paginas_teamtailor(empresa, abrir_pagina)
                         for i in itens if i["id"] == id_vaga), None)
        except ValueError:
            status, texto = respostas[-1]
            if status == 200:
                return _resultado(FALHOU, "Teamtailor: formato inesperado")
            if len(respostas) > 1:  # o quadro existe; só não deu para ler até o fim
                return _resultado(FALHOU, "Teamtailor: não foi possível ler todas as páginas do quadro")
            return _por_status(status, texto, "Teamtailor")
        if item is None:
            return _resultado(NAO_LISTADA, "Teamtailor: a vaga não está no feed público do quadro")
        return _resultado(ABERTA, "Teamtailor (feed RSS público)", item["titulo"], "; ".join(item["locais"]),
                          html_para_texto(item["descricao_html"]))
    if plataforma == "google":
        status, texto = abrir_url(FEED_GOOGLE)
        if status != 200:  # o feed fora do ar não diz nada sobre a vaga
            return _resultado(FALHOU, f"o feed do Google respondeu HTTP {status}")
        try:
            item = next((i for i in itens_google(texto) if i["id"] == partes[0]), None)
        except ValueError:
            return _resultado(FALHOU, "Google: formato inesperado")
        if item is None:
            return _resultado(NAO_LISTADA, "Google: a vaga não está entre as do Brasil no feed público")
        return _resultado(ABERTA, "Google (feed público de vagas)", item["titulo"], "; ".join(item["locais"]),
                          html_para_texto(item["descricao_html"]))
    if plataforma in ENDERECO_DA_VAGA:
        nome = {"uber": "Uber", "eightfold": "Eightfold", "workday": "Workday"}[plataforma]
        status, texto = abrir_url(link)
        if status != 200:
            return _por_status(status, texto, f"{nome}: a página oficial da vaga")
        posting = vaga_da_pagina(texto)
        if posting is None:  # vaga encerrada nesses portais abre uma página sem os dados
            return _resultado(NAO_LISTADA, f"{nome}: a página não traz mais os dados da vaga")
        return _resultado(ABERTA, f"{nome} (dados públicos da página da vaga)", posting["title"].strip(),
                          "; ".join(locais_da_vaga(posting)[0]), descricao_estruturada(posting.get("description")))
    if plataforma == "navegador":
        return _resultado(NAO_VERIFICAVEL, f"{partes}: o portal monta a vaga no navegador e não tem "
                                           "rota pública documentada; confirme abrindo o link")
    status, texto = abrir_url(link)
    if status is None:
        return _por_status(status, texto, "a página da vaga")
    if status in (404, 410):
        return _resultado(NAO_VERIFICAVEL, f"link quebrado: a página respondeu HTTP {status}; sem "
                                           "evidência do portal oficial, a vaga fica a confirmar")
    return _resultado(NAO_VERIFICAVEL, f"a página respondeu HTTP {status}, mas o site não tem rota "
                                       "pública para confirmar a vaga")
