"""Grupo de localização de uma vaga, só para organizar a tela (etapa 8).

Calculado na hora de mostrar, a partir de "localidade" e "modalidade"; nunca gravado.
Não descarta, não veta, não muda ranking nem CSV. Regra conservadora: só é "fora do
Brasil" o que é claramente incompatível; falta de informação nunca esconde uma vaga.

  LOCAL_BRASIL   algum local no Brasil (presencial, híbrido ou sem modalidade).
                 Não quer dizer viável: deslocamento e frequência ficam a confirmar.
  REMOTO_BRASIL  remoto com algum local no Brasil.
  A_CONFIRMAR    todo o resto que não é claramente incompatível. Inclui remoto sem país e
                 remoto ligado a outro país: os campos atuais (localidade e modalidade) não
                 dizem com segurança se a contratação se restringe àquele país, então
                 nesta versão remoto fora do Brasil nunca é recolhido.
  FORA           presencial ou híbrido declarado, com TODOS os locais reconhecidos como
                 exterior. Cidade desconhecida ou modalidade ausente -> A_CONFIRMAR.
"""

import re

LOCAL_BRASIL = "local_brasil"
REMOTO_BRASIL = "remoto_brasil"
A_CONFIRMAR = "a_confirmar"
FORA = "fora_do_brasil"
GRUPOS = [LOCAL_BRASIL, REMOTO_BRASIL, A_CONFIRMAR, FORA]

# Um falso "Brasil" nunca esconde vaga (só a deixa na lista principal), então a lista
# pode ser generosa. "BZ - " é o prefixo que a Airwallex usa para São Paulo.
_BRASIL = re.compile(
    r"(?i)\b(brasil|brazil|s[ãa]o paulo|rio de janeiro|belo horizonte|curitiba|campinas|"
    r"porto alegre|florian[óo]polis|recife|salvador|fortaleza|bras[íi]lia|goi[âa]nia|"
    r"joinville|blumenau|uberl[âa]ndia|ribeir[ãa]o preto|s[ãa]o jos[ée] dos campos|"
    r"sorocaba|santos|vit[óo]ria|manaus|bel[ée]m|natal|jo[ãa]o pessoa|macei[óo]|"
    r"londrina|maring[áa]|osasco|barueri|alphaville|guarulhos|santo andr[ée]|"
    r"s[ãa]o bernardo do campo|jundia[íi]|niter[óo]i)\b|\bBZ - |(?-i:\b(SP|RJ)\b)")

_REMOTO = re.compile(r"(?i)\b(remot[oe]|anywhere|home office|work from home)\b")
_PRESENCIAL = re.compile(r"(?i)\b(on-?site|in-office|presencial|hybrid|h[íi]brido)\b")

# Um falso "exterior" esconderia vaga, então só entra aqui o que é inequívoco.
_EXTERIOR = re.compile(
    r"(?i)^((us|sg|au|uk|nl|hk|cn|jp|ca|de|fr|es|mx|co|ar|in|ae|ie|il|my|nz|kr|ch) - .+|"
    r".*\b(united states|usa|mexico|m[ée]xico|ciudad de m[ée]xico|mexico city|bogot[áa]|colombia|"
    r"argentina|buenos aires|chile|santiago de chile|lima|peru|per[úu]|montevideo|uruguay|"
    r"ecuador|spain|espa[ñn]a|madrid|barcelona|lisbon|lisboa|portugal|france|paris|"
    r"germany|berlin|united kingdom|london|amsterdam|netherlands|zurich|switzerland|"
    r"dublin|ireland|singapore|sydney|melbourne|australia|johannesburg|south africa|"
    r"miami|new york|nyc|san francisco|palo alto|seattle|austin|toronto|vancouver|canada|"
    r"dubai|tokyo|hong kong|shanghai|beijing|bangalore|bengaluru|india)\b.*)$")

_SEPARADORES = re.compile(r";|\||/|\bor\b|\bou\b|\band\b|\be\b|&")
_PONTAS = " ,.-()[]"


def _locais(localidade):
    sem_modalidade = _PRESENCIAL.sub("", _REMOTO.sub("", localidade))
    partes = (p.strip(_PONTAS) for p in _SEPARADORES.split(sem_modalidade))
    return [p for p in partes if p]


def grupo(localidade, modalidade=None):
    """Devolve LOCAL_BRASIL, REMOTO_BRASIL, A_CONFIRMAR ou FORA (ver o topo do módulo)."""
    loc = localidade or ""
    mod = modalidade or None  # "" (fila) = não declarada
    remoto = mod == "remoto" or (mod is None and bool(_REMOTO.search(loc)))
    if _BRASIL.search(loc):
        return REMOTO_BRASIL if remoto else LOCAL_BRASIL
    if remoto:
        return A_CONFIRMAR
    presencial = mod in ("presencial", "híbrido") or (mod is None and bool(_PRESENCIAL.search(loc)))
    locais = _locais(loc)
    if presencial and locais and all(_EXTERIOR.match(l) for l in locais):
        return FORA
    return A_CONFIRMAR
