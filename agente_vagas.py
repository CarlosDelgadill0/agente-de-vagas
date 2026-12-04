"""Agente de Vagas (protótipo): lê vagas públicas do Greenhouse e gera um CSV
com as vagas de Produto.

Uso:  python agente_vagas.py [--saida ARQUIVO.csv] [--somente-remoto]

API oficial de leitura (pública, sem credenciais):
  GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs
  https://docs.greenhouse.io/job-board
"""

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request

from regras import deduplicar, eh_remoto_explicito, eh_vaga_de_produto

# (nome exibido, board token no Greenhouse)
FONTES = [
    ("iFood", "ifoodcarreiras"),
    ("Wellhub", "gympass"),
]

URL_API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
COLUNAS = ["empresa", "id_vaga", "cargo", "localidade", "remoto_explicito", "link"]


def buscar_json(token, timeout=20):
    """Baixa a lista de vagas de um board. Lança exceção em qualquer falha."""
    req = urllib.request.Request(
        URL_API.format(token=token),
        headers={"User-Agent": "agente-vagas-prototipo/0.1", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def descrever_erro(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(exc, urllib.error.URLError):
        return f"rede: {exc.reason}"
    if isinstance(exc, json.JSONDecodeError):
        return "resposta não é JSON válido"
    return f"{type(exc).__name__}: {exc}"


def coletar(fontes, buscar=buscar_json):
    """Busca cada fonte de forma independente: a falha de uma não derruba as outras.

    Retorna (vagas, relatorio). Cada item do relatório descreve uma fonte:
    {empresa, token, ok, total, incompletas, erro}.
    """
    vagas, relatorio = [], []
    for empresa, token in fontes:
        item = {"empresa": empresa, "token": token, "ok": False,
                "total": 0, "incompletas": 0, "erro": None}
        try:
            dados = buscar(token)
            jobs = dados.get("jobs") if isinstance(dados, dict) else None
            if not isinstance(jobs, list):
                raise ValueError("resposta sem a lista 'jobs' (formato inesperado)")
        except Exception as exc:  # noqa: BLE001 - queremos reportar qualquer falha
            item["erro"] = descrever_erro(exc)
            relatorio.append(item)
            continue

        for job in jobs:
            id_vaga = job.get("id")
            titulo = (job.get("title") or "").strip()
            link = job.get("absolute_url")
            if not id_vaga or not titulo or not link:
                item["incompletas"] += 1  # contado e reportado, não escondido
                continue
            localidade = ((job.get("location") or {}).get("name") or "").strip()
            vagas.append({
                "empresa": empresa,
                "id": id_vaga,
                "cargo": titulo,
                "localidade": localidade,
                "link": link,
            })
        item["ok"] = True
        item["total"] = len(jobs)
        relatorio.append(item)
    return vagas, relatorio


def processar(vagas, somente_remoto=False):
    """Aplica filtro de Produto, filtro opcional de remoto e deduplicação."""
    produto = [v for v in vagas if eh_vaga_de_produto(v["cargo"])]
    if somente_remoto:
        produto = [v for v in produto if eh_remoto_explicito(v["localidade"])]
    return deduplicar(produto)


def escrever_csv(caminho, vagas):
    # utf-8-sig: o Excel no Windows abre os acentos corretamente.
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS)
        for v in vagas:
            w.writerow([
                v["empresa"], v["id"], v["cargo"], v["localidade"],
                "sim" if eh_remoto_explicito(v["localidade"]) else "não declarado",
                v["link"],
            ])


def imprimir_relatorio(relatorio, vagas_finais, duplicadas, caminho, out=None):
    # Resolve sys.stderr na hora da chamada (um padrão "out=sys.stderr" seria fixado
    # na importação do módulo e ignoraria redirecionamentos feitos depois).
    out = out or sys.stderr
    print("\n=== Relatório por fonte ===", file=out)
    for r in relatorio:
        if r["ok"]:
            extra = f", {r['incompletas']} ignoradas por dados incompletos" if r["incompletas"] else ""
            n = sum(1 for v in vagas_finais if v["empresa"] == r["empresa"])
            print(f"[OK]    {r['empresa']} ({r['token']}): {r['total']} vagas lidas, "
                  f"{n} de Produto no CSV{extra}", file=out)
        else:
            print(f"[FALHA] {r['empresa']} ({r['token']}): {r['erro']}", file=out)
    print(f"Duplicatas removidas (empresa+ID): {duplicadas}", file=out)
    print(f"CSV: {caminho} ({len(vagas_finais)} vagas)", file=out)
    falhas = [r for r in relatorio if not r["ok"]]
    if falhas:
        print(f"ATENÇÃO: {len(falhas)} de {len(relatorio)} fonte(s) falharam; "
              "o CSV está INCOMPLETO.", file=out)


def main(argv=None, buscar=buscar_json):
    p = argparse.ArgumentParser(description="Gera CSV de vagas de Produto (iFood, Wellhub) via Greenhouse.")
    p.add_argument("--saida", default="vagas_produto.csv", help="caminho do CSV (padrão: vagas_produto.csv)")
    p.add_argument("--somente-remoto", action="store_true",
                   help="manter só vagas cuja localidade diz explicitamente remoto/remote")
    args = p.parse_args(argv)

    vagas, relatorio = coletar(FONTES, buscar)
    finais, duplicadas = processar(vagas, args.somente_remoto)
    escrever_csv(args.saida, finais)
    imprimir_relatorio(relatorio, finais, duplicadas, args.saida)

    ok = sum(1 for r in relatorio if r["ok"])
    if ok == len(relatorio):
        return 0
    return 1 if ok else 2  # 1 = parcial, 2 = todas as fontes falharam


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
