"""Conectores: traduzem a resposta de cada portal para o formato de vaga do app.

Formato de vaga (o resto do app só conhece isto):
    {"empresa", "id", "cargo", "localidade", "link"}  + opcional "modalidade"
    modalidade: "remoto" | "híbrido" | "presencial" | None (não declarada)

Filtro, deduplicação, CSV e vagas novas não sabem se a vaga veio do Greenhouse ou
do Lever. Para uma plataforma nova, basta um conector (URL + função de leitura).

APIs oficiais, públicas e só de leitura (sem credenciais):
  Greenhouse: GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs
              https://docs.greenhouse.io/job-board
  Lever:      GET https://api.lever.co/v0/postings/{slug}?mode=json
              https://github.com/lever/postings-api#get-a-list-of-job-postings
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Fonte:
    empresa: str     # nome exibido no CSV e no relatório
    plataforma: str  # "greenhouse" ou "lever"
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
                      "localidade": localidade, "link": link})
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
                      "modalidade": MODALIDADE_LEVER.get(tipo)})
    return vagas, len(dados), incompletas


CONECTORES = {
    "greenhouse": {"url": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
                   "ler": ler_greenhouse},
    "lever": {"url": "https://api.lever.co/v0/postings/{slug}?mode=json",
              "ler": ler_lever},
}
