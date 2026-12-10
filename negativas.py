"""Negativas por e-mail: move para "Reprovado" a vaga "Aplicado" que recebeu a negativa.

Uso:  python negativas.py --emails negativas_entrada.json [--dados PASTA] [--simular]

Este módulo NÃO lê o e-mail: quem lê é a tarefa agendada do Claude (conector do Gmail),
que grava os e-mails candidatos em negativas_entrada.json (fora do Git). Aqui só há regras
locais e determinísticas:

1. É negativa? Só com uma frase clara de recusa (PT, EN, ES), como "decidimos avançar com
   outros candidatos" ou "decided to not further progress with your application". E-mails
   de confirmação ("if you're not selected…") não são negativa.
2. De qual vaga? Só vagas com status "Aplicado". A empresa precisa aparecer no remetente,
   no nome do remetente ou no assunto (no corpo só vale junto com o cargo). O cargo da vaga
   é comparado com o texto do e-mail.
3. Casamento claro (uma única vaga) -> "Reprovado", com a negativa anotada na observação.
   Qualquer dúvida -> nada muda; o e-mail vai para a lista "a decidir" do relatório.

Cada e-mail é processado uma vez só (negativas_estado.json guarda os IDs). A fila é gravada
do mesmo jeito que a tela grava (arquivo temporário + troca), e a tela aberta relê o
arquivo quando ele muda.
"""

import argparse
import json
import os
import re
import sys
import unicodedata

import fila

ARQUIVO_ESTADO = "negativas_estado.json"
ARQUIVO_RELATORIO = "negativas_relatorio.md"
LIMITE_TEXTO = 8000

MOVIDA, DUVIDA, SEM_VAGA, NAO_NEGATIVA = "movida", "duvida", "sem_vaga_aplicada", "nao_e_negativa"

# Frases de recusa, já sem acento e em minúsculas. Evite frases genéricas ("unfortunately",
# "not selected"): aparecem em e-mails de confirmação de candidatura.
FRASES_NEGATIVA = [
    # inglês
    "not to further progress", "to not further progress", "not further progress with",
    "not be progressing", "not progressing with your application", "will not be progressing",
    "move forward with other candidates", "moving forward with other candidates",
    "progress with other candidates", "proceed with other candidates",
    "pursue other candidates", "decided to pursue other", "go with other candidates",
    "not to move forward", "not be moving forward", "not moving forward with your",
    "decided not to proceed", "not to proceed with your", "unable to offer you",
    "have not been selected", "you were not selected", "position has been filled",
    "other candidates whose", "more closely match",
    # português
    "avancar com outros candidatos", "seguir com outros candidatos", "seguir com outro candidato",
    "seguiremos com outros", "seguir com outros perfis", "nao seguiremos com",
    "nao vamos seguir com", "nao vamos avancar", "nao seguir com a sua candidatura",
    "decidimos nao avancar", "nao avancaremos", "nao foi selecionad", "nao foi aprovad",
    "optamos por seguir com", "optamos por outro", "encerrar sua participacao",
    "encerrar a sua participacao", "perfil mais aderente", "outros candidatos com perfil",
    "nao dar continuidade", "nao daremos continuidade",
    # espanhol
    "avanzar con otros candidatos", "continuar con otros candidatos",
    "seguir con otros candidatos", "otros candidatos cuyo", "no continuaremos",
    "no avanzaremos", "no fue seleccionad", "no has sido seleccionad", "otros perfiles",
]

_PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "e", "em", "the", "of", "and", "for", "to",
                    "a", "o", "y", "la", "el", "en", "con", "with", "at", "in", "sr", "jr"}


def normalizar(texto):
    """Minúsculas, sem acentos, espaços simples."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.lower().split())


def frase_de_negativa(email):
    """A frase de recusa encontrada no assunto ou no texto, ou None."""
    texto = normalizar(f"{email.get('assunto', '')} {email.get('texto', '')}")
    for f in FRASES_NEGATIVA:
        if f in texto:
            return f
    return None


def _palavras(texto):
    return [p for p in re.findall(r"[a-z0-9]+", normalizar(texto)) if p not in _PALAVRAS_VAZIAS]


def _empresa_aparece(empresa, texto):
    """Nome da empresa como palavra(s) inteira(s) no texto normalizado."""
    nome = " ".join(_palavras(empresa)) or normalizar(empresa)
    if not nome:
        return False
    junto = nome.replace(" ", "")  # "Serasa Experian" no domínio vira "serasaexperian"
    padroes = [re.escape(nome).replace(r"\ ", r"[^a-z0-9]+"), re.escape(junto)]
    return any(re.search(r"(?<![a-z0-9])" + p + r"(?![a-z0-9])", texto) for p in padroes)


def _cobertura_do_cargo(cargo, texto):
    """Fração das palavras do cargo que aparecem no texto (palavras de 4+ letras podem vir
    coladas, ex.: "South Coneposition")."""
    palavras = _palavras(cargo)
    if not palavras:
        return 0.0
    achadas = 0
    for p in palavras:
        if len(p) >= 4:
            achadas += p in texto
        else:
            achadas += re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", texto) is not None
    return achadas / len(palavras)


def casar(fila_atual, email):
    """Devolve (resultado, chave_ou_None, candidatas).

    resultado: MOVIDA (casamento claro, chave preenchida), DUVIDA, SEM_VAGA ou NAO_NEGATIVA.
    candidatas: [(chave, cobertura)] das vagas "Aplicado" da empresa, para o relatório.
    """
    if not frase_de_negativa(email):
        return NAO_NEGATIVA, None, []
    cabecalho = normalizar(" ".join([email.get("de", ""), email.get("nome_remetente", ""),
                                      email.get("assunto", "")]).replace("@", " ").replace(".", " "))
    corpo = normalizar(email.get("texto", ""))
    tudo = cabecalho + " " + corpo
    aplicadas = [(k, v) for k, v in fila_atual["vagas"].items() if v.get("status") == fila.APLICADO]
    candidatas = []
    for k, v in aplicadas:
        no_cabecalho = _empresa_aparece(v.get("empresa", ""), cabecalho)
        no_corpo = _empresa_aparece(v.get("empresa", ""), corpo)
        if not (no_cabecalho or no_corpo):
            continue
        cobertura = _cobertura_do_cargo(v.get("cargo", ""), tudo)
        if not no_cabecalho and cobertura < 1.0:
            continue  # empresa só no corpo (ex.: "clara" numa frase) exige o cargo inteiro
        candidatas.append((k, cobertura))
    if not candidatas:
        return SEM_VAGA, None, []
    candidatas.sort(key=lambda c: -c[1])
    melhor = candidatas[0]
    segunda = candidatas[1][1] if len(candidatas) > 1 else None
    if len(candidatas) == 1 and melhor[1] >= 0.5:
        return MOVIDA, melhor[0], candidatas
    if melhor[1] >= 0.75 and (segunda is None or melhor[1] - segunda >= 0.25):
        return MOVIDA, melhor[0], candidatas
    return DUVIDA, None, candidatas


def _nota(email, frase):
    data = (email.get("data") or "")[:10]
    assunto = " ".join((email.get("assunto") or "").split())[:120]
    return f"Negativa por e-mail em {data}: «{assunto}» (trecho: «{frase}»)"


def processar(fila_atual, emails, estado, agora):
    """Aplica as negativas. Devolve (nova_fila, novo_estado, resultados).

    resultados: lista de dicts {id, data, de, assunto, resultado, chave, candidatas}, só dos
    e-mails ainda não processados. Nada é alterado em fila_atual nem em estado.
    """
    fila_nova = json.loads(json.dumps(fila_atual))
    estado = json.loads(json.dumps(estado or {"processados": {}}))
    resultados = []
    for email in sorted(emails, key=lambda e: e.get("data") or ""):
        mid = str(email.get("id") or "")
        if not mid or mid in estado["processados"]:
            continue
        email = dict(email, texto=(email.get("texto") or "")[:LIMITE_TEXTO])
        resultado, k, candidatas = casar(fila_nova, email)
        if resultado == MOVIDA:
            v = fila_nova["vagas"][k]
            nota = _nota(email, frase_de_negativa(email))
            obs = (v.get("observacao") or "").strip()
            obs = (obs + "\n" + nota if obs else nota)[-fila.LIMITE_OBSERVACAO:]
            fila_nova = fila.marcar(fila_nova, k, fila.REPROVADO, obs, agora)
        info = {"id": mid, "data": email.get("data"), "de": email.get("de"),
                "assunto": email.get("assunto"), "resultado": resultado, "chave": k,
                "candidatas": [c for c, _ in candidatas]}
        estado["processados"][mid] = {"data": email.get("data"), "resultado": resultado,
                                      "chave": k, "candidatas": info["candidatas"],
                                      "assunto": email.get("assunto"), "em": agora}
        resultados.append(info)
    return fila_nova, estado, resultados


def pendentes(fila_atual, estado):
    """E-mails em dúvida cujas vagas candidatas ainda estão como "Aplicado"."""
    saida = []
    for mid, r in (estado or {}).get("processados", {}).items():
        if r.get("resultado") != DUVIDA:
            continue
        vivas = [k for k in r.get("candidatas", [])
                 if fila_atual["vagas"].get(k, {}).get("status") == fila.APLICADO]
        if vivas:
            saida.append(dict(r, id=mid, candidatas=vivas))
    return saida


def _descrever(fila_atual, k):
    v = fila_atual["vagas"].get(k, {})
    return f"{v.get('cargo', '?')} · {v.get('empresa', '?')} ({k})"


def relatorio(fila_atual, resultados, duvidas, agora):
    linhas = [f"# Negativas por e-mail ({agora[:16].replace('T', ' ')})", ""]
    movidas = [r for r in resultados if r["resultado"] == MOVIDA]
    sem = [r for r in resultados if r["resultado"] == SEM_VAGA]
    linhas.append(f"- E-mails novos lidos: {len(resultados)}")
    linhas.append(f"- Movidas para Reprovado: {len(movidas)}")
    for r in movidas:
        linhas.append(f"  - {_descrever(fila_atual, r['chave'])} ← «{r['assunto']}»")
    linhas.append(f"- Negativas sem vaga \"Aplicado\" correspondente na fila: {len(sem)}")
    for r in sem:
        linhas.append(f"  - «{r['assunto']}» ({r['de']}, {(r['data'] or '')[:10]})")
    linhas.append(f"- A decidir (casamento com dúvida; nada foi mudado): {len(duvidas)}")
    for r in duvidas:
        linhas.append(f"  - «{r['assunto']}» ({(r['data'] or '')[:10]}): " +
                      "; ".join(_descrever(fila_atual, k) for k in r["candidatas"]))
    return "\n".join(linhas) + "\n"


def _carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8-sig") as f:
        return json.load(f)


def main(argv=None, relogio=None):
    import agente_vagas  # só aqui: o módulo de regras não depende do motor
    p = argparse.ArgumentParser(description="Move para Reprovado as vagas com negativa por e-mail.")
    p.add_argument("--emails", required=True, help="JSON com a lista de e-mails candidatos")
    p.add_argument("--dados", default=os.path.dirname(os.path.abspath(__file__)),
                   help="pasta da fila (padrão: a pasta do projeto)")
    p.add_argument("--simular", action="store_true", help="mostra o resultado sem gravar nada")
    args = p.parse_args(argv)
    agora = (relogio or agente_vagas.agora_iso)()
    caminho_fila = os.path.join(args.dados, "fila_status.json")
    caminho_estado = os.path.join(args.dados, ARQUIVO_ESTADO)
    try:
        atual = fila.carregar(caminho_fila)
    except fila.FilaInvalida as exc:
        print(f"[ERRO] fila ilegível ({exc}). Nada foi alterado.", file=sys.stderr)
        return 6
    if atual is None:
        print("[ERRO] fila_status.json não existe. Abra a tela uma vez antes.", file=sys.stderr)
        return 6
    try:
        emails = _carregar_json(args.emails, None)
        estado = _carregar_json(caminho_estado, {"processados": {}})
        if not isinstance(emails, list) or not isinstance(estado.get("processados"), dict):
            raise ValueError("formato inesperado")
    except (OSError, ValueError, AttributeError) as exc:
        print(f"[ERRO] não consegui ler os e-mails ou o estado ({exc}). Nada foi alterado.",
              file=sys.stderr)
        return 2
    nova, novo_estado, resultados = processar(atual, emails, estado, agora)
    texto = relatorio(nova, resultados, pendentes(nova, novo_estado), agora)
    if not args.simular:
        fila.salvar(caminho_fila, nova)  # a fila primeiro: se falhar, o estado não avança
        fila.salvar(caminho_estado, novo_estado)
        with open(os.path.join(args.dados, ARQUIVO_RELATORIO), "w", encoding="utf-8") as f:
            f.write(texto)
    print(("[SIMULAÇÃO: nada foi gravado]\n" if args.simular else "") + texto)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
