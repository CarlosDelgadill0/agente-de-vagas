"""Mesma vaga com outro ID, situação de cada vaga e equipe que já recusou a candidatura.

Calculado na hora de mostrar a fila e nunca gravado como decisão: só organiza e avisa.
IDs diferentes não provam vagas diferentes (ex.: a mesma vaga republicada com outro ID).

- Assinatura da descrição: hashes curtos das frases com 6+ palavras (sem as seções de
  benefícios e institucionais). A fila guarda só os hashes, não o texto.
- Equivalentes (mesma empresa), comparando descrição, equipe e escopo (o cargo sem a equipe):
  * "Equivalente a uma já aplicada" (forte): 60%+ das frases da menor descrição iguais, com
    pelo menos 4 frases em comum, e a mesma equipe e o mesmo escopo (ou equipe não declarada).
    Frases repetidas em vagas de 3+ cargos da empresa (texto padrão) não contam;
  * "Possível equivalente" (dúvida): descrição parecida mas equipe, escopo ou local diferentes; ou,
    sem descrição para comparar, cargo idêntico com equipe declarada.
  * Descrições diferentes: vagas diferentes, mesmo com cargo parecido.
  Nada é unido nem escondido: cada vaga continua com o seu cartão.
- Situação: "nova" (Nova pra mim: marcada como nova, ou vista pela primeira vez na última
  busca), "ja_recomendada", "ja_aplicada" (Aplicado/Reprovado na fila, ou candidatura com o
  mesmo ID registrada por e-mail) e "equivalente_a_aplicada". A dúvida não muda a situação:
  vem em "equivalente" com forte=False.
- Disponibilidade, separada da situação: "Aberta" (apareceu na última busca, ou o portal
  oficial confirmou), "Encerrada" (só pela API oficial, verificar_links.py) ou "A confirmar".
- Recusa anterior na mesma equipe: só contexto discreto ("contexto_equipe"), nunca bloqueio
  nem penalidade; não muda ordem, situação nem status.
"""

import hashlib
import re

from aderencia import IGNORADA, secoes
from regras import normalizar

NOVA, JA_RECOMENDADA, JA_APLICADA, EQUIVALENTE = (
    "nova", "ja_recomendada", "ja_aplicada", "equivalente_a_aplicada")
ROTULOS = {NOVA: "Nova pra mim", JA_RECOMENDADA: "Já recomendada", JA_APLICADA: "Aplicado",
           EQUIVALENTE: "Equivalente a uma já aplicada"}
POSSIVEL = "Possível equivalente"
ABERTA, ENCERRADA, A_CONFIRMAR = "Aberta", "Encerrada", "A confirmar"
APLICADA, REPROVADA = "aplicada", "reprovada"  # status de candidatura registrada por e-mail

MIN_PALAVRAS = 6
LIMITE_ASSINATURA = 120
MIN_COMUNS = 4
PROPORCAO = 0.6

_SUFIXOS_LOCAL = re.compile(r"\b(brasil|brazil|sao paulo|sp|latam|remote|remoto|hibrido|hybrid)\b")


def assinatura(descricao):
    """Hashes (10 caracteres) das frases relevantes da descrição, sem repetir, na ordem."""
    vistos = []
    for frase, tipo in secoes(descricao):
        if tipo == IGNORADA:
            continue
        norm = normalizar(frase)
        if len(norm.split()) < MIN_PALAVRAS:
            continue
        h = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:10]
        if h not in vistos:
            vistos.append(h)
        if len(vistos) >= LIMITE_ASSINATURA:
            break
    return vistos


def equipe(cargo):
    """Equipe declarada no título: o trecho depois da primeira vírgula, barra vertical ou
    travessão. "Sr. Product Manager, Entregas XYZ" -> "entregas xyz". Sem separador -> ""."""
    partes = re.split(r"\s*(?:,|\||–|—|\s-\s)\s*", cargo or "", maxsplit=1)
    return normalizar(partes[1]) if len(partes) == 2 else ""


def escopo(cargo):
    """O cargo sem a equipe: "Sr. Product Manager, Entregas XYZ" -> "sr product manager"."""
    return normalizar(re.split(r"\s*(?:,|\||–|—|\s-\s)\s*", cargo or "", maxsplit=1)[0])


def mesma_empresa(a, b):
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return False
    return na == nb or re.search(r"\b" + re.escape(na) + r"\b", nb) is not None \
        or re.search(r"\b" + re.escape(nb) + r"\b", na) is not None


def _padrao_da_empresa(vagas):
    """Hashes que aparecem em vagas de 3+ cargos diferentes da mesma empresa: texto padrão,
    não conta. A mesma vaga publicada em vários lugares (mesmo cargo) não é texto padrão."""
    cargos = {}
    for v in vagas:
        for h in set(v.get("assinatura") or []):
            cargos.setdefault((normalizar(v.get("empresa")), h), set()).add(normalizar(v.get("cargo")))
    return {c for c, nomes in cargos.items() if len(nomes) >= 3}


def comparar(a, b, padrao=frozenset()):
    """None se não há indício; senão {"forte": bool, "por": texto}."""
    if not mesma_empresa(a.get("empresa"), b.get("empresa")):
        return None
    emp = normalizar(a.get("empresa"))
    sa = [h for h in a.get("assinatura") or [] if (emp, h) not in padrao]
    sb = [h for h in b.get("assinatura") or [] if (emp, h) not in padrao]
    if len(sa) >= MIN_COMUNS and len(sb) >= MIN_COMUNS:
        comuns = len(set(sa) & set(sb))
        menor = min(len(set(sa)), len(set(sb)))
        if comuns >= MIN_COMUNS and comuns / menor >= PROPORCAO:
            por = f"descrição: {comuns} de {menor} frases iguais"
            ea, eb = equipe(a.get("cargo")), equipe(b.get("cargo"))
            if ea and eb and ea != eb:
                return {"forte": False, "por": por + f"; equipes diferentes («{ea}» x «{eb}»)"}
            if escopo(a.get("cargo")) != escopo(b.get("cargo")):
                return {"forte": False, "por": por + "; cargos diferentes"}
            la, lb = normalizar(a.get("localidade")), normalizar(b.get("localidade"))
            if la and lb and la != lb:
                return {"forte": False, "por": por + f"; locais diferentes ({a.get('localidade')} x {b.get('localidade')})"}
            return {"forte": True, "por": por + ", mesma equipe e escopo"}
        return None  # as duas têm descrição e elas diferem: vagas diferentes
    ea = equipe(a.get("cargo"))
    if ea and not _SUFIXOS_LOCAL.fullmatch(ea) and normalizar(a.get("cargo")) == normalizar(b.get("cargo")):
        return {"forte": False, "por": "mesmo cargo e equipe (sem descrição para comparar)"}
    return None


def disponibilidade(v):
    """"Aberta", "Encerrada" ou "A confirmar" (calculado; o registro vem de verificar_links)."""
    reg = v.get("disponibilidade") if isinstance(v.get("disponibilidade"), dict) else {}
    em = reg.get("em") or ""
    if v.get("situacao_busca") == "presente" and (v.get("ultima_vez") or "") >= em:
        return ABERTA
    if reg.get("estado") in (ABERTA, ENCERRADA, A_CONFIRMAR):
        return reg["estado"]
    if v.get("situacao_busca") == "manual" and v.get("confirmada_em"):
        return ABERTA
    return A_CONFIRMAR


def _ja_aplicada(v):
    return v.get("status") in ("Aplicado", "Reprovado")


def _resumo(o, origem):
    return {"cargo": o.get("cargo"), "empresa": o.get("empresa"), "origem": origem,
            "status": o.get("status"), "chave": o.get("chave"), "id": o.get("id"),
            "data": o.get("marcado_em") or o.get("data")}


def anotar(vagas, externas=()):
    """Acrescenta "situacao", "equivalente", "disponibilidade_tela" e "contexto_equipe" (itens de
    fila.listar). externas: candidaturas registradas por e-mail que não estão na fila
    ({empresa, cargo, id, status: aplicada|reprovada, data})."""
    padrao = _padrao_da_empresa(vagas)
    externas = [dict(e, status={APLICADA: "Aplicado", REPROVADA: "Reprovado"}.get(e.get("status"), e.get("status")))
                for e in externas]
    for v in vagas:
        v["equivalente"], v["contexto_equipe"] = None, None
        v["disponibilidade_tela"] = disponibilidade(v)
        mesma_id = next((e for e in externas if mesma_empresa(e.get("empresa"), v.get("empresa"))
                         and e.get("id") and str(e["id"]) == str(v.get("id"))), None)
        if _ja_aplicada(v) or mesma_id:
            v["situacao"] = JA_APLICADA
            if mesma_id and not _ja_aplicada(v):
                v["equivalente"] = dict(_resumo(mesma_id, "email"), forte=True,
                                        por="mesmo ID da candidatura registrada por e-mail")
        else:
            achada = None
            for o in vagas:
                if o is v or not _ja_aplicada(o):
                    continue
                r = comparar(v, o, padrao)
                if r and (achada is None or (r["forte"] and not achada["forte"])):
                    achada = dict(_resumo(o, "fila"), **r)
            for e in externas:
                if achada and achada["forte"]:
                    break
                r = comparar(v, e)
                if r and achada is None:
                    achada = dict(_resumo(e, "email"), **r)
            v["equivalente"] = achada  # forte=False: "Possível equivalente" (só aviso)
            if achada and achada["forte"]:
                v["situacao"] = EQUIVALENTE
            elif v.get("nova") or (v.get("primeira_vez") and v.get("primeira_vez") == v.get("ultima_vez")):
                v["situacao"] = NOVA
            else:
                v["situacao"] = JA_RECOMENDADA
        if not _ja_aplicada(v):
            ev = equipe(v.get("cargo"))
            if ev and not _SUFIXOS_LOCAL.fullmatch(ev):
                recusas = [o for o in list(vagas) + externas
                           if o is not v and o.get("status") == "Reprovado"
                           and mesma_empresa(o.get("empresa"), v.get("empresa"))
                           and equipe(o.get("cargo")) == ev]
                if recusas:
                    o = recusas[0]
                    data = (o.get("marcado_em") or o.get("data") or "")[:10]
                    v["contexto_equipe"] = (f"Contexto: recusa anterior na equipe «{ev}» "
                                            f"(«{o.get('cargo')}»" + (f", {data}" if data else "") + ")")
    return vagas
