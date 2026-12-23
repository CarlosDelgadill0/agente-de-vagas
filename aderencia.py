"""Regra de aderência v2 (etapa 5): duas perguntas separadas.

1. "Vale candidatar?"  -> "sim" ou "não".
   Só vira "não" por um limite confirmado pela pessoa (hoje: empresa bloqueada; salário
   declarado, claramente comparável e abaixo do mínimo; ou, com "exterior_so_remoto", vaga
   do exterior que não aceita quem mora no Brasil, ver localizacao.alcance). Tudo o que não está claro vira
   PENDÊNCIA ("a confirmar") e NÃO impede o "sim".
   Núcleo do trabalho distante nunca é decidido aqui: sem evidência, a vaga ganha a
   pendência "núcleo: revisar" e quem decide é a pessoa.

2. "Qual preparar primeiro?"  -> força da candidatura + bônus.
   Força = quantos DOMÍNIOS de evidência (do arquivo de critérios) o título/descrição
   acionam. Um sinal por domínio, não por ocorrência. Cada sinal é uma pista para
   conferir, não prova de que a pessoa atende a um requisito.
   Matriz de habilidades (notas 1–5 da pessoa): habilidade forte EXIGIDA soma um sinal;
   lacuna EXIGIDA limita a força a média. Seções de benefícios e institucionais não
   contam para sinais, bônus, tetos ou lacunas (salário e contratante leem tudo).
   Teto de força (ex.: vaga focada em dados): limita a força, nunca descarta.
   Bônus (ex.: Growth, empresa favorita, remoto) só desempatam; nunca vetam.

Os critérios pessoais ficam num JSON fora do Git (ver criterios.exemplo.json).
Nada aqui acessa a rede ou envia dados a lugar nenhum.
"""

import json
import re

import localizacao
from regras import normalizar

SIM, NAO = "sim", "não"
ALTA, MEDIA, BAIXA, A_CONFIRMAR = "alta", "média", "baixa", "a confirmar"
# Ordem de preparo: força conhecida primeiro; "a confirmar" (sem descrição) antes de "baixa".
_PESO_FORCA = {ALTA: 3, MEDIA: 2, A_CONFIRMAR: 1, BAIXA: 0}


class CriteriosInvalidos(Exception):
    pass


# --- Critérios -----------------------------------------------------------------
def carregar_criterios(caminho):
    """Lê e valida o JSON de critérios. Lança CriteriosInvalidos com uma mensagem clara."""
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            dados = json.load(f)
    except FileNotFoundError:
        raise CriteriosInvalidos(f"arquivo não encontrado: {caminho}") from None
    except json.JSONDecodeError as exc:
        raise CriteriosInvalidos(f"{caminho} não é JSON válido ({exc})") from None
    return validar_criterios(dados)


def validar_criterios(dados):
    if not isinstance(dados, dict):
        raise CriteriosInvalidos("o arquivo de critérios deve ser um objeto JSON")
    rem = dados.get("remuneracao", {})
    for campo in ("minimos", "referencias"):
        for item in rem.get(campo, []):
            for chave in ("regime", "moeda", "periodo", "valor"):
                if chave not in item:
                    raise CriteriosInvalidos(f"remuneracao.{campo}: item sem '{chave}'")
            if not isinstance(item["valor"], (int, float)) or item["valor"] <= 0:
                raise CriteriosInvalidos(f"remuneracao.{campo}: valor inválido")
    for campo in ("dominios", "bonus"):
        for item in dados.get(campo, []):
            if not item.get("nome") or not item.get("termos"):
                raise CriteriosInvalidos(f"{campo}: cada item precisa de 'nome' e 'termos'")
    for item in dados.get("tetos_de_forca", []):
        if not item.get("nome") or item.get("maximo") not in (MEDIA, BAIXA):
            raise CriteriosInvalidos("tetos_de_forca: cada item precisa de 'nome' e 'maximo' "
                                     "('média' ou 'baixa')")
        if not item.get("termos_titulo") and not item.get("termos_descricao"):
            raise CriteriosInvalidos("tetos_de_forca: informe 'termos_titulo' e/ou 'termos_descricao'")
    for h in dados.get("habilidades", []):
        if not h.get("id") or not h.get("nome") or not h.get("termos"):
            raise CriteriosInvalidos("habilidades: cada item precisa de 'id', 'nome' e 'termos'")
        if not isinstance(h.get("nota"), int) or not 1 <= h["nota"] <= 5:
            raise CriteriosInvalidos(f"habilidades: nota de {h['id']} deve ser um inteiro de 1 a 5")
    for campo in ("empresas_bloqueadas", "preferencia_empresas"):
        if not isinstance(dados.get(campo, []), list):
            raise CriteriosInvalidos(f"{campo} deve ser uma lista")
    if not isinstance(dados.get("exterior_so_remoto", False), bool):
        raise CriteriosInvalidos("exterior_so_remoto deve ser true ou false")
    return dados


# --- Busca de termos (sobre texto normalizado: minúsculas, sem acento) ------------
def _regex_termo(termo):
    """'integracoes' casa a palavra inteira; 'entregador*' casa o prefixo."""
    prefixo = termo.strip().endswith("*")
    base = normalizar(termo.rstrip("*"))
    return re.compile(r"\b" + re.escape(base) + (r"\w*" if prefixo else r"\b"))


def frases(texto):
    """Quebra a descrição em frases/linhas, para mostrar o trecho que acionou o sinal."""
    partes = []
    for linha in (texto or "").splitlines():
        partes.extend(p.strip() for p in re.split(r"(?<=[.;!?])\s+", linha) if p.strip())
    return partes


def _trecho(frase, limite=140):
    frase = frase.lstrip("- ").strip()
    return frase if len(frase) <= limite else frase[: limite - 1].rstrip() + "…"


def primeiro_trecho(termos, textos):
    """Primeiro trecho (título ou frase da descrição) que contém algum dos termos."""
    regexes = [_regex_termo(t) for t in termos]
    for texto in textos:
        norm = normalizar(texto)
        if any(r.search(norm) for r in regexes):
            return _trecho(texto)
    return None


def termos_presentes(termos, textos):
    """Quais termos (distintos) aparecem em algum dos textos."""
    norms = [normalizar(t) for t in textos]
    return [t for t in termos if any(_regex_termo(t).search(n) for n in norms)]


# --- Teto de força (ex.: vaga focada em dados) ------------------------------------
def avaliar_tetos(cargo, frases_desc, criterios):
    """Retorna (teto ou None, pendencias).

    Para não concluir só pelo título, o teto vale quando:
      - o título casa E a descrição confirma com pelo menos 1 termo; ou
      - a descrição sozinha tem pelo menos `minimo_descricao` termos distintos (padrão 2).
    Título que casa sem confirmação na descrição vira só pendência para conferir.
    """
    teto, pendencias = None, []
    for regra in criterios.get("tetos_de_forca", []):
        no_titulo = termos_presentes(regra.get("termos_titulo", []), [cargo])
        na_desc = termos_presentes(regra.get("termos_descricao", []), frases_desc)
        minimo = regra.get("minimo_descricao", 2)
        if (no_titulo and na_desc) or len(na_desc) >= minimo:
            base = ", ".join((no_titulo and ["título"] or []) + na_desc)
            pendencias.append(f"{regra['nome']}: força limitada a {regra['maximo']} "
                              f"(conferir; sinais: {base})")
            if teto is None or _PESO_FORCA[regra["maximo"]] < _PESO_FORCA[teto]:
                teto = regra["maximo"]
        elif no_titulo:
            pendencias.append(f"possível {regra['nome']} pelo título, sem confirmação na descrição: conferir")
    return teto, pendencias


# --- Remuneração ----------------------------------------------------------------
_RE_VALOR = re.compile(
    r"(?P<moeda>R\$|BRL|US\$|U\$|USD|€|EUR|£|GBP)\s*(?P<num>\d[\d.,]*)\s*(?P<mult>mil\b|k\b)?"
    r"|(?P<num2>\d[\d.,]*)\s*(?P<mult2>mil\b|k\b)?\s*(?P<moeda2>reais\b|BRL\b)",
    re.IGNORECASE)
_MOEDAS = {"r$": "BRL", "brl": "BRL", "reais": "BRL", "us$": "USD", "u$": "USD", "usd": "USD",
           "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
_RE_MES = re.compile(r"\b(mes|mensal|mensais|month|monthly)\b")
_RE_ANO = re.compile(r"\b(ano|anual|anuais|year|yearly|annual|annum)\b")
_RE_CLT = re.compile(r"\bclt\b")
_RE_PJ = re.compile(r"\b(pj|pessoa juridica|contractor)\b")


def _numero(texto, mult):
    """'12.000' / '12.000,00' / '12,000.00' / '12' + 'mil' -> 12000.0 (None se não der)."""
    t = texto.rstrip(".,")
    if "." in t and "," in t:
        decimal = "," if t.rfind(",") > t.rfind(".") else "."
        milhar = "." if decimal == "," else ","
        t = t.replace(milhar, "").replace(decimal, ".")
    elif "," in t or "." in t:
        sep = "," if "," in t else "."
        inteiro, _, resto = t.rpartition(sep)
        t = t.replace(sep, "") if len(resto) == 3 else inteiro.replace(sep, "") + "." + resto
    try:
        valor = float(t)
    except ValueError:
        return None
    return valor * 1000 if mult else valor


def valores_declarados(textos):
    """Menções a dinheiro, frase a frase: [{moeda, valores, periodo, regime, trecho}].

    periodo/regime ficam None quando a frase não diz, ou diz mais de um (ambíguo).
    """
    achados = []
    for texto in textos:
        valores, moedas = [], set()
        for m in _RE_VALOR.finditer(texto):
            moeda = _MOEDAS.get((m.group("moeda") or m.group("moeda2") or "").lower())
            num = _numero(m.group("num") or m.group("num2"), m.group("mult") or m.group("mult2"))
            if moeda and num:
                valores.append(num)
                moedas.add(moeda)
        if not valores:
            continue
        norm = normalizar(texto)
        mes, ano = bool(_RE_MES.search(norm)), bool(_RE_ANO.search(norm))
        clt, pj = bool(_RE_CLT.search(norm)), bool(_RE_PJ.search(norm))
        achados.append({
            "moeda": moedas.pop() if len(moedas) == 1 else None,
            "valores": valores,
            "periodo": "mes" if mes and not ano else ("ano" if ano and not mes else None),
            "regime": "CLT" if clt and not pj else ("PJ" if pj and not clt else None),
            "trecho": _trecho(texto),
        })
    return achados


def _limite(lista, achado):
    for item in lista:
        if (item["regime"].upper() == achado["regime"] and item["moeda"].upper() == achado["moeda"]
                and item["periodo"] == achado["periodo"]):
            return item
    return None


def avaliar_remuneracao(cargo, textos, criterios):
    """Retorna (motivo_nao ou None, pendencias)."""
    rem = criterios.get("remuneracao", {})
    achados = valores_declarados(textos)
    if not achados:
        return None, ["salário a confirmar (anúncio não informa)"]
    comparaveis, ambiguos = [], []
    for a in achados:
        minimo = _limite(rem.get("minimos", []), a) if a["moeda"] and a["periodo"] and a["regime"] else None
        (comparaveis if minimo else ambiguos).append((a, minimo))
    pendencias = [f"salário a confirmar (valor não comparável: «{a['trecho']}»)" for a, _ in ambiguos]
    abaixo = [(a, m) for a, m in comparaveis if max(a["valores"]) < m["valor"]]
    if comparaveis and len(abaixo) == len(comparaveis) and not ambiguos:
        a, m = abaixo[0]
        return (f"salário declarado ({_moeda(max(a['valores']))}/mês {a['regime']}) abaixo do "
                f"seu mínimo {a['regime']} ({_moeda(m['valor'])})"), []
    cargo_norm = normalizar(cargo)
    for a, _ in comparaveis:
        ref = _limite(rem.get("referencias", []), a)
        niveis = [_regex_termo(n) for n in (ref or {}).get("niveis", [])]
        if ref and any(r.search(cargo_norm) for r in niveis) and max(a["valores"]) < ref["valor"]:
            pendencias.append(f"salário abaixo da sua referência para o nível "
                              f"({_moeda(ref['valor'])} {a['regime']}); não descarta")
    if abaixo:
        pendencias.append("algum valor declarado está abaixo do mínimo, mas o anúncio é ambíguo: conferir")
    return None, pendencias


def _moeda(valor):
    return "R$ " + f"{valor:,.0f}".replace(",", ".")


# --- Local e modalidade -----------------------------------------------------------
# "Brasil"/"Brazil" em qualquer lugar, ou sigla de estado depois de vírgula/hífen
# ("Campinas, SP"). Limite conhecido: "ES" também é a sigla da Espanha.
_RE_BRASIL = re.compile(
    r"\b(brasil|brazil)\b"
    r"|[,-]\s*(ac|al|ap|am|ba|ce|df|es|go|ma|mt|ms|mg|pa|pb|pr|pe|pi|rj|rn|rs|ro|rr|sc|sp|se|to)\s*(?=[,;]|$)",
    re.IGNORECASE)


def avaliar_local(vaga, remoto):
    """Pendências de modalidade/local. Nunca descarta (os limites aceitam o Brasil todo)."""
    modalidade = vaga.get("modalidade")
    if remoto == "sim":
        return []
    if modalidade in ("presencial", "híbrido"):
        if not _RE_BRASIL.search(vaga.get("localidade") or ""):
            return [f"{modalidade}: local a confirmar (pode ser fora do Brasil)"]
        return []
    return ["modalidade a confirmar (não declarada)"]


FORA_DO_BRASIL = "fora do Brasil"  # começo do motivo; o resumo agrupa por ele


def avaliar_alcance(vaga, remoto, criterios):
    """(motivo do "não" ou None, pendências). Só com "exterior_so_remoto": true a vaga do
    exterior precisa ser remota e aceitar quem mora no Brasil; sem isso, vale avaliar_local."""
    if not criterios.get("exterior_so_remoto"):
        return None, avaliar_local(vaga, remoto)
    resposta, motivo = localizacao.alcance(vaga.get("localidade"), vaga.get("modalidade"),
                                           vaga.get("descricao"))
    if resposta == localizacao.NAO_ALCANCA:
        return f"{FORA_DO_BRASIL}: {motivo}", []
    if resposta == localizacao.ALCANCA and vaga.get("modalidade") in ("presencial", "híbrido"):
        return None, []  # o local tem o Brasil
    pendencias = avaliar_local(vaga, remoto)
    if resposta == localizacao.CONFIRMAR and motivo:
        pendencias.append(motivo)
    return None, pendencias


# --- Contratante -------------------------------------------------------------------
# Sinais de que quem publica NÃO é quem contrata (recrutadora, vaga confidencial).
# "Atuar no cliente X" (consultoria) não entra aqui: nesse caso a consultoria contrata.
_EMPRESA_INDEFINIDA = re.compile(r"^(|confidencial|confidential|sigilosa|empresa confidencial|"
                                 r"nao informada|nao divulgada)$")
_RE_CONTRATANTE_INDEFINIDO = re.compile(
    r"\b(empresa confidencial|cliente confidencial|vaga confidencial|confidential company|"
    r"confidential client|contratando para (o )?nosso cliente|contratacao para (o )?nosso cliente|"
    r"vaga para (o )?nosso cliente|recrutando para (o )?nosso cliente|hiring for our client|"
    r"on behalf of (our client|(a|our) partner( company)?)|our client is hiring|nosso cliente esta contratando)\b")


def _contem_nome(texto_norm, nome):
    return re.search(r"\b" + re.escape(normalizar(nome)) + r"\b", texto_norm) is not None


def avaliar_contratante(vaga, frases_desc, criterios):
    """Retorna (motivo_nao ou None, pendencias).

    - Contratante (campo empresa) é uma bloqueada -> "não". Casa o nome inteiro dentro do
      nome da empresa: "Fulana S.A." casa "Fulana".
    - Bloqueada citada só como cliente, parceira ou projeto de OUTRA contratante -> nada.
    - Não está claro quem contrata (empresa vazia/confidencial ou texto de recrutadora)
      -> pendência "contratante a confirmar", sem excluir.
    """
    bloqueadas = criterios.get("empresas_bloqueadas", [])
    empresa = normalizar(vaga.get("empresa"))
    for nome in bloqueadas:
        if empresa and _contem_nome(empresa, nome):
            return "empresa bloqueada por você", []

    texto = normalizar(" ".join(frases_desc))
    indefinido = bool(_EMPRESA_INDEFINIDA.match(empresa)) or bool(_RE_CONTRATANTE_INDEFINIDO.search(texto))
    if not indefinido:
        return None, []
    citadas = [n for n in bloqueadas if _contem_nome(texto, n)]
    extra = f"; cita empresa bloqueada: {', '.join(citadas)}" if citadas else ""
    return None, [f"contratante a confirmar (quem publica pode não ser quem contrata{extra})"]


# --- Seções do anúncio ---------------------------------------------------------------
IGNORADA, REQUISITO, DIFERENCIAL, OUTRA = "ignorada", "requisito", "diferencial", "outra"

# Títulos conhecidos (texto sem acento, minúsculo; casa o começo da linha).
_TITULOS = {
    IGNORADA: ["what we offer", "our benefits", "benefits", "beneficios", "nossos beneficios",
               "informacoes adicionais", "nosso modo de fazer", "get to know us", "about us",
               "sobre nos", "sobre a empresa", "quem somos", "diversity", "diversidade",
               "why join us", "perks"],
    REQUISITO: ["ingredientes que buscamos", "requisitos", "requirements", "who you are",
                "what you ll need", "what you will need", "what we re looking for",
                "what we are looking for", "qualifications", "minimum qualifications",
                "o que buscamos", "o que esperamos", "o que voce precisa", "must have",
                "must haves", "you have", "you should have", "basic qualifications",
                "esperamos de voce", "essentials", "essential"],
    DIFERENCIAL: ["para realcar o sabor", "diferenciais", "diferencial", "sera um diferencial",
                  "nice to have", "nice to haves", "good to have", "preferred qualifications",
                  "preferred experience", "preferred skills", "preferred requirements",
                  "preferred", "bonus points", "bonus", "it s a plus", "plus",
                  "requisitos desejaveis", "qualificacoes desejaveis", "desejavel", "desejaveis"],
}
# Palavras soltas que só são título se forem a linha inteira ("Preferred", "Bonus"): evita
# tratar "Preferred location: São Paulo" ou "Bonus anual" como começo de seção.
_SO_A_LINHA = {"essential", "essentials", "preferred", "bonus", "desejavel", "desejaveis"}
_RE_DIFERENCIAL_NA_FRASE = re.compile(
    r"\b(diferencial|nice to have|is a plus|e um plus|sera um plus|preferred)\b")


def _tipo_titulo(linha):
    """Se a linha for um título de seção, devolve o tipo; senão None.

    Conhecido: começa com um dos títulos acima (até 8 palavras).
    Genérico: até 8 palavras, não é item de lista e termina com ':' ou está em MAIÚSCULAS
    -> abre uma seção comum (OUTRA), o que encerra uma seção ignorada anterior.
    """
    texto = linha.strip()
    if not texto or texto.startswith("-"):
        return None
    norm = normalizar(texto)
    if len(norm.split()) > 8:
        return None
    # O título mais longo vence: "requisitos desejaveis" é diferencial, não requisito.
    casados = [(len(t), tipo) for tipo, titulos in _TITULOS.items() for t in titulos
               if norm == t or (t not in _SO_A_LINHA and norm.startswith(t + " "))]
    if casados:
        return max(casados)[1]
    letras = [c for c in texto if c.isalpha()]
    if texto.endswith(":") or (letras and texto.upper() == texto):
        return OUTRA
    return None


def secoes(descricao):
    """Frases da descrição com o tipo de seção: [(frase, tipo)]. Títulos não entram."""
    resultado, atual = [], OUTRA
    for linha in (descricao or "").splitlines():
        tipo = _tipo_titulo(linha)
        if tipo:
            atual = tipo
            continue
        for frase in frases(linha):
            t = atual
            if t != IGNORADA and _RE_DIFERENCIAL_NA_FRASE.search(normalizar(frase)):
                t = DIFERENCIAL
            resultado.append((frase, t))
    return resultado


def primeiro_trecho_com_secao(termos, pares):
    """Como primeiro_trecho, mas sobre [(texto, tipo)]; devolve (trecho, tipo) ou (None, None).
    Prefere um trecho em REQUISITO, se houver."""
    regexes = [_regex_termo(t) for t in termos]
    achados = [(texto, tipo) for texto, tipo in pares
               if any(r.search(normalizar(texto)) for r in regexes)]
    if not achados:
        return None, None
    texto, tipo = next((p for p in achados if p[1] == REQUISITO), achados[0])
    return _trecho(texto), tipo


# --- Matriz de habilidades (notas 1–5 da pessoa) ----------------------------------------
FORTE, LACUNA = 4, 2  # nota >= 4: ponto forte; nota <= 2: lacuna


def avaliar_habilidades(pares, criterios, dominios_ja_contados):
    """Retorna (sinais_extras, teto, pendencias).

    - Forte (nota >= 4) EXIGIDA (seção de requisitos) e não genérica -> sinal extra, a menos
      que seja "mesmo_que" um domínio do CV já contado.
    - Lacuna (nota <= 2) exigida -> força no máximo média + pendência com o trecho.
    - Lacuna fora dos requisitos -> só pendência "lacuna possível".
    """
    sinais, pendencias, teto = [], [], None
    for h in criterios.get("habilidades", []):
        trecho, tipo = primeiro_trecho_com_secao(h["termos"], pares)
        if not trecho:
            continue
        rotulo = f"{h['id']} {h['nome']} (nota {h['nota']})"
        if h["nota"] >= FORTE and tipo == REQUISITO and not h.get("generica"):
            if h.get("mesmo_que") not in dominios_ja_contados:
                sinais.append({"dominio": rotulo, "evidencia": "", "trecho": trecho,
                               "origem": "habilidade"})
        elif h["nota"] <= LACUNA:
            if tipo == REQUISITO:
                teto = MEDIA
                pendencias.append(f"lacuna exigida: {rotulo}, força limitada a média: «{trecho}»")
            else:
                pendencias.append(f"lacuna possível (não exigida): {rotulo}: «{trecho}»")
    return sinais, teto, pendencias


# --- Avaliação de uma vaga ----------------------------------------------------------
def avaliar(vaga, remoto, criterios):
    """remoto = valor de classificar_remoto ("sim" / "não" / "não declarado")."""
    descricao = vaga.get("descricao") or ""
    pares = [(vaga["cargo"], OUTRA)] + [p for p in secoes(descricao) if p[1] != IGNORADA]
    textos = [t for t, _ in pares]  # sinais, bônus e tetos ignoram benefícios e institucional

    motivo_nao, pendencias = avaliar_remuneracao(vaga["cargo"], frases(descricao), criterios)
    bloqueio, pend_contratante = avaliar_contratante(vaga, frases(descricao), criterios)
    fora, pend_local = avaliar_alcance(vaga, remoto, criterios)
    if bloqueio or fora:  # limites confirmados pela pessoa: vêm antes do salário
        motivo_nao = bloqueio or fora
    pendencias = pend_contratante + pendencias
    pendencias += pend_local

    sinais = []
    for d in criterios.get("dominios", []):
        trecho = primeiro_trecho(d["termos"], textos)
        if trecho:  # um sinal por domínio, por mais vezes que os termos apareçam
            sinais.append({"dominio": d["nome"], "evidencia": d.get("evidencia", ""), "trecho": trecho,
                           "origem": "cv"})
    extras, teto_hab, pend_hab = avaliar_habilidades(pares, criterios, {s["dominio"] for s in sinais})
    sinais += extras
    pendencias += pend_hab

    if not descricao.strip():
        forca = A_CONFIRMAR
        pendencias.append("descrição não veio: força a confirmar")
    elif len(sinais) >= 2:
        forca = ALTA
    elif len(sinais) == 1:
        forca = MEDIA
    else:
        forca = BAIXA
        pendencias.append("núcleo: revisar (nenhuma evidência encontrada por palavra-chave)")

    teto, pend_teto = avaliar_tetos(vaga["cargo"], textos[1:], criterios)
    pendencias += pend_teto
    if teto_hab and (teto is None or _PESO_FORCA[teto_hab] < _PESO_FORCA[teto]):
        teto = teto_hab
    if teto and forca in (ALTA, MEDIA) and _PESO_FORCA[forca] > _PESO_FORCA[teto]:
        forca = teto

    bonus = [b["nome"] for b in criterios.get("bonus", []) if primeiro_trecho(b["termos"], textos)]
    favoritas = {normalizar(e) for e in criterios.get("empresas_favoritas", [])}
    if normalizar(vaga["empresa"]) in favoritas:
        bonus.append("empresa favorita")
    if criterios.get("bonus_remoto") and remoto == "sim":
        bonus.append("remoto")

    # Último desempate: posição da empresa na ordem de preferência (fora da lista = depois).
    preferencia = [normalizar(e) for e in criterios.get("preferencia_empresas", [])]
    empresa = normalizar(vaga["empresa"])
    posicao = preferencia.index(empresa) if empresa in preferencia else len(preferencia)

    return {"vale": NAO if motivo_nao else SIM, "motivo_nao": motivo_nao,
            "pendencias": pendencias, "forca": forca, "sinais": sinais, "bonus": bonus,
            "preferencia": posicao, "fora_do_alcance": bool(fora) and not bloqueio}


def chave_de_ordem(a):
    """Força > nº de sinais do CV > nº total de sinais (CV + habilidades fortes exigidas)
    > nº de bônus > ordem de preferência da empresa. Empate total mantém a ordem de chegada.

    Sinais do CV vêm antes porque são experiência comprovada num domínio; a nota da
    habilidade é autoavaliação.
    """
    cv = sum(1 for s in a["sinais"] if s.get("origem", "cv") == "cv")
    return (-_PESO_FORCA[a["forca"]], -cv, -len(a["sinais"]), -len(a["bonus"]),
            a.get("preferencia", 0))


def ordenar(avaliadas):
    """avaliadas: lista de (vaga, avaliacao). Preenche avaliacao["ordem"] (1, 2, ...)
    para quem vale candidatar; "não" fica sem ordem. Retorna a lista na ordem de preparo."""
    candidatas = sorted((p for p in avaliadas if p[1]["vale"] == SIM),
                        key=lambda par: chave_de_ordem(par[1]))  # estável
    for i, (_, a) in enumerate(candidatas, 1):
        a["ordem"] = i
    for _, a in avaliadas:
        a.setdefault("ordem", None)
    return candidatas


# --- Colunas do CSV ---------------------------------------------------------------
COLUNAS_ADERENCIA = ["vale_candidatar", "pendencias", "forca", "evidencias", "bonus", "ordem_preparo"]


def colunas_csv(a):
    vale = a["vale"] if a["vale"] == SIM else f"não: {a['motivo_nao']}"
    evid = " | ".join(f"{s['dominio']}: «{s['trecho']}»" for s in a["sinais"])
    return [vale, "; ".join(a["pendencias"]), a["forca"], evid, ", ".join(a["bonus"]),
            a["ordem"] if a["ordem"] else ""]
