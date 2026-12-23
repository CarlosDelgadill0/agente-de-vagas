"""Requisitos explícitos do anúncio, mostrados antes de abrir a vaga.

Regras locais sobre o título e a descrição pública que a fonte mandou. Nada aqui acessa a
rede, descarta ou rebaixa a vaga: cada item é um aviso com o trecho do anúncio, para a
pessoa conferir. Sem descrição, só o título é lido.

Cada item tem um nível:
- "obrigatorio": na seção de requisitos (ou fora de seção), sem palavra de preferência;
- "desejavel": na seção de diferenciais, ou com "preferred", "nice to have", "ideally",
  "diferencial", "desejável", "is a plus"... na própria frase.

Categorias:
- vaga afirmativa ou exclusiva (ex.: só para PcD), sempre obrigatória;
- experiência num domínio específico (ex.: "2+ anos em trust & safety"); anos de
  "gestão de produto" em geral não entram, porque valem para qualquer vaga de PM;
- idioma (fluente, avançado, nativo); português sozinho não conta;
- viagens;
- formação (graduação, mestrado, MBA).
"""

import re

from aderencia import DIFERENCIAL, IGNORADA, _trecho, secoes
from regras import normalizar

AFIRMATIVA, EXPERIENCIA, IDIOMA, VIAGEM, FORMACAO = (
    "afirmativa", "experiencia", "idioma", "viagem", "formacao")
ROTULOS = {AFIRMATIVA: "Vaga afirmativa/exclusiva", EXPERIENCIA: "Experiência",
           IDIOMA: "Idioma", VIAGEM: "Viagens", FORMACAO: "Formação"}
OBRIGATORIO, DESEJAVEL = "obrigatorio", "desejavel"
_RE_DESEJAVEL = re.compile(r"\b(preferred|preferably|preferable|nice to have|ideally|is a plus|"
                           r"an? (?:(?:strong|big|huge|great|major|definite|added) )?plus|bonus|desirable|diferencial|diferenciais|desejave\w*|desejad\w*|"
                           r"preferencia\w*|seria otimo|sera um plus|deseable|valoraremos|"
                           r"se valorara)\b")

_GRUPO = (r"(pcd|pessoas? com deficiencia|pessoas com deficiencias|people with disabilit\w*|"
          r"persons? with disabilit\w*|personas con discapacidad|pessoas? negras?|pessoas? pretas?|"
          r"mulheres|women|pessoas? trans\w*|lgbt\w*|indigenas?|50\s*\+)")
_RE_AFIRMATIVA_FRASE = re.compile(
    r"\b(exclusiv\w*|afirmativ\w*|somente|apenas|exclusively|only|reservad\w*)\b.{0,60}?\b" + _GRUPO
    + r"|\b" + _GRUPO + r"\b.{0,30}?\b(exclusiv\w*|afirmativ\w*|only)\b")
_RE_AFIRMATIVA_TITULO = re.compile(
    r"\b(pcd|vaga afirmativa|afirmativa|exclusiva|pessoas com deficiencia|people with disabilit\w*)\b")

_RE_ANOS = re.compile(
    r"\b(\d{1,2})\s*(?:\+|ou mais|or more)?\s*(?:anos|years?|yrs)\b(?P<meio>.{0,50}?)"
    r"\b(?P<prep>em|com|na|no|in|with|within|de)\s+(?P<dominio>[a-z0-9 ]{3,60})")
_GENERICOS = {
    "product", "products", "produto", "produtos", "management", "manager", "managers", "gestao",
    "gerenciamento", "pm", "pms", "experience", "experiencia", "professional", "profissional",
    "relevant", "relevante", "a", "an", "the", "de", "of", "e", "and", "or", "ou", "role", "roles",
    "similar", "related", "tech", "technology", "tecnologia", "software", "digital", "industry",
    "companies", "company", "empresas", "team", "teams", "times", "leadership", "lideranca",
    "lead", "leading", "owner", "ownership", "full", "time", "work", "working", "area", "areas",
    "cargos", "funcoes", "posicoes", "positions", "position", "people", "pessoas", "manage",
    "building", "build", "development", "desenvolvimento", "strategy", "estrategia", "em", "in",
    "com", "with", "na", "no", "nos", "nas", "digitais", "digital", "digitales", "b2b", "b2c",
    "saas", "startups", "startup", "hands", "on", "senior", "years", "environment",
    "environments", "ambiente", "ambientes", "ideally", "preferably", "preferencialmente",
    "including", "incluindo", "at", "least", "pelo", "menos", "dinamico", "engineering",
    "engenharia", "technical", "tecnico", "tecnica", "field", "fields", "campo", "related",
    "relacionada", "relacionado", "relacionadas", "similares", "equivalent", "equivalente"}

_IDIOMAS = {"ingles": "inglês", "english": "inglês", "espanhol": "espanhol", "spanish": "espanhol",
            "espanol": "espanhol", "frances": "francês", "french": "francês", "alemao": "alemão",
            "german": "alemão", "italiano": "italiano", "italian": "italiano",
            "mandarim": "mandarim", "mandarin": "mandarim", "chines": "mandarim",
            "japones": "japonês", "japanese": "japonês", "hebrew": "hebraico", "dutch": "holandês"}
_RE_IDIOMA = re.compile(r"\b(" + "|".join(_IDIOMAS) + r")\b")
_RE_NIVEL = re.compile(r"\b(fluent\w*|fluency|fluencia|fluente|proficien\w*|advanced|avancad\w*|"
                       r"nativ\w*|business level|full professional|conversa\w*|bilingue|bilingual|"
                       r"c1|c2|required|obrigatori\w*|imprescindivel|must)\b")
_RE_VIAGEM = re.compile(r"\b(travel\w*|viage\w*|viajar|viajes|desplazamientos?)\b")
_RE_VIAGEM_EXIGE = re.compile(r"(\d{1,3}\s*%|\b(frequent\w*|disponibilidade|availability|available|"
                              r"willing\w*|requer\w*|up to|ate|regular\w*|occasional\w*|"
                              r"eventua\w*|domestic|international\w*|nacionais|internacionais|"
                              r"clientes|clients|customers)\b)")
# "master" só com cara de diploma: "serves two masters" e "master data" não são formação.
_RE_FORMACAO = re.compile(r"\b(bachelor\w*|master s|masters? (?:degree|in|of)|mba|phd|doctorate|"
                          r"(university|college|academic|advanced) degree|degree (in|or|from)|"
                          r"graduacao|graduado|bacharel\w*|ensino superior|formacao superior|"
                          r"pos graduacao|mestrado|doutorado|licenciatura|titulo universitario|"
                          r"superior completo|undergraduate)\b")
_RE_NAO_FORMACAO = re.compile(r"\b(master data|master plan|scrum master)\b")
_RE_NEGADO = re.compile(r"\b(not required|is not a requirement|nao e necessari\w*|nao e obrigatori\w*|"
                        r"no es necesari\w*|no es obligatori\w*|not necessary)\b")
_RE_EXPERIENCIA = re.compile(r"\b(experien\w*|vivencia|atuacao|atuando|track record|background)\b")
_RUIDO_DOMINIO = re.compile(r"\b(high|hyper|fast) (growth|paced)\b|\bfast paced\b")


def _dominio_especifico(dominio):
    palavras = [p for p in _RUIDO_DOMINIO.sub(" ", dominio).split()[:3] if p not in _GENERICOS]
    return bool(palavras) and not all(p.isdigit() for p in palavras)


def _exige_experiencia(m, norm):
    """"N anos de experiência em X" ou "N+ years in X", com X específico. Sem a palavra
    experiência, só vale "anos" colado em "em/in/with" (evita "há 25 anos de história")."""
    if not _dominio_especifico(m.group("dominio")):
        return False
    if _RE_EXPERIENCIA.search(norm):
        return True
    return not m.group("meio").strip() and m.group("prep") != "de"


def eliminatorios(cargo, descricao):
    """Lista de avisos: [{"tipo", "nivel", "texto"}], obrigatórios antes dos desejáveis; no
    máximo um por tipo e nível (dois para experiência). texto: "Rótulo: «trecho do anúncio»"."""
    achados = []

    def anotar(tipo, nivel, texto):
        if sum(1 for a in achados if (a["tipo"], a["nivel"]) == (tipo, nivel)) < (2 if tipo == EXPERIENCIA else 1):
            achados.append({"tipo": tipo, "nivel": nivel, "texto": f"{ROTULOS[tipo]}: «{_trecho(texto, 120)}»"})

    titulo = normalizar(cargo)
    if _RE_AFIRMATIVA_TITULO.search(titulo) and re.search(_GRUPO + r"|afirmativa|exclusiva", titulo):
        anotar(AFIRMATIVA, OBRIGATORIO, cargo)
    for frase, tipo in secoes(descricao):
        if tipo == IGNORADA:
            continue
        norm = normalizar(frase)
        nivel = DESEJAVEL if tipo == DIFERENCIAL or _RE_DESEJAVEL.search(norm) else OBRIGATORIO
        if _RE_AFIRMATIVA_FRASE.search(norm):
            anotar(AFIRMATIVA, OBRIGATORIO, frase)
        if _RE_NEGADO.search(norm):
            continue  # "viagens não são necessárias", "not required"
        if any(_exige_experiencia(m, norm) for m in _RE_ANOS.finditer(norm)):
            anotar(EXPERIENCIA, nivel, frase)
        if _RE_IDIOMA.search(norm) and (_RE_NIVEL.search(norm) or nivel == DESEJAVEL):
            nomes = {_IDIOMAS[m.group(1)] for m in _RE_IDIOMA.finditer(norm)}
            if nomes - {"português"}:
                anotar(IDIOMA, nivel, frase)
        if _RE_FORMACAO.search(norm) and not _RE_NAO_FORMACAO.search(norm):
            anotar(FORMACAO, nivel, frase)
        if _RE_VIAGEM.search(norm) and _RE_VIAGEM_EXIGE.search(norm):
            anotar(VIAGEM, nivel, frase)
    achados.sort(key=lambda a: a["nivel"] != OBRIGATORIO)  # estável: mantém a ordem do anúncio
    return achados

