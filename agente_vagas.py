"""Agente de Vagas (protótipo): lê vagas públicas do Greenhouse e gera um CSV
com as vagas de Produto.

Uso:  python agente_vagas.py [--saida ARQUIVO.csv] [--estado ARQUIVO.json] [--somente-remoto]

Saída: o CSV completo (coluna "nova" = sim/não), o relatório por fonte no stderr
e a lista de vagas novas de Produto no stdout.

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
from datetime import datetime

import novidades
from regras import deduplicar, eh_remoto_explicito, eh_vaga_de_produto

# (nome exibido, board token no Greenhouse)
FONTES = [
    ("iFood", "ifoodcarreiras"),
    ("Wellhub", "gympass"),
]

URL_API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
COLUNAS = ["nova", "empresa", "id_vaga", "cargo", "localidade", "remoto_explicito", "link"]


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


def eh_nova(vaga, chaves_novas):
    return (vaga["empresa"], str(vaga["id"])) in chaves_novas


def escrever_csv(caminho, vagas, chaves_novas=frozenset()):
    # utf-8-sig: o Excel no Windows abre os acentos corretamente.
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS)
        for v in vagas:
            w.writerow([
                "sim" if eh_nova(v, chaves_novas) else "não",
                v["empresa"], v["id"], v["cargo"], v["localidade"],
                "sim" if eh_remoto_explicito(v["localidade"]) else "não declarado",
                v["link"],
            ])


def _data(iso):
    return iso[:16].replace("T", " ") if iso else "?"


def descrever_situacao(s, novas_produto):
    if s["tipo"] == novidades.INICIAL:
        return (f"referência inicial salva ({s['vagas_na_referencia']} vagas); "
                "nada marcado como novo nesta primeira consulta")
    if s["tipo"] == novidades.COMPARADA:
        return (f"comparado com a consulta de {_data(s['desde'])}: "
                f"{s['novas_no_board']} vagas novas no board, {novas_produto} de Produto")
    if s["tipo"] == novidades.PRESERVADA:
        return f"referência anterior preservada (consulta de {_data(s['desde'])})"
    if s["tipo"] == novidades.VAZIA_SUSPEITA:
        return (f"referência anterior preservada (consulta de {_data(s['desde'])}, "
                f"{s['vagas_na_referencia']} vagas); resposta vazia ignorada")
    return "ainda sem referência; será criada na próxima consulta bem-sucedida"


def imprimir_relatorio(relatorio, vagas_finais, duplicadas, caminho, situacao,
                       chaves_novas, caminho_estado, out=None):
    # Resolve sys.stderr na hora da chamada (um padrão "out=sys.stderr" seria fixado
    # na importação do módulo e ignoraria redirecionamentos feitos depois).
    out = out or sys.stderr
    print("\n=== Relatório por fonte ===", file=out)
    for r in relatorio:
        da_fonte = [v for v in vagas_finais if v["empresa"] == r["empresa"]]
        novas_produto = sum(1 for v in da_fonte if eh_nova(v, chaves_novas))
        s = situacao[r["token"]]
        if s["tipo"] == novidades.VAZIA_SUSPEITA:
            print(f"[AVISO] {r['empresa']} ({r['token']}): respondeu com 0 vagas válidas, "
                  f"mas a última consulta válida tinha {s['vagas_na_referencia']}", file=out)
        elif r["ok"]:
            extra = f", {r['incompletas']} ignoradas por dados incompletos" if r["incompletas"] else ""
            print(f"[OK]    {r['empresa']} ({r['token']}): {r['total']} vagas lidas, "
                  f"{len(da_fonte)} de Produto no CSV{extra}", file=out)
        else:
            print(f"[FALHA] {r['empresa']} ({r['token']}): {r['erro']}", file=out)
        print(f"        {descrever_situacao(s, novas_produto)}", file=out)
    print(f"Duplicatas removidas (empresa+ID): {duplicadas}", file=out)
    print(f"CSV: {caminho} ({len(vagas_finais)} vagas)", file=out)
    print(f"Referência: {caminho_estado}", file=out)
    problemas = fontes_com_problema(relatorio, situacao)
    if problemas:
        print(f"ATENÇÃO: {len(problemas)} de {len(relatorio)} fonte(s) falharam ou vieram "
              "vazias; o CSV está INCOMPLETO.", file=out)


def fontes_com_problema(relatorio, situacao):
    """Fontes que falharam OU responderam vazias sem motivo aparente."""
    return [r for r in relatorio
            if not r["ok"] or situacao[r["token"]]["tipo"] == novidades.VAZIA_SUSPEITA]


def imprimir_novas(vagas_finais, situacao, chaves_novas, out=None):
    """Lista separada das vagas novas de Produto (no stdout, para poder redirecionar)."""
    out = out or sys.stdout
    novas = [v for v in vagas_finais if eh_nova(v, chaves_novas)]
    print(f"\n=== Vagas novas de Produto ({len(novas)}) ===", file=out)
    if not any(s["tipo"] == novidades.COMPARADA for s in situacao.values()):
        print("Nenhuma fonte tinha referência anterior: nada a comparar nesta execução.", file=out)
        return
    if not novas:
        print("Nenhuma vaga nova de Produto desde a última consulta.", file=out)
    for v in novas:
        print(f"- {v['empresa']} | {v['cargo']} | {v['localidade'] or 'sem localidade'}\n"
              f"  {v['link']}", file=out)


def agora_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def main(argv=None, buscar=buscar_json, agora=None):
    p = argparse.ArgumentParser(description="Gera CSV de vagas de Produto (iFood, Wellhub) via Greenhouse.")
    p.add_argument("--saida", default="vagas_produto.csv", help="caminho do CSV (padrão: vagas_produto.csv)")
    p.add_argument("--estado", default="estado_vagas.json",
                   help="arquivo de referência para detectar vagas novas (padrão: estado_vagas.json)")
    p.add_argument("--somente-remoto", action="store_true",
                   help="manter só vagas cuja localidade diz explicitamente remoto/remote")
    args = p.parse_args(argv)

    # Lê a referência ANTES da rede: se estiver corrompida, paramos sem tocar em nada.
    try:
        estado = novidades.carregar_estado(args.estado)
    except novidades.EstadoInvalido as exc:
        print(f"[ERRO] referência inválida: {exc}\n"
              "Nada foi alterado. Corrija ou renomeie o arquivo para recriar a referência.",
              file=sys.stderr)
        return 3

    vagas, relatorio = coletar(FONTES, buscar)
    chaves_novas, novo_estado, situacao = novidades.comparar(
        vagas, relatorio, estado, agora or agora_iso())
    finais, duplicadas = processar(vagas, args.somente_remoto)
    escrever_csv(args.saida, finais, chaves_novas)
    if novo_estado != estado:
        novidades.salvar_estado(args.estado, novo_estado)
    imprimir_relatorio(relatorio, finais, duplicadas, args.saida, situacao,
                       chaves_novas, args.estado)
    imprimir_novas(finais, situacao, chaves_novas)

    # Resposta vazia suspeita conta como problema, igual a uma falha.
    ok = len(relatorio) - len(fontes_com_problema(relatorio, situacao))
    if ok == len(relatorio):
        return 0
    return 1 if ok else 2  # 1 = parcial, 2 = todas com problema, 3 = referência inválida


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
