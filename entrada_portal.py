"""Entrada de vagas achadas fora das fontes (ex.: busca na web): só as confirmadas no portal.

Uso:  python entrada_portal.py --links links.json [--dados PASTA]
                               [--criterios perfil/criterios.json] [--simular]

links.json: lista de {"link": "https://…", "empresa": "Nome"} (opcional: "observacao").

Cada link passa por portais.confirmar. Só entra na fila (como "A revisar", adicionada por
link) a vaga que a plataforma devolveu como ABERTA, com cargo e local do próprio portal.
Encerrada, fora da lista pública, portal sem rota pública (Amazon, Meta, Mercado Livre…) ou
falha: não entra e vai para o relatório com o motivo. Nenhum resultado não confirmado é
inserido. Empresa vetada nos critérios também não entra. Link já na fila: nada muda.
"""

import argparse
import json
import os
import sys

import aderencia
import fila
import portais


def processar(fila_atual, itens, criterios, agora, abrir_url=portais.abrir):
    """Devolve (nova_fila, resultados). resultados: [{link, empresa, resultado, motivo, chave}]."""
    nova, resultados = fila_atual, []
    for item in itens:
        link = (item.get("link") or "").strip() if isinstance(item, dict) else ""
        empresa = (item.get("empresa") or "").strip() if isinstance(item, dict) else ""
        res = {"link": link, "empresa": empresa, "chave": None, "cargo": ""}
        alvo = fila.normalizar_link(link)
        ja = next((k for k, e in nova["vagas"].items() if fila.normalizar_link(e.get("link")) == alvo), None)
        if not link or not empresa:
            res.update(resultado="ignorada", motivo="item sem link ou sem empresa")
        elif ja:
            res.update(resultado="ja_na_fila", motivo="o link já está na fila", chave=ja)
        else:
            conf = portais.confirmar(link, abrir_url)
            res["cargo"] = conf.get("cargo") or ""
            if conf["estado"] != portais.ABERTA:
                res.update(resultado="nao_inserida", motivo=f"{conf['estado']}: {conf['motivo']}")
            else:
                try:
                    nova, k, _ = fila.adicionar_manual(
                        nova, link, empresa, conf["cargo"], agora, criterios,
                        localidade=conf.get("localidade") or "",
                        observacao=item.get("observacao") or "", confirmacao=conf)
                    nova["vagas"][k]["origem"] = "portal"
                    res.update(resultado="inserida", motivo=conf["motivo"], chave=k)
                except ValueError as exc:
                    res.update(resultado="nao_inserida", motivo=str(exc))
        resultados.append(res)
    return nova, resultados


def texto_do_relatorio(resultados):
    ok = [r for r in resultados if r["resultado"] == "inserida"]
    linhas = [f"Links lidos: {len(resultados)} · inseridos (confirmados no portal): {len(ok)}"]
    for r in resultados:
        linhas.append(f"- [{r['resultado']}] {r['cargo'] or '?'} · {r['empresa'] or '?'}: "
                      f"{r['motivo']} ({r['link']})")
    return "\n".join(linhas)


def main(argv=None, relogio=None, abrir_url=portais.abrir):
    import agente_vagas
    raiz = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Insere na fila só vagas confirmadas no portal oficial.")
    p.add_argument("--links", required=True)
    p.add_argument("--dados", default=raiz)
    p.add_argument("--criterios", default=os.path.join(raiz, "perfil", "criterios.json"))
    p.add_argument("--simular", action="store_true", help="mostra o resultado sem gravar nada")
    args = p.parse_args(argv)
    try:
        criterios = aderencia.carregar_criterios(args.criterios)
    except aderencia.CriteriosInvalidos as exc:
        print(f"[ERRO] critérios inválidos: {exc}. Nada foi alterado.", file=sys.stderr)
        return 4
    caminho = os.path.join(args.dados, "fila_status.json")
    try:
        atual = fila.carregar(caminho)
        with open(args.links, encoding="utf-8-sig") as f:
            itens = json.load(f)
        if not isinstance(itens, list):
            raise ValueError("links.json deve ser uma lista")
    except (fila.FilaInvalida, OSError, ValueError) as exc:
        print(f"[ERRO] {exc}. Nada foi alterado.", file=sys.stderr)
        return 2
    atual = atual or fila.vazia()
    nova, resultados = processar(atual, itens, criterios, (relogio or agente_vagas.agora_iso)(), abrir_url)
    if not args.simular and nova is not atual:
        fila.salvar(caminho, nova)
    print(("[SIMULAÇÃO: nada foi gravado]\n" if args.simular else "") + texto_do_relatorio(resultados))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
