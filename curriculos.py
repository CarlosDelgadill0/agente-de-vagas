"""Recomendação de currículo por vaga (etiqueta "Usar currículo N" na tela).

As categorias vêm de um arquivo pessoal (perfil/curriculos.json, fora do Git; modelo
fictício em curriculos.exemplo.json). Regra determinística, só com o que a fila já guarda
(cargo e empresa), para valer igual em vagas da busca, do CSV e por link:

1. Palavras do CARGO, na ordem das categorias do arquivo: a primeira categoria com alguma
   palavra no cargo ganha (a ordem resolve casos como "Agentic Payments": pagamentos antes
   de IA, se o arquivo listar pagamentos primeiro).
2. Sem palavra no cargo: empresa listada numa categoria.
3. Sem nada: a categoria "padrao" do arquivo, marcada como sugestão fraca.

Nada é gravado na fila: a recomendação é calculada na hora de mostrar.
"""

import json
import os
import re
import unicodedata


class CurriculosInvalidos(Exception):
    pass


def _norm(texto):
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def _tem(palavra, texto):
    return re.search(r"(?<![a-z0-9])" + re.escape(_norm(palavra)) + r"(?![a-z0-9])", texto) is not None


def carregar(caminho):
    """Configuração validada, ou None se o arquivo não existe (a tela fica sem etiqueta)."""
    if not caminho or not os.path.exists(caminho):
        return None
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as exc:
        raise CurriculosInvalidos(str(exc)) from exc
    cats = cfg.get("categorias") if isinstance(cfg, dict) else None
    if not isinstance(cats, list) or not cats:
        raise CurriculosInvalidos("campo 'categorias' ausente ou vazio")
    ids = set()
    for c in cats:
        if not (isinstance(c, dict) and isinstance(c.get("id"), str) and isinstance(c.get("nome"), str)
                and all(isinstance(c.get(k, []), list) for k in ("palavras_cargo", "empresas"))):
            raise CurriculosInvalidos(f"categoria inválida: {c!r}")
        ids.add(c["id"])
    if cfg.get("padrao") not in ids:
        raise CurriculosInvalidos("'padrao' precisa ser o id de uma categoria")
    return cfg


def recomendar(vaga, cfg):
    """{"id", "nome", "arquivo", "por"} para a vaga, ou None sem configuração."""
    if not cfg:
        return None
    cargo = _norm(vaga.get("cargo"))
    empresa = _norm(vaga.get("empresa"))
    cats = cfg["categorias"]

    def saida(c, por):
        return {"id": c["id"], "nome": c["nome"], "arquivo": c.get("arquivo", ""), "por": por}

    for c in cats:
        achada = next((p for p in c.get("palavras_cargo", []) if _tem(p, cargo)), None)
        if achada:
            return saida(c, f"cargo: «{achada}»")
    for c in cats:
        if any(_norm(e) == empresa for e in c.get("empresas", [])):
            return saida(c, f"empresa: {vaga.get('empresa')}")
    padrao = next(c for c in cats if c["id"] == cfg["padrao"])
    return saida(padrao, "padrão (sem sinal no cargo nem na empresa)")
