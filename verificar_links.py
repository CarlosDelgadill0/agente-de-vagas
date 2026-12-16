"""Confere no portal oficial as vagas que sumiram da busca e guarda a disponibilidade.

Uso:  python verificar_links.py [--dados PASTA] [--simular] [--limite 40]

A tela também roda esta verificação depois de cada "Atualizar vagas".

Quem é verificado: vagas "A revisar", "Em espera", "Aplicado" ou "Reprovado" que NÃO
apareceram na última busca (a fonte respondeu e a vaga sumiu da lista) ou que foram
adicionadas por link. Vaga que apareceu na busca está aberta.

Cada vaga verificada ganha a disponibilidade "Aberta", "Encerrada" ou "A confirmar".
Só a API oficial da plataforma encerra (404/410 ou vaga inativa, portais.py). Link quebrado
de outro site, falha de rede, 403, 5xx, portal sem rota pública ou vaga fora da lista
pública: "A confirmar", e o status não muda.
Encerrada "A revisar"/"Em espera" vai para "Descartado" (motivo "Vaga encerrada ou link
indisponível"). Encerrada "Aplicado"/"Reprovado" guarda o status: nunca vira "Descartado".
"""

import argparse
import os
import sys

import fila
import portais

LIMITE_POR_RODADA = 40


VERIFICAVEIS = (*fila.ENCERRAVEIS, fila.APLICADO, fila.REPROVADO)


def candidatas(fila_atual):
    return [k for k, e in fila_atual["vagas"].items()
            if e.get("status") in VERIFICAVEIS and not e.get("vetada")
            and e.get("situacao_busca") in (fila.AUSENTE, fila.MANUAL)
            and (e.get("link") or "").startswith("https://")]


def verificar(fila_atual, agora, abrir_url=portais.abrir, limite=LIMITE_POR_RODADA):
    """Devolve (nova_fila, resultados). resultados: [{chave, cargo, empresa, status, estado,
    disponibilidade, motivo, fechada}]; fechada = foi para "Descartado". Nada muda em fila_atual."""
    nova, resultados = fila_atual, []
    for k in candidatas(fila_atual)[:limite]:
        e = fila_atual["vagas"][k]
        r = portais.confirmar(e["link"], abrir_url)
        disp = portais.disponibilidade(r["estado"])
        if disp == portais.DISP_ENCERRADA:
            nova = fila.encerrar(nova, k, r["motivo"], agora)
        else:
            nova = fila.registrar_disponibilidade(nova, k, disp, r["motivo"], agora)
        resultados.append({"chave": k, "cargo": e.get("cargo"), "empresa": e.get("empresa"),
                           "status": e.get("status"), "estado": r["estado"], "disponibilidade": disp,
                           "motivo": r["motivo"],
                           "fechada": nova["vagas"][k]["status"] != e.get("status")})
    return nova, resultados


def texto_do_relatorio(resultados):
    enc = [r for r in resultados if r["disponibilidade"] == portais.DISP_ENCERRADA]
    conf = [r for r in resultados if r["disponibilidade"] == portais.DISP_A_CONFIRMAR]
    linhas = [f"Links verificados: {len(resultados)} · encerradas no portal oficial: {len(enc)} "
              f"(movidas para Descartado: {sum(r['fechada'] for r in resultados)}) · a confirmar: {len(conf)}"]
    for r in resultados:
        extra = " (status mantido)" if r["disponibilidade"] == portais.DISP_ENCERRADA and not r["fechada"] else ""
        linhas.append(f"- [{r['disponibilidade']}] {r['cargo']} · {r['empresa']} ({r['status']}){extra}: {r['motivo']}")
    return "\n".join(linhas)


def main(argv=None, relogio=None, abrir_url=portais.abrir):
    import agente_vagas  # só aqui: as regras não dependem do motor
    p = argparse.ArgumentParser(description="Confere no portal oficial as vagas que sumiram da busca.")
    p.add_argument("--dados", default=os.path.dirname(os.path.abspath(__file__)))
    p.add_argument("--simular", action="store_true", help="mostra o resultado sem gravar nada")
    p.add_argument("--limite", type=int, default=LIMITE_POR_RODADA)
    args = p.parse_args(argv)
    caminho = os.path.join(args.dados, "fila_status.json")
    try:
        atual = fila.carregar(caminho)
    except fila.FilaInvalida as exc:
        print(f"[ERRO] fila ilegível ({exc}). Nada foi alterado.", file=sys.stderr)
        return 6
    if atual is None:
        print("[ERRO] fila_status.json não existe.", file=sys.stderr)
        return 6
    nova, resultados = verificar(atual, (relogio or agente_vagas.agora_iso)(), abrir_url, args.limite)
    if not args.simular and resultados:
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
