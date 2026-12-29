"""Conectores: traduzem a resposta de cada portal para o formato de vaga do app.

Formato de vaga (o resto do app só conhece isto):
    {"empresa", "id", "cargo", "localidade", "link"}  + opcionais "modalidade", "descricao", "faixa"
    modalidade: "remoto" | "híbrido" | "presencial" | None (não declarada)
    descricao:  texto puro da descrição pública ("" se a fonte não mandou)
    faixa:      salário que a fonte informa em campo próprio: {"min", "max", "moeda", "periodo"} (ver salario.py)

Filtro, deduplicação, CSV e vagas novas não sabem se a vaga veio do Greenhouse ou
do Lever. Para uma plataforma nova, basta um conector (URL + função de leitura).

APIs oficiais, públicas e só de leitura (sem credenciais):
  Greenhouse: GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true
              https://docs.greenhouse.io/job-board
  Lever:      GET https://api.lever.co/v0/postings/{slug}?mode=json
              https://github.com/lever/postings-api#get-a-list-of-job-postings
  Ashby:      GET https://api.ashbyhq.com/posting-api/job-board/{slug}
              https://developers.ashbyhq.com/docs/public-job-posting-api
  SmartRecruiters: GET https://api.smartrecruiters.com/v1/companies/{id}/postings?country=br
              https://developers.smartrecruiters.com/docs/posting-api
              (só vagas publicadas e públicas; paginada; a lista não traz a descrição)
  InHire:     GET https://api.inhire.app/job-posts/public/pages  (cabeçalho X-Tenant: {tenant})
              https://docs.inhire.com.br/guides/guias/pagina-de-divulgacao/listar/
              (rota pública documentada, sem autenticação; a lista não traz a descrição)
  Teamtailor: GET https://{empresa}.teamtailor.com/jobs.rss  (feed RSS da página de vagas)
              https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide
              (feed público documentado, sem autenticação; traz descrição, local e modalidade.
              O padrão são 100 vagas: per_page e offset, da mesma página, trazem o resto)
  Himalayas:  GET https://himalayas.app/jobs/api/search?country=BR&q={cargo}  (agregador)
              https://himalayas.app/docs/remote-jobs-api
              (sem chave; uso pessoal permitido com crédito e com o link deles)
  4dayweek:   GET https://4dayweek.io/api/v2/jobs?country=Brazil&category=product  (agregador)
              https://4dayweek.io/developers
              (sem chave; até 60 consultas por minuto; pede crédito e link da vaga lá)

Empresa nova numa plataforma que já tem conector = só uma linha em agente_vagas.FONTES.
"""

import html
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote


@dataclass(frozen=True)
class Fonte:
    empresa: str     # nome exibido no CSV e no relatório
    plataforma: str  # "greenhouse", "lever", "ashby", "smartrecruiters", "inhire", "teamtailor",
                     # "google", "eightfold", "workday", "uber" (os três últimos: ver mapas.py),
                     # "himalayas" ou "4dayweek" (agregadores: cada vaga traz a própria empresa)
    slug: str        # identificador da empresa na plataforma
    chave: str       # chave da fonte na referência (estado_vagas.json) e no relatório
    filtro: str = "" # parâmetro extra documentado pela plataforma, ex.: "&location=Brazil" (Lever)

    @property
    def url(self):
        return CONECTORES[self.plataforma]["url"].format(slug=self.slug) + self.filtro


def ler(fonte, dados):
    """Converte a resposta bruta da fonte. Retorna (vagas, total_lido, incompletas).

    Lança ValueError se a resposta não tiver o formato esperado da plataforma.
    """
    return CONECTORES[fonte.plataforma]["ler"](dados, fonte.empresa)


def _texto(valor):
    return (valor or "").strip() if isinstance(valor, str) else ""


# --- HTML da descrição -> texto puro (só biblioteca padrão) -------------------
_BLOCOS = {"p", "br", "li", "ul", "ol", "div", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}


class _ExtratorTexto(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCOS:
            self.partes.append("\n")
        if tag == "li":
            self.partes.append("- ")

    def handle_endtag(self, tag):
        if tag in _BLOCOS:
            self.partes.append("\n")

    def handle_data(self, data):
        self.partes.append(data)


def html_para_texto(conteudo):
    """Converte o HTML de uma descrição em texto, uma linha por bloco.

    O Greenhouse manda o HTML "escapado" (&lt;p&gt;...), então desescapamos antes.
    """
    if not isinstance(conteudo, str) or not conteudo.strip():
        return ""
    extrator = _ExtratorTexto()
    extrator.feed(html.unescape(conteudo))
    extrator.close()
    linhas = (" ".join(l.split()) for l in "".join(extrator.partes).splitlines())
    return "\n".join(l for l in linhas if l)


# --- Greenhouse --------------------------------------------------------------
def ler_greenhouse(dados, empresa):
    jobs = dados.get("jobs") if isinstance(dados, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("resposta sem a lista 'jobs' (formato inesperado)")
    vagas, incompletas = [], 0
    for job in jobs:
        id_vaga = job.get("id")
        titulo = (job.get("title") or "").strip()
        link = job.get("absolute_url")
        if not id_vaga or not titulo or not link:
            incompletas += 1  # contado e reportado, não escondido
            continue
        localidade = ((job.get("location") or {}).get("name") or "").strip()
        vagas.append({"empresa": empresa, "id": id_vaga, "cargo": titulo,
                      "localidade": localidade, "link": link,
                      "descricao": html_para_texto(job.get("content"))})
        # Greenhouse não declara modalidade: o app usa a regra do texto da localidade.
    return vagas, len(jobs), incompletas


# --- Lever -------------------------------------------------------------------
# workplaceType do Lever -> nossa modalidade. A doc cita "on-site"; a API da CI&T
# devolveu "onsite" em 2026-12-04, então aceitamos as duas grafias.
MODALIDADE_LEVER = {
    "remote": "remoto",
    "hybrid": "híbrido",
    "onsite": "presencial",
    "on-site": "presencial",
}  # "unspecified", ausente ou valor desconhecido -> None (não declarada)


def ler_lever(dados, empresa):
    if not isinstance(dados, list):
        raise ValueError("resposta não é uma lista de vagas do Lever (formato inesperado)")
    vagas, incompletas = [], 0
    for p in dados:
        if not isinstance(p, dict):
            incompletas += 1
            continue
        id_vaga = _texto(p.get("id"))
        titulo = _texto(p.get("text"))
        link = _texto(p.get("hostedUrl"))  # página oficial da vaga (não o /apply)
        if not id_vaga or not titulo or not link:
            incompletas += 1
            continue
        cat = p.get("categories") if isinstance(p.get("categories"), dict) else {}
        todas = [_texto(x) for x in (cat.get("allLocations") or []) if _texto(x)]
        localidade = "; ".join(todas) if todas else _texto(cat.get("location"))
        tipo = _texto(p.get("workplaceType")).lower()
        vagas.append({"empresa": empresa, "id": id_vaga, "cargo": titulo,
                      "localidade": localidade, "link": link,
                      "modalidade": MODALIDADE_LEVER.get(tipo),
                      "descricao": descricao_lever(p)})
    return vagas, len(dados), incompletas


def descricao_lever(p):
    """Junta descrição, listas (requisitos, responsabilidades) e texto adicional."""
    partes = [_texto(p.get("descriptionPlain"))]
    for lista in p.get("lists") or []:
        if isinstance(lista, dict):
            partes.append(_texto(lista.get("text")))
            partes.append(html_para_texto(lista.get("content")))
    partes.append(_texto(p.get("additionalPlain")))
    return "\n".join(x for x in partes if x)


# --- Ashby -------------------------------------------------------------------
# workplaceType do Ashby -> nossa modalidade. O campo isRemote NÃO é usado: na API do
# Nubank (2026-12-04) ele vinha true até em vagas híbridas.
MODALIDADE_ASHBY = {
    "remote": "remoto",
    "hybrid": "híbrido",
    "onsite": "presencial",
}  # ausente, null ou valor desconhecido -> None (não declarada)


def ler_ashby(dados, empresa):
    jobs = dados.get("jobs") if isinstance(dados, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("resposta sem a lista 'jobs' do Ashby (formato inesperado)")
    vagas, incompletas = [], 0
    for job in jobs:
        if not isinstance(job, dict):
            incompletas += 1
            continue
        id_vaga = _texto(job.get("id"))
        titulo = _texto(job.get("title"))
        link = _texto(job.get("jobUrl"))  # página oficial da vaga (não o applyUrl)
        if not id_vaga or not titulo or not link:
            incompletas += 1
            continue
        # Local principal + secundários (ex.: vaga com sede no México e São Paulo como opção).
        locais = [_texto(job.get("location"))]
        for sec in job.get("secondaryLocations") or []:
            if isinstance(sec, dict):
                locais.append(_texto(sec.get("location")))
        localidade = "; ".join(dict.fromkeys(l for l in locais if l))  # sem repetir, na ordem
        tipo = _texto(job.get("workplaceType")).lower().replace("-", "")
        descricao = _texto(job.get("descriptionPlain")) or html_para_texto(job.get("descriptionHtml"))
        vagas.append({"empresa": empresa, "id": id_vaga, "cargo": titulo,
                      "localidade": localidade, "link": link,
                      "modalidade": MODALIDADE_ASHBY.get(tipo),
                      "descricao": descricao})
    return vagas, len(jobs), incompletas


# SmartRecruiters: a lista vem em páginas de até 100. Só as vagas com país Brasil
# (country=br): a consulta da fonte é restrita ao Brasil, nada é escondido depois.
# Sem chamada por vaga: a lista não traz a descrição, então a força fica "a confirmar".
SR_POR_PAGINA = 100
SR_MAX_PAGINAS = 20  # 2.000 vagas no Brasil por empresa; acima disso a fonte falha (avisada)


def buscar_smartrecruiters(fonte, buscar_json):
    """Junta todas as páginas numa resposta só. Uma página que falha derruba a fonte inteira
    (como as outras: a fonte fica "falhou" e nada é dado como fechado)."""
    vagas, offset = [], 0
    for _ in range(SR_MAX_PAGINAS):
        pagina = buscar_json(f"{fonte.url}&limit={SR_POR_PAGINA}&offset={offset}")
        if not isinstance(pagina, dict) or not isinstance(pagina.get("content"), list):
            raise ValueError("resposta sem a lista 'content' do SmartRecruiters (formato inesperado)")
        vagas += pagina["content"]
        offset += SR_POR_PAGINA
        total = pagina.get("totalFound")
        if not pagina["content"] or not isinstance(total, int) or offset >= total:
            return {"content": vagas, "totalFound": total}
    raise ValueError(f"mais de {SR_MAX_PAGINAS * SR_POR_PAGINA} vagas no Brasil: consulta interrompida")


MODALIDADE_SR = {"remote": "remoto", "hybrid": "híbrido"}  # só o que a fonte declara


def ler_smartrecruiters(dados, empresa):
    postings = dados.get("content") if isinstance(dados, dict) else None
    if not isinstance(postings, list):
        raise ValueError("resposta sem a lista 'content' do SmartRecruiters (formato inesperado)")
    vagas, incompletas = [], 0
    for p in postings:
        if not isinstance(p, dict):
            incompletas += 1
            continue
        id_vaga = _texto(p.get("id"))
        titulo = _texto(p.get("name"))
        empresa_sr = p.get("company") if isinstance(p.get("company"), dict) else {}
        ident = _texto(empresa_sr.get("identifier"))
        if not id_vaga or not titulo or not ident:
            incompletas += 1
            continue
        loc = p.get("location") if isinstance(p.get("location"), dict) else {}
        partes = [_texto(loc.get(k)) for k in ("city", "region")] + [_texto(loc.get("country")).upper()]
        localidade = ", ".join(x for x in partes if x).replace(", BR", ", Brasil")
        if localidade == "BR":
            localidade = "Brasil"
        # remote/hybrid falsos não provam presencial: modalidade fica não declarada.
        modalidade = next((m for k, m in MODALIDADE_SR.items() if loc.get(k) is True), None)
        vagas.append({"empresa": empresa, "id": id_vaga, "cargo": titulo,
                      "localidade": localidade,
                      "link": f"https://jobs.smartrecruiters.com/{ident}/{id_vaga}",
                      "modalidade": modalidade, "descricao": ""})
    return vagas, len(postings), incompletas


# InHire: a rota pública documentada devolve a página de carreira padrão da empresa com
# todas as vagas publicadas, numa consulta só. O tenant vai no cabeçalho X-Tenant.
# Sem descrição na lista: a força fica "a confirmar", como no SmartRecruiters.
MODALIDADE_INHIRE = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial"}


def buscar_inhire(fonte, buscar_json):
    dados = buscar_json(fonte.url, cabecalhos={"X-Tenant": fonte.slug})
    if not isinstance(dados, dict):
        raise ValueError("resposta da InHire não é um objeto (formato inesperado)")
    return {**dados, "_tenant": fonte.slug}  # o link oficial da vaga usa o tenant


def localidade_inhire(local):
    """"Barueri, SP, BR" -> "Barueri, SP, Brasil"; "BR" -> "Brasil". Só o código de país
    no fim do campo de local vira Brasil; nada sobre remoto é inferido daqui."""
    partes = [p.strip() for p in _texto(local).split(",") if p.strip()]
    if partes and partes[-1] == "BR":
        partes[-1] = "Brasil"
    return ", ".join(partes)


def slug_inhire(titulo):
    """Trecho final do link, como o quadro público monta: sem acentos, minúsculo, só letras,
    números e hífens. Ex.: "Consultor(a) Comercial III" -> "consultora-comercial-iii".
    O link sem esse trecho abre "link não é válido"; a vaga é identificada pelo jobId."""
    t = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9\s-]", "", t)
    return re.sub(r"[\s-]+", "-", t).strip("-") or "vaga"


def ler_inhire(dados, empresa):
    jobs = dados.get("jobsPage") if isinstance(dados, dict) else None
    tenant = _texto(dados.get("_tenant")) if isinstance(dados, dict) else ""
    if not isinstance(jobs, list) or not tenant:
        raise ValueError("resposta sem a lista 'jobsPage' da InHire (formato inesperado)")
    vagas, incompletas = [], 0
    for job in jobs:
        if not isinstance(job, dict):
            incompletas += 1
            continue
        if _texto(job.get("status")) not in ("", "published"):
            continue  # a rota lista as publicadas; qualquer outro status fica de fora
        id_vaga = _texto(job.get("jobId"))
        titulo = _texto(job.get("displayName"))
        if not id_vaga or not titulo:
            incompletas += 1
            continue
        tipo = _texto(job.get("workplaceType")).lower().replace("-", "")
        vagas.append({"empresa": empresa, "id": id_vaga, "cargo": titulo,
                      "localidade": localidade_inhire(job.get("location")),
                      "link": f"https://{tenant}.inhire.app/vagas/{id_vaga}/{slug_inhire(titulo)}",
                      "modalidade": MODALIDADE_INHIRE.get(tipo), "descricao": ""})
    return vagas, len(jobs), incompletas


# --- Teamtailor ----------------------------------------------------------------
# Feed RSS público da página de vagas (documentado pelo Teamtailor), com a descrição de cada
# vaga. Sem per_page ele traz só as 100 primeiras; quadro com mais de 200 é lido em páginas. Os locais vêm em tt:location; a modalidade em remoteStatus.
TEAMTAILOR_POR_PAGINA = 200
TEAMTAILOR_MAX_PAGINAS = 10
MODALIDADE_TEAMTAILOR = {"fully": "remoto", "hybrid": "híbrido", "onsite": "presencial"}
# "none", "temporary", ausente ou valor desconhecido -> None (não declarada)
_RE_ID_TEAMTAILOR = re.compile(r"/jobs/(\d+)")


def _tag(elemento):
    return elemento.tag.rsplit("}", 1)[-1]  # sem o namespace (tt:location -> location)


def itens_teamtailor(texto):
    """Lê o feed RSS e devolve os itens como dicionários simples. Lança ValueError se não
    for um RSS do Teamtailor. Documento com DOCTYPE/ENTITY é recusado (o feed não usa)."""
    if isinstance(texto, bytes):
        texto = texto.decode("utf-8", "replace")
    if not isinstance(texto, str) or "<!DOCTYPE" in texto.upper() or "<!ENTITY" in texto.upper():
        raise ValueError("resposta do Teamtailor não é um feed RSS (formato inesperado)")
    try:
        raiz = ET.fromstring(texto.strip())
    except ET.ParseError as exc:
        raise ValueError(f"feed RSS do Teamtailor ilegível ({exc})") from None
    canal = raiz.find("channel") if raiz.tag == "rss" else None
    if canal is None:
        raise ValueError("resposta sem o canal RSS do Teamtailor (formato inesperado)")
    itens = []
    for item in canal.findall("item"):
        campos = {_tag(e): _texto(e.text) for e in item}
        locais = []
        for loc in item.iter():
            if _tag(loc) == "location" and len(loc):
                partes = {_tag(e): _texto(e.text) for e in loc}
                locais.append(", ".join(x for x in (partes.get("city"), partes.get("country")) if x)
                              or partes.get("name", ""))
        m = _RE_ID_TEAMTAILOR.search(campos.get("link", ""))
        itens.append({"id": m.group(1) if m else campos.get("guid", ""), "titulo": campos.get("title", ""),
                      "link": campos.get("link", ""), "locais": [l for l in dict.fromkeys(locais) if l],
                      "remoto": campos.get("remoteStatus", "").lower(),
                      "descricao_html": item.findtext("description") or ""})
    return itens


def paginas_teamtailor(slug, abrir):
    """Itens do feed, página a página, até a que vier incompleta. `abrir(url)` devolve o texto."""
    for pagina in range(TEAMTAILOR_MAX_PAGINAS):
        inicio = f"&offset={pagina * TEAMTAILOR_POR_PAGINA}" if pagina else ""
        itens = itens_teamtailor(abrir(
            f"https://{slug}.teamtailor.com/jobs.rss?per_page={TEAMTAILOR_POR_PAGINA}{inicio}"))
        yield itens
        if len(itens) < TEAMTAILOR_POR_PAGINA:
            return


def buscar_teamtailor(fonte, buscar_texto):
    """Junta as páginas do feed. Uma página que falha derruba a fonte."""
    por_id = {}  # vaga publicada no meio da leitura empurra as outras: a repetida entra uma vez
    for itens in paginas_teamtailor(fonte.slug, buscar_texto):
        for n, item in enumerate(itens):
            por_id.setdefault(item["id"] or f"sem-id-{len(por_id)}-{n}", item)
    return list(por_id.values())


def ler_teamtailor(dados, empresa):
    itens = dados if isinstance(dados, list) else itens_teamtailor(dados)
    vagas, incompletas = [], 0
    for it in itens:
        if not it["id"] or not it["titulo"] or not it["link"].startswith("https://"):
            incompletas += 1
            continue
        vagas.append({"empresa": empresa, "id": it["id"], "cargo": it["titulo"],
                      "localidade": "; ".join(it["locais"]), "link": it["link"],
                      "modalidade": MODALIDADE_TEAMTAILOR.get(it["remoto"]),
                      "descricao": html_para_texto(it["descricao_html"])})
    return vagas, len(itens), incompletas


# --- Himalayas (agregador de vagas remotas) -----------------------------------
# API pública documentada (https://himalayas.app/docs/remote-jobs-api), sem chave. Condições
# de uso (https://himalayas.app/terms#api): o link de candidatura é sempre o applicationLink
# deles, a tela dá crédito visível, as vagas não são repassadas e as expiradas saem.
# country=BR: só vagas remotas abertas a quem mora no Brasil (inclui as do mundo todo).
HIMALAYAS_BUSCAS = ("product manager", "product owner", "head of product", "gerente de produto",
                    "head de produto")
HIMALAYAS_MAX_PAGINAS = 15  # 20 vagas por página, das mais recentes para as mais antigas


def buscar_himalayas(fonte, buscar_json):
    """Junta as buscas por cargo, sem repetir vaga. Uma página que falha derruba a fonte."""
    vagas = {}
    for termo in HIMALAYAS_BUSCAS:
        for pagina in range(1, HIMALAYAS_MAX_PAGINAS + 1):
            dados = buscar_json(f"{fonte.url}&q={quote(termo)}&sort=recent&page={pagina}")
            jobs = dados.get("jobs") if isinstance(dados, dict) else None
            if not isinstance(jobs, list):
                raise ValueError("resposta sem a lista 'jobs' da Himalayas (formato inesperado)")
            for j in jobs:
                if isinstance(j, dict):
                    vagas.setdefault(j.get("guid"), j)
            if not jobs:  # a documentação pede parar só na página vazia
                break
    return {"jobs": list(vagas.values())}


def localidade_himalayas(paises):
    """Países aceitos -> texto curto. Lista vazia = qualquer país."""
    paises = [p for p in (paises or []) if isinstance(p, str)]
    if not paises:
        return "Remoto, global"
    if "Brazil" in paises:
        outros = len(paises) - 1
        return "Brasil" + (f" e mais {outros} {'país' if outros == 1 else 'países'}" if outros else "")
    return "; ".join(paises[:6])


def faixa_himalayas(j):
    """A faixa dos campos de salário da vaga, ou None se faltar algum ou vier fora do esperado."""
    minimo, maximo = j.get("minSalary"), j.get("maxSalary")
    periodo = {"annual": "ano", "monthly": "mês", "hourly": "hora"}.get(_texto(j.get("salaryPeriod")))
    moeda = _texto(j.get("currency"))
    if (not all(type(x) in (int, float) for x in (minimo, maximo)) or not 0 < minimo <= maximo
            or not periodo or moeda not in ("BRL", "USD", "EUR")):
        return None
    return {"min": minimo, "max": maximo, "moeda": moeda, "periodo": periodo}


def ler_himalayas(dados, empresa, agora=None):
    jobs = dados.get("jobs") if isinstance(dados, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("resposta sem a lista 'jobs' da Himalayas (formato inesperado)")
    agora = time.time() if agora is None else agora
    vagas, incompletas = [], 0
    for j in jobs:
        m = re.match(r"^https://himalayas\.app/companies/([\w.-]+)/jobs/([\w.-]+)", _texto(j.get("guid")))
        titulo, contratante = _texto(j.get("title")), _texto(j.get("companyName"))
        link = _texto(j.get("applicationLink"))
        if not m or not titulo or not contratante or not link.startswith("https://himalayas.app/"):
            incompletas += 1
            continue
        expira = j.get("expiryDate")
        if isinstance(expira, (int, float)) and expira < agora:
            continue
        if j.get("seniority") == ["Entry-level"]:  # estágio e júnior
            continue
        vagas.append({"empresa": contratante, "id": f"{m.group(1)}/{m.group(2)}", "cargo": titulo,
                      "localidade": localidade_himalayas(j.get("locationRestrictions")), "link": link,
                      "modalidade": "remoto", "descricao": html_para_texto(j.get("description")),
                      "faixa": faixa_himalayas(j)})
    return vagas, len(jobs), incompletas


# --- 4dayweek (agregador de vagas com jornada flexível ou remota) ---------------
# API pública documentada (https://4dayweek.io/developers), sem chave. Condições de uso
# (https://4dayweek.io/terms, seção 10): crédito e link para a vaga no site deles, respeitar o
# limite de consultas e não montar outro site de vagas com os dados. As páginas do site não
# são abertas pelo app: só a API. Vaga nova pode levar até 48 h para aparecer.
# country=Brazil: escritório no Brasil ou remota que aceita o Brasil.
QUATRO_DIAS_MAX_PAGINAS = 10  # 100 vagas por página; hoje cabe numa só
_MODALIDADE_4DAYWEEK = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial"}


def buscar_4dayweek(fonte, buscar_json):
    """Junta as páginas. Uma página que falha derruba a fonte."""
    vagas = []
    for pagina in range(1, QUATRO_DIAS_MAX_PAGINAS + 1):
        dados = buscar_json(f"{fonte.url}&page={pagina}")
        jobs = dados.get("data") if isinstance(dados, dict) else None
        if not isinstance(jobs, list):
            raise ValueError("resposta sem a lista 'data' do 4dayweek (formato inesperado)")
        vagas.extend(jobs)
        if not dados.get("has_more"):
            break
    return {"data": vagas}


def local_4dayweek(job):
    """(localidade, modalidade) de uma vaga. A modalidade é a do local no Brasil, quando a
    vaga tem um; sem nenhum local, só é "global" se a empresa declara contratar no mundo todo."""
    locais = [l for l in (job.get("locations") or []) if isinstance(l, dict) and _texto(l.get("country"))]
    geral = _MODALIDADE_4DAYWEEK.get(job.get("work_arrangement"))
    if not locais:
        empresa = job.get("company") if isinstance(job.get("company"), dict) else {}
        return ("Remoto, global" if geral == "remoto" and empresa.get("hires_worldwide") is True else ""), geral
    locais.sort(key=lambda l: _texto(l.get("country")) != "Brazil")  # os do Brasil primeiro
    textos = []
    for l in locais:
        texto = ", ".join(x for x in (_texto(l.get("city")), _texto(l.get("country"))) if x)
        if texto not in textos:
            textos.append(texto)
    do_brasil = [l for l in locais if _texto(l.get("country")) == "Brazil"]
    modalidades = {_MODALIDADE_4DAYWEEK.get(l.get("work_arrangement")) for l in do_brasil} - {None}
    return "; ".join(textos[:6]), "remoto" if "remoto" in modalidades else next(iter(sorted(modalidades)), geral)


def ler_4dayweek(dados, empresa):
    jobs = dados.get("data") if isinstance(dados, dict) else None
    if not isinstance(jobs, list):
        raise ValueError("resposta sem a lista 'data' do 4dayweek (formato inesperado)")
    vagas, incompletas = [], 0
    for j in jobs:
        contratante = j.get("company") if isinstance(j.get("company"), dict) else {}
        slug, titulo, nome = _texto(j.get("slug")), _texto(j.get("title")), _texto(contratante.get("name"))
        link = _texto(j.get("url"))
        if not slug or not titulo or not nome or not link.startswith("https://4dayweek.io/job/"):
            incompletas += 1
            continue
        localidade, modalidade = local_4dayweek(j)
        vagas.append({"empresa": nome, "id": slug, "cargo": titulo, "localidade": localidade, "link": link,
                      "modalidade": modalidade, "descricao": markdown_para_texto(j.get("description"))})
    return vagas, len(jobs), incompletas


def markdown_para_texto(conteudo):
    """Tira as marcas de título, negrito e link do markdown, uma linha por bloco."""
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", _texto(conteudo))
    linhas = (re.sub(r"\*\*|__|`", "", re.sub(r"^\s*(?:#+\s+|[*•]\s+)", lambda m: "" if "#" in m.group() else "- ", l))
              for l in texto.splitlines())
    return "\n".join(" ".join(l.split()) for l in linhas if l.strip())


# --- Google (feed XML do portal de vagas) ------------------------------------
# Arquivo público com todas as vagas abertas, em inglês, com descrição e locais. Só entram as
# que têm um local no Brasil. "onsite" vem em quase todas, até nas de regime híbrido: parece o
# valor padrão do feed, então não é lido como "presencial".
def itens_google(texto):
    """[{"id", "titulo", "link", "locais" (só no Brasil), "modalidade", "descricao_html"}]"""
    try:
        raiz = ET.fromstring(texto)
    except (ET.ParseError, TypeError) as exc:
        raise ValueError(f"feed do Google ilegível (formato inesperado): {exc}") from exc
    if raiz.tag != "jobs":
        raise ValueError("resposta sem a lista 'jobs' do Google (formato inesperado)")
    itens = []
    for job in raiz.iter("job"):
        locais = []
        for local in job.iter("location"):
            if _texto(local.findtext("country")) in ("Brazil", "Brasil"):
                estado = re.sub(r"^State of ", "", _texto(local.findtext("state")))
                partes = [p for p in (_texto(local.findtext("city")), estado, "Brasil") if p]
                locais.append(", ".join(dict.fromkeys(partes)))
        if not locais:
            continue
        hibrida, remota = (_texto(job.findtext(k)) == "Yes" for k in ("isHybrid", "isRemote"))
        itens.append({"id": _texto(job.findtext("jobid")), "titulo": _texto(job.findtext("title")),
                      "link": _texto(job.findtext("url")), "locais": list(dict.fromkeys(locais)),
                      "modalidade": "híbrido" if hibrida else "remoto" if remota else None,
                      "descricao_html": job.findtext("description") or ""})
    return itens


def ler_google(texto, empresa):
    itens = itens_google(texto)
    vagas, incompletas = [], 0
    for it in itens:
        if not it["id"] or not it["titulo"] or not it["link"].startswith("https://"):
            incompletas += 1
            continue
        vagas.append({"empresa": empresa, "id": it["id"], "cargo": it["titulo"],
                      "localidade": "; ".join(it["locais"]), "link": it["link"],
                      "modalidade": it["modalidade"], "descricao": html_para_texto(it["descricao_html"])})
    return vagas, len(itens), incompletas


# --- Portais lidos pelo mapa do site (Eightfold, Workday, Uber) ---------------
def descricao_estruturada(texto):
    """A descrição do JobPosting vem em HTML ou em texto com quebras de linha."""
    return html_para_texto(texto) if re.search(r"<[a-zA-Z/][^>]*>", texto or "") else \
        "\n".join(l for l in (" ".join(l.split()) for l in html.unescape(texto or "").splitlines()) if l)


def ler_mapa(dados, empresa):
    """dados: ver mapas.buscar. Página que ficou para a próxima busca conta como incompleta."""
    if not isinstance(dados, dict) or not isinstance(dados.get("vagas"), list):
        raise ValueError("resposta sem as vagas do mapa do site (formato inesperado)")
    vagas = [{"empresa": empresa, "id": v["id"], "cargo": v["cargo"], "localidade": "; ".join(v["locais"]),
              "link": v["link"], "modalidade": "remoto" if v["remoto"] else None,
              "descricao": descricao_estruturada(v["descricao"])} for v in dados["vagas"]]
    return vagas, dados["total"], dados["pendentes"]


CONECTORES = {
    # content=true: a mesma consulta já traz a descrição de cada vaga (sem chamadas extras).
    "greenhouse": {"url": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
                   "ler": ler_greenhouse},
    "lever": {"url": "https://api.lever.co/v0/postings/{slug}?mode=json",
              "ler": ler_lever},
    # Sem includeCompensation: salário não é usado pelo app.
    "ashby": {"url": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
              "ler": ler_ashby},
    # Etapa 8: "buscar" junta as páginas; as outras plataformas respondem numa consulta só.
    "smartrecruiters": {"url": "https://api.smartrecruiters.com/v1/companies/{slug}/postings?country=br",
                        "ler": ler_smartrecruiters, "buscar": buscar_smartrecruiters},
    "inhire": {"url": "https://api.inhire.app/job-posts/public/pages",
               "ler": ler_inhire, "buscar": buscar_inhire},
    # Feed RSS (XML, não JSON): "texto" faz a busca devolver o texto da resposta.
    "teamtailor": {"url": f"https://{{slug}}.teamtailor.com/jobs.rss?per_page={TEAMTAILOR_POR_PAGINA}",
                   "ler": ler_teamtailor, "buscar": buscar_teamtailor, "texto": True},
    # "agregador": as vagas são de várias empresas; ver agente_vagas.coletar.
    "himalayas": {"url": "https://himalayas.app/jobs/api/search?country={slug}",
                  "ler": ler_himalayas, "buscar": buscar_himalayas, "agregador": True},
    "4dayweek": {"url": "https://4dayweek.io/api/v2/jobs?country={slug}&category=product&limit=100",
                 "ler": ler_4dayweek, "buscar": buscar_4dayweek, "agregador": True},
    # Feed XML com as vagas do mundo todo (~15 MB): "grande" usa o limite maior de leitura.
    "google": {"url": "https://www.google.com/about/careers/applications/jobs/feed.xml",
               "ler": ler_google, "grande": True},
    # "mapa": lista de páginas publicada pelo portal; ver mapas.py.
    "eightfold": {"url": "https://{slug}.eightfold.ai/careers/sitemap.xml", "ler": ler_mapa, "mapa": True},
    "workday": {"url": "https://{slug}/siteMap.xml", "ler": ler_mapa, "mapa": True},
    "uber": {"url": "https://jobs.uber.com/en/jobs/sitemap.xml", "ler": ler_mapa, "mapa": True},
}
