"""Mede o agente avaliador de vagas contra as decisões que a pessoa já tomou.

Uso:  python avaliacao_agente.py preparar --rodada piloto [--casos 12] [--grupo treino]
      python avaliacao_agente.py medir --rodada piloto
      python avaliacao_agente.py revisar --rodada amostra --respostas "1 aplicar, 2 descartar, 3 duvida"

"preparar" junta os anúncios guardados nos lotes (perfil/lotes) com a decisão da fila e grava em
perfil/agente/rodadas/RODADA/casos/ um arquivo por vaga, SEM a decisão. As decisões ficam em
perfil/agente/gabarito.json, que os agentes não podem abrir. Tudo fica fora do Git.

Os agentes (.claude/agents/) leem os casos e gravam na mesma rodada requisitos.json,
avaliacao.json e critica.json. "medir" compara a decisão final com o gabarito e com a força que o
app já dava, que é o número a superar.

"revisar" guarda em perfil/agente/revisao.json o que a pessoa responde ao rever uma vaga sem ver a
decisão antiga. A resposta revista vale sobre a da fila; "duvida" tira a vaga da medida. Só aceita respostas
depois que os agentes avaliaram a rodada: o Claude Code copia para cada agente as últimas mensagens da
pessoa, e uma resposta dada antes chegaria a ele.

O grupo de cada vaga é fixo: "treino" (1 em cada 3) serve para ajustar as instruções; "prova"
só deve ser usado no fim. Ajustar olhando a prova faria o agente parecer melhor do que é.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import sys

import fila

RAIZ = os.path.dirname(os.path.abspath(__file__))
APLICAR, DESCARTAR, DUVIDA = "aplicar", "descartar", "duvida"
# Só motivos sobre a vaga em si. Encerrada, duplicada e "Outro" não dizem se ela servia.
MOTIVOS = {"Requisito obrigatório que não atendo", "Escopo pouco aderente",
           "Local ou frequência presencial inviável", "Remuneração abaixo do mínimo"}
MINIMO_TEXTO = 600
CAMPOS = ("empresa", "cargo", "localidade", "modalidade", "descricao")


class RodadaInvalida(Exception):
    """Falta arquivo, caso ou decisão para medir."""


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def gravar(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)


def decisao(v):
    """O que a pessoa decidiu sobre a vaga, ou None se não serve de gabarito."""
    if v.get("status") in (fila.APLICADO, fila.REPROVADO):
        return APLICAR
    if v.get("status") == fila.DESCARTADO and v.get("motivo_descarte") in MOTIVOS:
        return DESCARTAR
    return None


def do_app(forca):
    """A força do app lida como decisão: alta e média -> aplicar."""
    return APLICAR if forca in ("alta", "média") else DESCARTAR


def _sorte(chave):
    return int(hashlib.sha256(chave.encode("utf-8")).hexdigest(), 16)


def grupo(chave):
    return "treino" if _sorte(chave) % 3 == 0 else "prova"


def casos_decididos(vagas, pasta_lotes):
    """{chave: caso} das vagas com texto guardado e decisão da pessoa."""
    casos = {}
    for caminho in sorted(glob.glob(os.path.join(pasta_lotes, "**", "*.json"), recursive=True)):
        lote = ler(caminho)
        for x in (lote.get("vagas") or [] if isinstance(lote, dict) else []):
            v = vagas.get(x.get("chave")) if isinstance(x, dict) else None
            if v and decisao(v) and len(x.get("descricao") or "") >= MINIMO_TEXTO:
                casos[x["chave"]] = {"caso": {c: x.get(c) for c in CAMPOS}, "decisao": decisao(v),
                                     "app": do_app(v.get("forca")), "motivo": v.get("motivo_descarte"),
                                     "observacao": v.get("observacao") or "", "link": v.get("link")}
    return casos


def escolher(casos, quantos, qual_grupo):
    """Metade de cada decisão, numa ordem fixa que não depende da decisão."""
    do_grupo = sorted((k for k in casos if grupo(k) == qual_grupo), key=_sorte)
    metade = quantos // 2
    escolhidos = [k for d in (APLICAR, DESCARTAR) for k in [k for k in do_grupo if casos[k]["decisao"] == d][:metade]]
    return sorted(escolhidos, key=_sorte)


def _pasta(raiz, rodada):
    if not re.fullmatch(r"[a-z0-9-]{1,40}", rodada):
        raise RodadaInvalida("o nome da rodada usa só letras minúsculas, números e hífen")
    return os.path.join(raiz, "perfil", "agente", "rodadas", rodada)


def preparar(raiz, rodada, quantos, qual_grupo):
    pasta = _pasta(raiz, rodada)
    if os.path.isdir(pasta):
        raise RodadaInvalida(f"a rodada {rodada} já existe; use outro nome")
    casos = casos_decididos(fila.carregar(os.path.join(raiz, "fila_status.json"))["vagas"],
                            os.path.join(raiz, "perfil", "lotes"))
    escolhidos = escolher(casos, quantos, qual_grupo)
    if not escolhidos:
        raise RodadaInvalida("nenhum caso com texto guardado e decisão")
    caminho_gabarito = os.path.join(raiz, "perfil", "agente", "gabarito.json")
    gabarito = ler(caminho_gabarito) if os.path.exists(caminho_gabarito) else {}
    gabarito[rodada] = {}
    for n, k in enumerate(escolhidos, 1):
        gravar(os.path.join(pasta, "casos", f"{n:02d}.json"), {"n": n, **casos[k]["caso"]})
        gabarito[rodada][str(n)] = {"chave": k, **{c: v for c, v in casos[k].items() if c != "caso"},
                                    "empresa": casos[k]["caso"]["empresa"], "cargo": casos[k]["caso"]["cargo"]}
    gravar(caminho_gabarito, gabarito)
    return pasta, len(escolhidos), len(casos)


def respostas(pasta):
    """{n: resposta} da última etapa que existe: a do crítico ou, sem ela, a do avaliador."""
    for nome in ("critica.json", "avaliacao.json"):
        caminho = os.path.join(pasta, nome)
        if os.path.exists(caminho):
            dados = ler(caminho)
            break
    else:
        raise RodadaInvalida("os agentes ainda não gravaram avaliacao.json")
    if not isinstance(dados, list) or not all(isinstance(r, dict) and r.get("decisao") in (APLICAR, DESCARTAR) for r in dados):
        raise RodadaInvalida(f"{nome}: cada caso precisa de 'decisao' igual a aplicar ou descartar")
    return {str(r.get("n")): r for r in dados}


def _gabarito(raiz, rodada):
    try:
        return ler(os.path.join(raiz, "perfil", "agente", "gabarito.json"))[rodada]
    except (OSError, KeyError) as exc:
        raise RodadaInvalida(f"rodada sem gabarito: {rodada}") from exc


def _revisao(raiz):
    caminho = os.path.join(raiz, "perfil", "agente", "revisao.json")
    return ler(caminho) if os.path.exists(caminho) else {}


def revisar(raiz, rodada, texto):
    """Guarda as respostas da pessoa e devolve [(caso, decisão antiga, resposta)] da rodada."""
    gabarito, novas = _gabarito(raiz, rodada), {}
    respostas(_pasta(raiz, rodada))  # sem a avaliação dos agentes, a resposta da pessoa vazaria para eles
    for parte in filter(None, (p.strip() for p in texto.split(","))):
        m = re.fullmatch(rf"(\d+)\s+({APLICAR}|{DESCARTAR}|{DUVIDA})", parte)
        if not m or m[1] not in gabarito or m[1] in novas:
            raise RodadaInvalida(f"resposta que não entendi: {parte!r}")
        novas[m[1]] = m[2]
    if not novas:
        raise RodadaInvalida("nenhuma resposta")
    gravar(os.path.join(raiz, "perfil", "agente", "revisao.json"),
           {**_revisao(raiz), **{gabarito[n]["chave"]: r for n, r in novas.items()}})
    return [({"n": int(n), **gabarito[n]}, gabarito[n]["decisao"], novas[n]) for n in sorted(novas, key=int)]


def medir(raiz, rodada):
    """{"total", "agente", "app", "por_decisao", "divergencias"} da rodada."""
    pasta, revisao = _pasta(raiz, rodada), _revisao(raiz)
    gabarito = {n: {**g, "decisao": revisao.get(g["chave"], g["decisao"])} for n, g in _gabarito(raiz, rodada).items()}
    dadas = respostas(pasta)
    if set(dadas) != set(gabarito):
        raise RodadaInvalida(f"casos sem resposta ou a mais: {sorted(set(dadas) ^ set(gabarito), key=str)}")
    gabarito = {n: g for n, g in gabarito.items() if g["decisao"] != DUVIDA}
    por = {d: {"casos": 0, "agente": 0, "app": 0} for d in (APLICAR, DESCARTAR)}
    divergencias = []
    for n, g in sorted(gabarito.items(), key=lambda i: int(i[0])):
        linha = por[g["decisao"]]
        linha["casos"] += 1
        linha["agente"] += dadas[n]["decisao"] == g["decisao"]
        linha["app"] += g["app"] == g["decisao"]
        if dadas[n]["decisao"] != g["decisao"]:
            divergencias.append({"n": int(n), "empresa": g["empresa"], "cargo": g["cargo"], "pessoa": g["decisao"],
                                 "motivo_da_pessoa": "revisto por ela" if g["chave"] in revisao else g["observacao"] or g["motivo"] or "",
                                 "agente": dadas[n]["decisao"], "motivo_do_agente": dadas[n].get("motivo") or "",
                                 "link": g["link"]})
    soma = {c: sum(p[c] for p in por.values()) for c in ("casos", "agente", "app")}
    return {"total": soma["casos"], "agente": soma["agente"], "app": soma["app"], "por_decisao": por,
            "divergencias": divergencias}


def main(argv=None, raiz=RAIZ):
    p = argparse.ArgumentParser(description="Mede o agente avaliador contra as decisões da pessoa.")
    p.add_argument("acao", choices=("preparar", "medir", "revisar"))
    p.add_argument("--rodada", required=True)
    p.add_argument("--casos", type=int, default=12)
    p.add_argument("--grupo", choices=("treino", "prova"), default="treino")
    p.add_argument("--respostas", default="")
    args = p.parse_args(argv)
    try:
        if args.acao == "preparar":
            pasta, n, total = preparar(raiz, args.rodada, args.casos, args.grupo)
            print(f"{n} casos ({args.grupo}) em {pasta}, de {total} com texto e decisão")
            return 0
        if args.acao == "revisar":
            feitas = revisar(raiz, args.rodada, args.respostas)
            print(f"{len(feitas)} respostas guardadas · iguais à decisão antiga: {sum(a == r for _, a, r in feitas)}")
            for c, antiga, r in feitas:
                if antiga != r:
                    print(f"- caso {c['n']}: {c['cargo']} · {c['empresa']}: antes {antiga}, agora {r}")
            return 0
        r = medir(raiz, args.rodada)
    except (RodadaInvalida, fila.FilaInvalida, ValueError, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    print(f"Concordou com a pessoa: agente {r['agente']} de {r['total']} · app {r['app']} de {r['total']}")
    for d, c in r["por_decisao"].items():
        print(f"  quando a pessoa decidiu {d} ({c['casos']}): agente {c['agente']} · app {c['app']}")
    for x in r["divergencias"]:
        print(f"- caso {x['n']}: {x['cargo']} · {x['empresa']}\n    pessoa: {x['pessoa']} ({x['motivo_da_pessoa'] or 'sem motivo anotado'})"
              f"\n    agente: {x['agente']} ({x['motivo_do_agente']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
