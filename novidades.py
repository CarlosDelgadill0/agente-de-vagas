"""Vagas novas desde a última consulta bem-sucedida de cada fonte.

A referência fica num JSON (padrão: estado_vagas.json), por fonte:

    {"versao": 1,
     "fontes": {"ifoodcarreiras": {"empresa": "iFood",
                                   "consultado_em": "2026-12-04T10:00:00-03:00",
                                   "ids": ["8305897002", ...]}}}

Guardamos os IDs de TODAS as vagas lidas da fonte (não só as de Produto). Assim,
se o filtro de Produto mudar, uma vaga antiga não passa a aparecer como "nova".

Uma fonte que tinha vagas e de repente responde com zero NÃO atualiza a referência
(ver VAZIA_SUSPEITA): o relatório avisa e a última lista válida é preservada.
"""

import copy
import json
import os
import tempfile

VERSAO_ESTADO = 1

# Situação de cada fonte após a comparação
INICIAL = "inicial"            # 1ª consulta bem-sucedida: salva referência, nada é novo
COMPARADA = "comparada"        # comparada com a referência anterior
PRESERVADA = "preservada"      # fonte falhou: referência anterior mantida intacta
SEM_REFERENCIA = "sem_referencia"  # fonte falhou e ainda não havia referência
VAZIA_SUSPEITA = "vazia_suspeita"  # respondeu com 0 vagas, mas a referência tinha vagas:
                                   # provável instabilidade do board -> referência preservada


class EstadoInvalido(Exception):
    """O arquivo de referência existe, mas não está no formato esperado."""


def estado_vazio():
    return {"versao": VERSAO_ESTADO, "fontes": {}}


def carregar_estado(caminho):
    """Lê a referência. Arquivo ausente = estado vazio (primeira execução).

    Arquivo corrompido gera EstadoInvalido: melhor parar do que sobrescrever
    a referência e marcar tudo como novo (ou nada) sem avisar.
    """
    if not os.path.exists(caminho):
        return estado_vazio()
    try:
        # utf-8-sig aceita o BOM que o PowerShell 5.1 grava ao editar o arquivo à mão.
        with open(caminho, encoding="utf-8-sig") as f:
            estado = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        raise EstadoInvalido(f"não consegui ler {caminho}: {exc}") from exc
    fontes = estado.get("fontes") if isinstance(estado, dict) else None
    if not isinstance(fontes, dict) or not all(
        isinstance(r, dict) and isinstance(r.get("ids"), list) for r in fontes.values()
    ):
        raise EstadoInvalido(f"{caminho} não tem o formato esperado ('fontes' com listas de 'ids')")
    return estado


def salvar_estado(caminho, estado):
    """Grava de forma atômica: escreve num temporário e substitui o arquivo.

    Se o programa cair no meio, a referência anterior continua inteira.
    """
    pasta = os.path.dirname(os.path.abspath(caminho))
    fd, tmp = tempfile.mkstemp(prefix=".estado_", suffix=".tmp", dir=pasta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(estado, f, ensure_ascii=False, indent=2)
        os.replace(tmp, caminho)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def comparar(vagas, relatorio, estado, agora):
    """Compara as vagas lidas agora com a última consulta bem-sucedida de cada fonte.

    vagas:     todas as vagas lidas (antes do filtro de Produto), com "empresa" e "id".
    relatorio: um item por fonte, com "empresa", "token" e "ok" (ver agente_vagas.coletar).
    estado:    referência carregada por carregar_estado (não é modificada).
    agora:     texto ISO do horário desta consulta.

    Retorna (chaves_novas, novo_estado, situacao):
      chaves_novas: conjunto de (empresa, id_texto) que não existiam na referência.
      novo_estado:  referência atualizada só para as fontes que deram certo.
      situacao:     {token: {"tipo", "desde", "novas_no_board", "vagas_na_referencia"}}.
    """
    novo_estado = copy.deepcopy(estado)  # fontes que não rodaram/falharam ficam como estavam
    novo_estado["versao"] = VERSAO_ESTADO
    fontes = novo_estado.setdefault("fontes", {})
    chaves_novas = set()
    situacao = {}

    for item in relatorio:
        token, empresa = item["token"], item["empresa"]
        anterior = estado.get("fontes", {}).get(token)

        if not item["ok"]:
            situacao[token] = {
                "tipo": PRESERVADA if anterior else SEM_REFERENCIA,
                "desde": anterior["consultado_em"] if anterior else None,
                "novas_no_board": 0,
                "vagas_na_referencia": len(anterior["ids"]) if anterior else 0,
            }
            continue

        # Pela fonte: num agregador, cada vaga traz a sua empresa.
        da_fonte = [v for v in vagas
                    if (v["fonte"] == token if v.get("fonte") else v["empresa"] == empresa)]
        ids_atuais = {str(v["id"]) for v in da_fonte}

        # Zero vagas válidas numa fonte que tinha vagas: não confiamos. Se gravássemos
        # essa lista vazia, na volta ao normal TODAS as vagas antigas pareceriam novas.
        if not ids_atuais and anterior and anterior["ids"]:
            situacao[token] = {
                "tipo": VAZIA_SUSPEITA,
                "desde": anterior["consultado_em"],
                "novas_no_board": 0,
                "vagas_na_referencia": len(anterior["ids"]),
            }
            continue  # novo_estado já contém a referência anterior intacta

        if anterior is None:
            tipo, desde, novos = INICIAL, None, set()
        else:
            tipo, desde = COMPARADA, anterior.get("consultado_em")
            novos = ids_atuais - {str(i) for i in anterior["ids"]}
            chaves_novas.update((v["empresa"], str(v["id"])) for v in da_fonte if str(v["id"]) in novos)

        fontes[token] = {"empresa": empresa, "consultado_em": agora, "ids": sorted(ids_atuais)}
        situacao[token] = {
            "tipo": tipo,
            "desde": desde,
            "novas_no_board": len(novos),
            "vagas_na_referencia": len(ids_atuais),
        }

    return chaves_novas, novo_estado, situacao
