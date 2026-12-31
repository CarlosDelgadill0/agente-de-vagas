"""Sugere a pretensão salarial de cada vaga: o agente pesquisa, este código faz a conta.

Uso:  python salario.py preparar --rodada AAAA-MM-DD --vagas perfil/lotes/AAAA-MM-DD.json [--so CHAVE ...]
      python salario.py calcular --rodada AAAA-MM-DD

"preparar" grava em perfil/salarios/rodadas/RODADA/casos/ um arquivo por vaga, só com o que o
agente precisa: empresa, cargo, local, contrato e os trechos do anúncio que falam de dinheiro,
contrato ou experiência. O agente pesquisador-de-salario (.claude/agents/) tem internet, então não
recebe nada da pessoa: nem o mínimo, nem a pretensão, nem a resposta da empresa.

"calcular" lê a pesquisa.json do agente, recusa o que não se sustenta e aplica as regras:
  1. o anúncio tem faixa -> o meio dela, na moeda e no período do anúncio;
  2. não tem -> o meio da faixa de mercado do cargo e do nível, se a pesquisa for boa. Com mais de uma
     pesquisa séria, a faixa é a média delas: apoiada numa só, a sugestão herda o viés dessa fonte;
  3. pesquisa fraca -> o valor padrão da pessoa;
  4. nunca abaixo do mínimo dela.
Os valores da pessoa ficam em perfil/ (fora do Git). Nada aqui muda a fila nem envia candidatura.
Se houver perfil/salarios/informados.json ({chave: {"valor", "desfecho"}}), mostra a comparação.
"""

import argparse
import os
import re
import sys
from urllib.parse import urlsplit

from avaliacao_agente import RodadaInvalida, gravar, ler

RAIZ = os.path.dirname(os.path.abspath(__file__))
CONFIANCAS = ("alta", "média", "baixa")
PERIODOS = {"mês": "por mês", "ano": "por ano", "hora": "por hora"}
MOEDAS = {"BRL": "R$", "USD": "US$", "EUR": "€"}
# Arredonda para um número que uma pessoa diria.
PASSOS = {("BRL", "mês"): 500, ("USD", "mês"): 50, ("EUR", "mês"): 50, "ano": 1000, "hora": 1}
# Fora disso, por mês e em reais, é erro de leitura (valor por ano, por hora ou de outra coisa).
PLAUSIVEL = (2000, 90000)
PERTO = 1.25  # duas pesquisas concordam se o topo de uma passa o da outra em até 25%
MAX_TRECHOS, MAX_TAMANHO = 12, 240
SINAIS = re.compile(
    r"(?:R\$|US\$|\$|€|\bUSD|\bBRL|\bEUR)\s*\d|\d\s*(?:USD|BRL|EUR|reais|euros|dólares)\b|\bCLT\b|\bPJ\b"
    r"|pessoa jurídica|contractor|salári|salary|remunera|compensation"
    r"|\d+\s*\+?\s*(?:anos|years)|sênior|senior|pleno|especialista", re.I)
NUMERO = re.compile(r"(\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+)(?:[.,]\d{1,2}(?!\d))?\s*(k\b|mil\b)?", re.I)


def trechos(texto):
    """Só as frases sobre dinheiro, contrato, nível ou experiência, sem repetir."""
    achados = []
    for frase in re.split(r"\n+|(?<=[.;!?])\s+", texto or ""):
        m = SINAIS.search(frase)
        if m:
            inicio = max(0, m.start() - MAX_TAMANHO // 2)
            pedaco = frase[inicio:inicio + MAX_TAMANHO].strip()
            if pedaco not in achados:
                achados.append(pedaco)
    # Dinheiro primeiro: é o que não pode ficar de fora se houver frase demais.
    achados.sort(key=lambda t: not re.search(r"(?:R\$|\$|€|USD|BRL|EUR)\s*\d", t))
    return achados[:MAX_TRECHOS]


def numeros(texto):
    """{3500, 4100} de "US$ 3,500 a 4.100"; "102K" e "15 mil" viram milhares."""
    return {int(re.sub(r"[.,]", "", m[1])) * (1000 if m[2] else 1) for m in NUMERO.finditer(texto or "")}


def _pasta(raiz, rodada):
    if not re.fullmatch(r"[a-z0-9-]{1,40}", rodada):
        raise RodadaInvalida("o nome da rodada usa só letras minúsculas, números e hífen")
    return os.path.join(raiz, "perfil", "salarios", "rodadas", rodada)


def preparar(raiz, rodada, vagas, so=None):
    """Grava os casos da rodada. so: só as vagas destas chaves (as que a pessoa pode aprovar)."""
    pasta = _pasta(raiz, rodada)
    if so:
        faltam = set(so) - {v["chave"] for v in vagas}
        if faltam:
            raise RodadaInvalida(f"chave fora do arquivo de vagas: {', '.join(sorted(faltam))}")
        vagas = [v for v in vagas if v["chave"] in so]
    if os.path.isdir(pasta):
        raise RodadaInvalida(f"a rodada {rodada} já existe; use outro nome")
    if not vagas:
        raise RodadaInvalida("nenhuma vaga para preparar")
    for n, v in enumerate(vagas, 1):
        gravar(os.path.join(pasta, "casos", f"{n:02d}.json"), {
            "n": n, "chave": v["chave"], **{c: v.get(c) for c in ("empresa", "cargo", "localidade", "modalidade")},
            "contrato": v.get("contrato"), "faixa_da_fonte": v.get("faixa"), "trechos": trechos(v.get("descricao"))})
    return pasta, len(vagas)


def _faixa(dados, onde):
    """A faixa conferida, ou None. Número solto, invertido ou sem unidade não passa."""
    if dados is None:
        return None
    try:
        minimo, maximo, moeda, periodo = (dados[c] for c in ("min", "max", "moeda", "periodo"))
    except (KeyError, TypeError) as exc:
        raise RodadaInvalida(f"{onde}: faixa precisa de min, max, moeda e periodo") from exc
    if (not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (minimo, maximo))
            or not 0 < minimo <= maximo or moeda not in MOEDAS or periodo not in PERIODOS):
        raise RodadaInvalida(f"{onde}: faixa inválida")
    return {"min": minimo, "max": maximo, "moeda": moeda, "periodo": periodo}


def _mercado(fontes, lugar, onde):
    """(faixa média das pesquisas com método, confiança máxima que elas permitem). Sem nenhuma: (None, "baixa")."""
    por_site = {}
    for f in fontes:
        site = urlsplit(f.get("url") or "").hostname if isinstance(f, dict) else None
        if not site:
            raise RodadaInvalida(f"{onde}: fonte sem endereço")
        if not isinstance(f.get("metodo"), bool) or "faixa" not in f:  # senão cairia no padrão sem avisar
            raise RodadaInvalida(f"{onde}: a fonte {site} precisa de metodo (true ou false) e faixa")
        faixa = _faixa(f.get("faixa"), f"{onde}, {site}")
        if faixa and f.get("metodo") is True:
            por_site.setdefault(site, faixa)  # duas páginas do mesmo site são a mesma pesquisa
    faixas = list(por_site.values())
    if not faixas:
        return None, "baixa"
    if len({(f["moeda"], f["periodo"]) for f in faixas}) > 1:
        raise RodadaInvalida(f"{onde}: fontes em moedas ou períodos diferentes")
    if lugar == "brasil" and any((f["moeda"], f["periodo"]) != ("BRL", "mês") or f["min"] < PLAUSIVEL[0]
                                 or f["max"] > PLAUSIVEL[1] for f in faixas):
        raise RodadaInvalida(f"{onde}: o mercado no Brasil é em reais por mês, entre {PLAUSIVEL[0]} e {PLAUSIVEL[1]}")
    topos = [f["max"] for f in faixas]
    media = {**faixas[0], **{c: sum(f[c] for f in faixas) / len(faixas) for c in ("min", "max")}}
    return media, "alta" if len(faixas) >= 2 and max(topos) <= PERTO * min(topos) else "média"


def conferir(caso, resposta):
    """A resposta do agente para um caso, já conferida."""
    onde = f"caso {caso['n']}"
    if resposta.get("confianca") not in CONFIANCAS or resposta.get("lugar") not in ("brasil", "exterior"):
        raise RodadaInvalida(f"{onde}: falta confianca ou lugar")
    anuncio = _faixa(resposta.get("anuncio"), f"{onde}, anuncio")
    fontes = resposta.get("fontes") or []
    mercado, teto = _mercado(fontes, resposta["lugar"], onde)
    if anuncio:
        teto = "alta"  # o número foi achado no próprio anúncio, logo abaixo
        fonte = caso.get("faixa_da_fonte") or {}
        escritos = numeros(" ".join(caso["trechos"])) | {fonte.get("min"), fonte.get("max")}
        if not {anuncio["min"], anuncio["max"]} <= escritos:
            raise RodadaInvalida(f"{onde}: a faixa do anúncio não está no anúncio")
    contrato = caso.get("contrato") or resposta.get("contrato")
    return {"anuncio": anuncio, "mercado": mercado, "lugar": resposta["lugar"], "fontes": fontes,
            "contrato": "PJ" if contrato == "PJ" else "CLT",  # com os dois, ou sem dizer, vale CLT
            "contrato_informado": bool(contrato),
            # A palavra do agente só pode baixar a confiança que as fontes permitem.
            "confianca": max(resposta["confianca"], teto, key=CONFIANCAS.index), "motivo": resposta.get("motivo") or ""}


def arredondar(valor, moeda, periodo):
    passo = PASSOS.get((moeda, periodo)) or PASSOS[periodo]
    return int(valor / passo + 0.5) * passo


def _meio(faixa):
    return (faixa["min"] + faixa["max"]) / 2


def sugerir(r, pessoa):
    """{"valor", "moeda", "periodo", "origem", "aviso"} de uma resposta conferida.

    pessoa: {"clt", "pj" (por mês, em reais), "exterior" (dólares por mês), "minimo_clt", "minimo_pj"}.
    """
    contrato = r["contrato"].lower()
    minimo = pessoa[f"minimo_{contrato}"]
    f, m = r["anuncio"], r["mercado"]
    if f:
        valor, em_reais = _meio(f), (f["moeda"], f["periodo"]) == ("BRL", "mês")
        if em_reais and f["max"] < minimo:
            return {"valor": None, "moeda": "BRL", "periodo": "mês", "origem": "anúncio",
                    "aviso": "a faixa do anúncio fica toda abaixo do seu mínimo"}
        valor = arredondar(max(valor, minimo) if em_reais else valor, f["moeda"], f["periodo"])
        return {"valor": valor, "moeda": f["moeda"], "periodo": f["periodo"], "origem": "anúncio", "aviso": ""}
    if r["lugar"] == "exterior":
        if m and r["confianca"] != "baixa":
            return {"valor": arredondar(_meio(m), m["moeda"], m["periodo"]), "moeda": m["moeda"],
                    "periodo": m["periodo"], "origem": "mercado", "aviso": ""}
        return {"valor": pessoa["exterior"], "moeda": "USD", "periodo": "mês", "origem": "padrão", "aviso": ""}
    if not m or r["confianca"] == "baixa":
        return {"valor": pessoa[contrato], "moeda": "BRL", "periodo": "mês", "origem": "padrão", "aviso": ""}
    valor = _meio(m)
    if contrato == "pj":  # as pesquisas são de CLT: usa a proporção que a pessoa já adotou
        valor *= pessoa["pj"] / pessoa["clt"]
    return {"valor": arredondar(max(valor, minimo), "BRL", "mês"), "moeda": "BRL", "periodo": "mês", "origem": "mercado",
            "aviso": "o meio do mercado fica abaixo do seu mínimo" if valor < minimo else ""}


def da_pessoa(raiz):
    """Os valores da pessoa, dos arquivos que já existem em perfil/."""
    s = ler(os.path.join(raiz, "perfil", "respostas_candidatura.json"))["salario"]
    minimos = {m["regime"]: m["valor"] for m in ler(os.path.join(raiz, "perfil", "criterios.json"))["remuneracao"]["minimos"]}
    return {"clt": s["clt_mensal_brl"], "pj": s["pj_mensal_brl"], "exterior": s["exterior_mensal_usd"],
            "minimo_clt": minimos["CLT"], "minimo_pj": minimos["PJ"]}


def escrever(valor, moeda, periodo, com_mes=False):
    if valor is None:
        return "sem sugestão"
    texto = f"{MOEDAS[moeda]} {valor:,.0f} {PERIODOS[periodo]}".replace(",", ".")
    if com_mes and periodo == "ano":  # formulários pedem dos dois jeitos
        texto += f" ({escrever(arredondar(valor / 12, moeda, 'mês'), moeda, 'mês')})"
    return texto


def linha(r, pessoa):
    """A pretensão pronta para o relatório do lote, com a origem e a confiança."""
    s, brasil = r["sugestao"], r["lugar"] == "brasil"
    texto = escrever(s["valor"], s["moeda"], s["periodo"], com_mes=True) + (f" ({r['contrato']})" if brasil else "")
    if brasil and not r["contrato_informado"] and s["origem"] != "anúncio":
        pj = sugerir({**r, "contrato": "PJ"}, pessoa)
        texto += f"; se for PJ, {escrever(pj['valor'], pj['moeda'], pj['periodo'])}"
    f = r["anuncio"] or r["mercado"]
    if s["origem"] == "padrão":
        texto += " · seu valor padrão, porque a pesquisa foi fraca"
    else:
        onde = "faixa do anúncio" if r["anuncio"] else "mercado CLT" if brasil else "mercado"
        nomes = sorted({x.get("nome") or urlsplit(x["url"]).hostname for x in r["fontes"] if x.get("metodo") and x.get("faixa")})
        minimo, maximo = (escrever(arredondar(f[c], f["moeda"], f["periodo"]), f["moeda"], f["periodo"]) for c in ("min", "max"))
        texto += (f" · {onde}: {minimo.removesuffix(' ' + PERIODOS[f['periodo']])} a {maximo}"
                  + (f" ({', '.join(nomes)})" if nomes and not r["anuncio"] else "") + f" · confiança {r['confianca']}")
    return texto + (f" · atenção: {s['aviso']}" if s["aviso"] else "")


def calcular(raiz, rodada):
    pasta = _pasta(raiz, rodada)
    try:
        casos = {c["n"]: c for c in (ler(os.path.join(pasta, "casos", nome)) for nome in sorted(os.listdir(os.path.join(pasta, "casos"))))}
        dadas = ler(os.path.join(pasta, "pesquisa.json"))
    except FileNotFoundError as exc:
        raise RodadaInvalida(f"falta arquivo na rodada {rodada}: {os.path.basename(exc.filename)}") from exc
    if not isinstance(dadas, list) or sorted(r.get("n") for r in dadas if isinstance(r, dict)) != sorted(casos):
        raise RodadaInvalida("pesquisa.json precisa de uma resposta por caso")
    pessoa = da_pessoa(raiz)
    resultado = []
    for r in sorted(dadas, key=lambda r: r["n"]):
        caso = casos[r["n"]]
        certa = conferir(caso, r)
        certa["sugestao"] = sugerir(certa, pessoa)
        resultado.append({**{c: caso[c] for c in ("n", "chave", "empresa", "cargo")}, **certa, "pretensao": linha(certa, pessoa)})
    gravar(os.path.join(pasta, "resultado.json"), resultado)
    return resultado


def main(argv=None, raiz=RAIZ):
    p = argparse.ArgumentParser(description="Sugere a pretensão salarial de cada vaga, sem enviar nada.")
    p.add_argument("acao", choices=("preparar", "calcular"))
    p.add_argument("--rodada", required=True)
    p.add_argument("--vagas", help="arquivo com {\"vagas\": [...]}, como os de perfil/lotes")
    p.add_argument("--so", nargs="+", metavar="CHAVE", help="só estas vagas do arquivo")
    args = p.parse_args(argv)
    try:
        if args.acao == "preparar":
            if not args.vagas:
                raise RodadaInvalida("diga o arquivo das vagas com --vagas")
            pasta, n = preparar(raiz, args.rodada, ler(args.vagas).get("vagas") or [], args.so)
            print(f"{n} casos em {pasta}")
            return 0
        resultado = calcular(raiz, args.rodada)
        informados = os.path.join(raiz, "perfil", "salarios", "informados.json")
        informados = ler(informados) if os.path.exists(informados) else {}
    except (RodadaInvalida, ValueError, KeyError, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    for r in resultado:
        antes = informados.get(r["chave"])
        print(f"{r['n']}. {r['cargo']} · {r['empresa']} · {r['chave']}\n   Pretensão: {r['pretensao']}\n   Motivo: {r['motivo']}")
        if antes:
            print(f"   Informado antes: {antes['valor']}" + (f" ({antes['desfecho']})" if antes.get("desfecho") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
