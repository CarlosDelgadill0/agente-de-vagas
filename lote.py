"""Lote do dia: atualiza a fila e separa as próximas vagas para candidatura.

Uso:  python lote.py [--tamanho 20] [--saida perfil/lotes]
      python lote.py --marcar CHAVE STATUS [--motivo M] [--observacao O]

O primeiro comando roda a mesma busca do botão "Atualizar vagas" e grava
perfil/lotes/AAAA-MM-DD.json (fora do Git) com as próximas vagas "A revisar": descrição,
requisitos, currículo indicado, a faixa salarial quando a fonte informa e, no Greenhouse, as
perguntas do formulário (API pública). A pretensão sugerida vem depois, com salario.py.
Antes, faz a cópia de segurança do dia, se ela estiver configurada (copia_seguranca.py).
Serve de material para a rotina diária escrever a recomendação. Nenhuma candidatura é
enviada, nenhum dado pessoal sai do computador e nenhum status muda.

O segundo comando grava um status decidido pela pessoa, com as mesmas regras da tela.
"""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import aderencia
import copia_seguranca
import curriculos
import equivalencia
import fila
import portais
import requisitos
import servidor
from conectores import html_para_texto

RAIZ = os.path.dirname(os.path.abspath(__file__))
TAMANHO = 20
LIMITE_DESCRICAO = 7000  # caracteres por vaga; o que passa disso é rodapé institucional
FORCAS = {"alta": 0, "média": 1, "a confirmar": 2, "baixa": 3}
CAMPOS = ("chave", "empresa", "cargo", "link", "localidade", "modalidade", "forca", "motivos",
          "pendencias", "eliminatorios", "situacao_rotulo", "primeira_vez")


def motivo_de_fora(v):
    """Por que a vaga não entra no lote, ou None. São as que pedem decisão da pessoa antes."""
    if v["situacao_busca"] == fila.AUSENTE:
        return "não apareceu na última busca"
    if v["situacao"] == equivalencia.EQUIVALENTE:
        return "equivalente a uma vaga já aplicada"
    if any(e["tipo"] == requisitos.AFIRMATIVA and e["nivel"] == requisitos.OBRIGATORIO
           for e in v.get("eliminatorios") or []):
        return "vaga afirmativa"
    return None


def separar(vagas, tamanho=TAMANHO):
    """(lote, fora, restantes): lote na ordem força > ordem de preparo da fila."""
    revisar = [v for v in vagas if v["status"] == fila.A_REVISAR]
    fora = [dict(v, motivo_fora=motivo_de_fora(v)) for v in revisar if motivo_de_fora(v)]
    boas = sorted((v for v in revisar if not motivo_de_fora(v)),
                  key=lambda v: FORCAS.get(v["forca"], len(FORCAS)))
    return boas[:tamanho], fora, max(0, len(boas) - tamanho)


def perguntas(v, fontes, abrir_url):
    """Perguntas do formulário (só o Greenhouse publica), ou None se não der para saber."""
    fonte = fontes.get(v["fonte"])
    if fonte is None or fonte.plataforma != "greenhouse":
        return None
    status, texto = abrir_url(f"https://boards-api.greenhouse.io/v1/boards/{fonte.slug}/jobs/{v['id']}?questions=true")
    try:
        lista = json.loads(texto)["questions"] if status == 200 else None
        return None if lista is None else [
            {"pergunta": " ".join(html_para_texto(q["label"]).split()), "obrigatoria": bool(q.get("required")),
             "opcoes": [o["label"] for f in q.get("fields") or [] for o in f.get("values") or []][:40]}
            for q in lista]
    except (ValueError, KeyError, TypeError):
        return None


def detalhar(v, fontes, descricoes, faixas, abrir_url):
    texto = descricoes.get(v["chave"]) or ""
    if not texto:  # InHire e SmartRecruiters não mandam a descrição na lista
        texto = portais.confirmar(v["link"], abrir_url)["descricao"]
    fonte = fontes.get(v["fonte"])
    return {**{c: v.get(c) for c in CAMPOS}, "plataforma": fonte.plataforma if fonte else "link",
            "curriculo": (v.get("curriculo") or {}).get("arquivo"), "faixa": faixas.get(v["chave"]),
            "perguntas": perguntas(v, fontes, abrir_url), "descricao": texto[:LIMITE_DESCRICAO]}


def montar(app, tamanho=TAMANHO):
    """Atualiza a fila e devolve o lote. Erro na busca -> RuntimeError (a fila não muda)."""
    erro = app.atualizar()
    if erro:
        raise RuntimeError(erro)
    lote, fora, restantes = separar(app.tela()["vagas"], tamanho)
    fontes = {f.chave: f for f in app.fontes}
    with ThreadPoolExecutor(max_workers=6) as ex:
        vagas = list(ex.map(lambda v: detalhar(v, fontes, app.descricoes, app.faixas, app.abrir_url), lote))
    b = app.fila["ultima_busca"]
    return {"gerado_em": app.relogio(),
            "busca": {k: b.get(k) for k in ("em", "novas", "fora_do_brasil", "sairam_da_fila")},
            "fontes_com_problema": [f"{p['empresa']}: {p['erro']}" for p in b["problemas"]],
            "contagens": fila.contagens(app.fila), "vagas": vagas, "restantes": restantes,
            "decidir_antes": [{"chave": v["chave"], "empresa": v["empresa"], "cargo": v["cargo"],
                               "link": v["link"], "motivo": v["motivo_fora"]} for v in fora]}


def gravar(pasta, lote):
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, lote["gerado_em"][:10] + ".json")
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(lote, f, ensure_ascii=False, indent=1)
    os.replace(caminho + ".tmp", caminho)
    return caminho


def main(argv=None, criar_app=servidor.App):
    p = argparse.ArgumentParser(description="Atualiza a fila e separa o lote do dia.")
    p.add_argument("--dados", default=RAIZ, help="pasta da fila (padrão: a pasta do projeto)")
    p.add_argument("--perfil", default=os.path.join(RAIZ, "perfil"))
    p.add_argument("--saida", help="pasta do lote (padrão: lotes, dentro do perfil)")
    p.add_argument("--tamanho", type=int, default=TAMANHO)
    p.add_argument("--marcar", nargs=2, metavar=("CHAVE", "STATUS"), help="grava um status, sem buscar")
    p.add_argument("--motivo", help="motivo do descarte")
    p.add_argument("--observacao", help="troca a observação (sem isto, a atual fica)")
    args = p.parse_args(argv)
    try:
        app = criar_app(args.dados, aderencia.carregar_criterios(os.path.join(args.perfil, "criterios.json")),
                        config_curriculos=curriculos.carregar(os.path.join(args.perfil, "curriculos.json")),
                        abrir_url=portais.abrir)
        if args.marcar:
            k, status = args.marcar
            atual = app.fila["vagas"].get(k) or {}
            app.marcar(k, status, (atual.get("observacao") or "") if args.observacao is None else args.observacao,
                       args.motivo)
            v = app.fila["vagas"][k]
            print(f"{v['status']}: {v['cargo']} · {v['empresa']}")
            return 0
        for aviso in copia_seguranca.diaria(args.dados, datetime.now()):  # antes de mexer na fila
            print(aviso)
        lote = montar(app, args.tamanho)
        caminho = gravar(args.saida or os.path.join(args.perfil, "lotes"), lote)
    except (aderencia.CriteriosInvalidos, curriculos.CurriculosInvalidos, fila.FilaInvalida,
            RuntimeError, ValueError, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    print(f"Lote: {caminho}\nVagas no lote: {len(lote['vagas'])} · ficam para depois: {lote['restantes']} · "
          f"decidir antes: {len(lote['decidir_antes'])}\nContagens: {lote['contagens']}")
    for f in lote["fontes_com_problema"]:
        print(f"Fonte com problema: {f}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
