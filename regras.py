"""Regras puras do Agente de Vagas: filtro de Produto, remoto e deduplicação.

Nada aqui acessa a rede; tudo é testável com exemplos locais (ver tests/).
"""

import re
import unicodedata
from functools import lru_cache


@lru_cache(maxsize=100_000)  # a avaliação consulta as mesmas frases uma vez por termo
def normalizar(texto):
    """Minúsculas, sem acentos e com espaços simples: 'Gerente Sênior' -> 'gerente senior'."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^\w]+", " ", texto.lower())
    return " ".join(texto.split())


# --- Filtro de títulos de Produto -------------------------------------------
# Cobre gestão de produto (PM/PO/liderança). Senioridade (Associate, Senior, Sr,
# Staff, Principal, Group, Lead, Technical, I/II/III...) pode vir antes ou
# depois, por isso os padrões não ancoram no início do título.
PADROES_PRODUTO = [
    # Inglês
    r"\bproduct (manager|management|owner|lead|director)\b",
    # Tolera erros de digitação vistos em vagas reais, ex.: "Product Mananger".
    r"\bproduct man\w{0,3}ger\b",
    # "Head of Product" sim; "Head of Product Design/Marketing" não.
    r"\b(head|director|vp|vice president) (of )?product\b(?! (design|marketing))",
    # Português: "Gerente de Produto", "Gerente Sênior de Produtos",
    # "Coordenadora de Produto", "Head de Produto", "Líder de Produto"...
    r"\b(gerente|coordenador|coordenadora|diretor|diretora|head|lider)( \w+)? de produtos?\b",
]
_RE_PRODUTO = [re.compile(p) for p in PADROES_PRODUTO]


def eh_vaga_de_produto(titulo):
    t = normalizar(titulo)
    return any(r.search(t) for r in _RE_PRODUTO)


# --- Remoto ------------------------------------------------------------------
# Só é remoto se a localidade DISSER que é remoto. "Brasil", "Brazil" ou
# "São Paulo, Brasil" NÃO são sinônimo de remoto.
_RE_REMOTO = re.compile(r"\b(remote|remoto|remota|home office|anywhere|wfh)\b")


def eh_remoto_explicito(localidade):
    return bool(_RE_REMOTO.search(normalizar(localidade)))


def classificar_remoto(localidade, modalidade=None):
    """Valor da coluna remoto_explicito: "sim", "não" ou "não declarado".

    1. Se a fonte DECLAROU a modalidade (ex.: workplaceType do Lever), ela manda:
       remoto -> "sim"; híbrido/presencial -> "não".
    2. Senão, só o texto da localidade decide: remoto/remote -> "sim";
       qualquer outra coisa (inclusive "Brasil"/"Brazil") -> "não declarado".
    """
    if modalidade == "remoto":
        return "sim"
    if modalidade in ("híbrido", "presencial"):
        return "não"
    return "sim" if eh_remoto_explicito(localidade) else "não declarado"


# --- Deduplicação ------------------------------------------------------------
def deduplicar(vagas):
    """Remove duplicatas por (empresa, id), mantendo a primeira ocorrência.

    O mesmo ID em empresas diferentes NÃO é duplicata.
    Retorna (vagas_unicas, quantidade_removida).
    """
    vistas = set()
    unicas = []
    for v in vagas:
        chave = (v["empresa"], str(v["id"]))
        if chave in vistas:
            continue
        vistas.add(chave)
        unicas.append(v)
    return unicas, len(vagas) - len(unicas)
