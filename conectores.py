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

Empresa nova numa plataforma que já tem conector = só uma linha em agente_vagas.FONTES.
"""

import html
from dataclasses import dataclass
from html.parser import HTMLParser


@dataclass(frozen=True)
class Fonte:
    empresa: str     # nome exibido no CSV e no relatório
    plataforma: str  # "greenhouse", "lever", "ashby" ou "smartrecruiters"
    slug: str        # identificador da empresa na plataforma
    chave: str       # chave da fonte na referência (estado_vagas.json) e no relatório

    @property
    def url(self):
        return CONECTORES[self.plataforma]["url"].format(slug=self.slug)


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
}
