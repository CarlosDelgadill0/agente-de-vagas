"""Resumo diário (etapa 6): texto curto com até 5 vagas para preparar.

Só monta o texto a partir do que o app já calculou (vagas, avaliações de aderência,
vagas novas e situação de cada fonte). Não acessa a rede nem muda critérios.

Regras:
- Fonte que falhou ou respondeu vazia -> aviso de RESULTADO PARCIAL no topo; "nenhuma
  novidade" dessa fonte não quer dizer que não houve vaga nova.
- Fonte em primeira consulta -> aviso de que a referência está sendo criada.
- As 5 primeiras na ordem de preparo entram no resumo; as seções "novas" e "já vistas" só
  separam a exibição (uma nova mais fraca não tira uma já vista mais forte).
- O resumo é gravado num arquivo temporário e trocado de uma vez: se falhar, o arquivo
  anterior fica como estava.
- Vagas com "não" (vetadas) ficam fora da lista e só aparecem na contagem.
"""

import os

import novidades
from aderencia import FORA_DO_BRASIL, SIM

LIMITE = 5


def _data(iso, com_ano=True):
    """'2026-12-05T08:02:00-03:00' -> '05/12/2026 08:02'."""
    if not iso:
        return "?"
    ano, mes, dia = iso[:10].split("-")
    hora = iso[11:16]
    return f"{dia}/{mes}/{ano} {hora}" if com_ano else f"{dia}/{mes} {hora}"


def _curto(texto, limite):
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"


def _pendencia_curta(p):
    """Tira o trecho citado («…») e encurta: o detalhe completo está no CSV."""
    return _curto(p.split(": «")[0].split(" «")[0], 110)


def _problemas(relatorio, situacao):
    """[(empresa, descrição)] das fontes que falharam ou vieram vazias sem motivo."""
    saida = []
    for r in relatorio:
        s = situacao[r["token"]]
        if not r["ok"]:
            saida.append((r["empresa"], f"falhou ({r['erro']})"))
        elif s["tipo"] == novidades.VAZIA_SUSPEITA:
            saida.append((r["empresa"], f"respondeu com 0 vagas, mas tinha {s['vagas_na_referencia']}"))
    return saida


def _status_fonte(r, s):
    if not r["ok"]:
        return f"{r['empresa']} FALHOU"
    if s["tipo"] == novidades.VAZIA_SUSPEITA:
        return f"{r['empresa']} VAZIA (resposta ignorada)"
    if s["tipo"] == novidades.INICIAL:
        return f"{r['empresa']} OK (primeira consulta)"
    return f"{r['empresa']} OK (comparada com {_data(s['desde'], com_ano=False)})"


def _bloco_vaga(n, vaga, a):
    linhas = [f"{n}. {vaga['empresa']} | {' '.join(vaga['cargo'].split())} | força {a['forca']}",
              f"   {vaga['link']}"]
    motivos = [f"{s['dominio']} («{_curto(s['trecho'], 70)}»)" for s in a["sinais"][:2]]
    linhas.append("   Por que: " + ("; ".join(motivos) if motivos
                                    else "nenhum sinal encontrado (conferir a vaga)"))
    pend = [_pendencia_curta(p) for p in a["pendencias"]]
    linhas.append("   A confirmar: " + ("; ".join(pend) if pend else "nada"))
    return "\n".join(linhas)


def montar_resumo(vagas, avaliacoes, candidatas, chaves_novas, relatorio, situacao, agora,
                  caminho_csv, limite=LIMITE):
    """vagas/avaliacoes: listas paralelas; candidatas: [(vaga, aval)] na ordem de preparo
    (aderencia.ordenar); chaves_novas/situacao: novidades.comparar; relatorio: coletar."""
    def eh_nova(v):
        return (v["empresa"], str(v["id"])) in chaves_novas

    tipos = {situacao[r["token"]]["tipo"] for r in relatorio}
    alguma_comparada = novidades.COMPARADA in tipos
    # O top N sai da ordem de preparo; as seções só separam a exibição.
    topo = candidatas[:limite]
    sel_novas = [p for p in topo if eh_nova(p[0])]
    sel_vistas = [p for p in topo if not eh_nova(p[0])]
    novas_fora = sum(1 for p in candidatas[limite:] if eh_nova(p[0]))

    out = [f"# Vagas para preparar — {_data(agora)}", ""]

    problemas = _problemas(relatorio, situacao)
    if problemas:
        nomes = ", ".join(e for e, _ in problemas)
        out.append("⚠ RESULTADO PARCIAL: " + "; ".join(f"{e} {d}" for e, d in problemas) + ".")
        out.append(f"  As vagas de {nomes} podem estar faltando. \"Nenhuma novidade\" de {nomes} NÃO")
        out.append("  significa que não houve vaga nova; a referência anterior foi mantida.")
        out.append("")
    iniciais = [r["empresa"] for r in relatorio if situacao[r["token"]]["tipo"] == novidades.INICIAL]
    if iniciais:
        out.append(f"ℹ Primeira consulta de {', '.join(iniciais)}: referência criada; nada é marcado "
                   "como novo nesta execução.")
        out.append("")

    n = 0
    if alguma_comparada:
        out.append(f"## Novas desde a última consulta bem-sucedida ({len(sel_novas)})")
        out.append("")
        if not sel_novas and not novas_fora:
            msg = "Nenhuma vaga nova elegível desde a última consulta"
            out.append(msg + (" nas fontes que responderam." if problemas else "."))
            out.append("")
        for v, a in sel_novas:
            n += 1
            out += [_bloco_vaga(n, v, a), ""]
        if novas_fora:
            out.append(f"+ {novas_fora} vaga(s) nova(s) elegível(is) abaixo do top {limite} na ordem "
                       "de preparo (veja a coluna 'nova' no CSV).")
            out.append("")
        titulo = "Boas vagas já vistas" + (" ou de primeira consulta" if iniciais else "")
    else:
        titulo = "Vagas para preparar (referência inicial)" if iniciais else "Vagas para preparar"
    out.append(f"## {titulo} ({len(sel_vistas)})")
    out.append("")
    if not sel_vistas:
        out += ["Nenhuma.", ""]
    for v, a in sel_vistas:
        n += 1
        out += [_bloco_vaga(n, v, a), ""]

    # Rodapé: fontes e contagens (vetadas só como número e motivo)
    elegiveis = len(candidatas)
    vetadas = {}
    for a in avaliacoes:
        if a["vale"] != SIM:
            motivo = ("empresa bloqueada" if "bloqueada" in a["motivo_nao"]
                      else "salário abaixo do mínimo" if a["motivo_nao"].startswith("salário")
                      else FORA_DO_BRASIL if a["motivo_nao"].startswith(FORA_DO_BRASIL)
                      else a["motivo_nao"])
            vetadas[motivo] = vetadas.get(motivo, 0) + 1
    out.append("---")
    out.append("Fontes: " + " · ".join(_status_fonte(r, situacao[r["token"]]) for r in relatorio))
    out.append(f"Vagas de Produto: {len(vagas)} · elegíveis: {elegiveis} · no resumo: {n} · "
               f"fora do limite: {elegiveis - n}")
    if vetadas:
        detalhe = ", ".join(f"{q} {m}" for m, q in vetadas.items())
        out.append(f"Vetadas: {sum(vetadas.values())} ({detalhe}) — fora da lista")
    else:
        out.append("Vetadas: 0")
    out.append(f"CSV completo: {caminho_csv}")
    return "\n".join(out) + "\n"


def gravar_resumo(caminho, texto):
    """Grava num .tmp ao lado e troca de uma vez. Erros (OSError) sobem para quem chamou."""
    tmp = caminho + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(texto)
        os.replace(tmp, caminho)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
