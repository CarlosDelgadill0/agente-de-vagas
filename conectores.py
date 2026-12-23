"""Conectores: traduzem a resposta de cada portal para o formato de vaga do app.

Formato de vaga (o resto do app só conhece isto):
    {"empresa", "id", "cargo", "localidade", "link"}  + opcionais "modalidade", "descricao"
    modalidade: "remoto" | "híbrido" | "presencial" | None (não declarada)
    descricao:  texto puro da descrição pública ("" se a fonte não mandou)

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
              (feed público documentado, sem autenticação; traz descrição, local e modalidade)
  Himalayas:  GET https://himalayas.app/jobs/api/search?country=BR&q={cargo}  (agregador)
              https://himalayas.app/docs/remote-jobs-api
              (sem chave; uso pessoal permitido com crédito e com o link deles)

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
    plataforma: str  # "greenhouse", "lever", "ashby", "smartrecruiters", "inhire", "teamtailor"
                     # ou "himalayas" (agregador: cada vaga traz a própria empresa)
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
# Feed RSS público da página de vagas (documentado pelo Teamtailor): uma consulta só, com a
# descrição de cada vaga. Os locais vêm em tt:location; a modalidade em remoteStatus.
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


def ler_teamtailor(dados, empresa):
    itens = itens_teamtailor(dados)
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
                      "modalidade": "remoto", "descricao": html_para_texto(j.get("description"))})
    return vagas, len(jobs), incompletas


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
    "teamtailor": {"url": "https://{slug}.teamtailor.com/jobs.rss",
                   "ler": ler_teamtailor, "texto": True},
    # "agregador": as vagas são de várias empresas; ver agente_vagas.coletar.
    "himalayas": {"url": "https://himalayas.app/jobs/api/search?country={slug}",
                  "ler": ler_himalayas, "buscar": buscar_himalayas, "agregador": True},
}
