"""Negativas por e-mail: move para "Reprovado" a vaga "Aplicado" que recebeu a negativa.

Uso:  python negativas.py --emails negativas_entrada.json [--dados PASTA] [--simular]
      python negativas.py --confirmar <id do e-mail>[=<chave da vaga>],... [--simular]

Este módulo NÃO lê o e-mail: quem lê é a tarefa agendada do Claude (conector do Gmail),
que grava os e-mails candidatos em negativas_entrada.json (fora do Git). Aqui só há regras
locais e determinísticas:

1. É negativa? Só com uma frase clara de recusa (PT, EN, ES), como "decidimos avançar com
   outros candidatos" ou "decided to not further progress with your application". E-mails
   de confirmação ("if you're not selected…") não são negativa.
2. De qual vaga? Só vagas com status "Aplicado". A empresa precisa aparecer no remetente,
   no nome do remetente ou no assunto; na InHire, vale o nome curto do remetente
   (<empresa>@ses-mail.inhire.app), que é o do link da vaga (no corpo só vale junto com o cargo; sem o cargo, a
   vaga vai para "a decidir"). O cargo da vaga
   é comparado com o texto do e-mail.
3. Casamento claro (uma única vaga) -> "Reprovado", com a negativa anotada na observação.
   Qualquer dúvida -> nada muda; o e-mail vai para a lista "a decidir" do relatório.
   Se a negativa é de uma vaga já marcada à mão como "Reprovado", só fica registrado.

Confirmações de candidatura ("Recebemos sua candidatura… (ID: 90000111)", "Thanks for
applying") têm prioridade menor que a negativa e NUNCA gravam nada sozinhas:
4. Vaga da fila "A revisar", "Em espera" ou "Descartado" -> sugestão no relatório. Forte
   quando o ID (no campo id ou no link) ou o link da vaga está no e-mail; fraca ("possível
   candidatura") quando só o cargo casa. Já "Aplicado" ou "Reprovado" -> nada.
5. Sem vaga na fila -> sugestão de candidatura externa (empresa, cargo, ID, data).
6. Só --confirmar grava: a vaga da fila vai para "Aplicado" com a confirmação anotada; a
   externa entra em negativas_estado.json. Uma negativa sem vaga na fila é registrada como
   externa "reprovada". A tela usa esse registro para a situação e a vaga equivalente.

Cada e-mail é processado uma vez só (negativas_estado.json guarda os IDs). Exceção: um
e-mail que antes não parecia negativa volta a ser lido se reaparecer e uma frase nova o
reconhecer. A cada execução, uma negativa já aplicada que sumiu da fila (vaga de volta a
"Aplicado" com marcação anterior à negativa, ex.: tela antiga gravou por cima) é refeita. A fila é gravada
do mesmo jeito que a tela grava (arquivo temporário + troca), e a tela aberta relê o
arquivo quando ele muda.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime

import fila

ARQUIVO_ESTADO = "negativas_estado.json"
ARQUIVO_RELATORIO = "negativas_relatorio.md"
LIMITE_TEXTO = 8000

MOVIDA, DUVIDA, SEM_VAGA, NAO_NEGATIVA = "movida", "duvida", "sem_vaga_aplicada", "nao_e_negativa"
# Negativa de uma vaga que a pessoa já tinha marcado como Reprovado: nada muda.
JA_REPROVADA = "ja_reprovada"
# Confirmações de candidatura. Uma confirmação NUNCA grava nada sozinha: vira sugestão
# (SUGERIR para vaga da fila, EXTERNA para candidatura fora da fila) e só é gravada quando a
# pessoa confirma (confirmar / --confirmar), quando passa a CONFIRMADA.
CONFIRMADA, JA_APLICADA, SUGERIR, EXTERNA = (
    "confirmada_pelo_usuario", "ja_aplicada", "sugerir_aplicado", "candidatura_externa")
# Base da sugestão: o ID da vaga, o link da vaga no e-mail, ou só o cargo (mais fraca).
POR_ID, POR_LINK, POR_CARGO = "id", "link", "cargo"
OUTRO = "outro"  # nem negativa nem confirmação

# Frases de confirmação (sem acento, minúsculas). Só valem se não houver frase de negativa.
FRASES_CONFIRMACAO = [
    "recebemos sua candidatura", "recebemos a sua candidatura", "identificamos sua candidatura",
    "agradecemos por voce se candidatar", "obrigado por se candidatar", "obrigada por se candidatar",
    "sua candidatura foi recebida", "sua candidatura foi enviada", "candidatura enviada com sucesso",
    "candidatura realizada com sucesso", "candidatura recebida",
    "thank you for applying", "thanks for applying", "thank you for your interest in joining",
    "we have received your application", "we've received your application",
    "we received your application", "received your application", "your application has been received",
    "your application has been submitted", "application was successfully submitted",
    "hemos recibido tu postulacion", "recibimos tu postulacion", "gracias por postularte",
    "gracias por tu postulacion",
]
_RE_ID = re.compile(
    r"\(\s*(?:job\s*)?id\s*[:#]?\s*([A-Za-z0-9_-]{3,40})\s*\)"
    r"|\b(?:job id|id da vaga|vaga id|requisition id|req id|codigo da vaga|código da vaga)\s*[:#]?\s*"
    r"([A-Za-z0-9_-]{3,40})", re.IGNORECASE)
_RE_CARGO = re.compile(
    r"(?:para o cargo de|para a vaga de|para a posi[çc][ãa]o de|ao cargo de|[àa] vaga de|"
    r"for the position of|for the role of|for the position|for the role|application for|"
    r"applying for|para el puesto de|para la posici[óo]n de|para la vacante de)\s*:?\s*"
    r"(?:the\s+)?(?:(?:position|role|job)\s+(?:of\s+)?)?"
    r"(?P<c>[^\n(]{3,150}?)"
    r"(?=\s*\((?:job\s*)?id|\s+(?:na|no|at|en|em)\s+\S+?\s*(?:[.!,]|$)|\s*[!\n]|\.\s|\.?\s*$)",
    re.IGNORECASE | re.MULTILINE)
_RE_EMPRESA_ASSUNTO = re.compile(r"\b(?:na|no|at|to|en|em|with)\s+(?:a\s+|o\s+)?"
                                 r"(?P<e>[A-Za-z0-9][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,3})\s*(?:[.!]?\s*$|:)")
_GENERICOS_REMETENTE = {
    "mail", "email", "e", "noreply", "no", "reply", "notifications", "notification", "greenhouse",
    "lever", "gupy", "ashbyhq", "ashby", "smartrecruiters", "myworkday", "workday", "mailer",
    "digai", "inhire", "icims", "jobvite", "talent", "careers", "carreiras", "jobs", "job", "com",
    "br", "io", "net", "org", "co", "app", "hire", "hiring", "recruiting", "recrutamento",
    "bamboohr", "teamtailor", "successfactors", "taleo", "pinpointhq", "team", "time", "rh", "hr",
    "people", "via", "do", "de", "the", "messages", "updates", "candidates", "us", "eu"}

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
    # com "unfortunately, your": "if your qualifications are not a match" é só condicional
    "unfortunately, your qualifications are not a match",
    # português
    "avancar com outros candidatos", "seguir com outros candidatos", "seguir com outro candidato",
    "seguiremos com outros", "seguir com outros perfis", "nao seguiremos com",
    "nao vamos seguir com", "nao iremos seguir com", "nao vamos avancar",
    "nao iremos avancar com", "nao iremos prosseguir com", "nao seguir com a sua candidatura",
    "decidimos nao avancar", "nao avancaremos", "nao foi selecionad", "nao foi aprovad",
    "optamos por seguir com", "optamos por outro", "encerrar sua participacao",
    "encerrar a sua participacao", "perfil mais aderente", "outros candidatos com perfil",
    "nao dar continuidade", "nao daremos continuidade",
    "seguimos com outros candidatos", "seguimos com outras pessoas", "seguimos com outro perfil",
    "seguimos com outros perfis", "nao dar seguimento", "nao daremos seguimento",
    "nao seguir com a sua participacao", "nao seguir com sua participacao",
    "nao seguir com a sua candidatura", "nao seguir com sua candidatura",
    "optamos por perfis", "outros candidatos cujas", "perfis mais aderentes",
    "voce nao seguira para a proxima etapa", "seguir adiante com outros perfis",
    "seguir adiante com outros candidatos", "decidimos nao prosseguir com",
    # espanhol
    "avanzar con otros candidatos", "continuar con otros candidatos",
    "seguir con otros candidatos", "otros candidatos cuyo", "no continuaremos",
    "no avanzaremos", "no fue seleccionad", "no has sido seleccionad", "otros perfiles",
]

# Recusa pelo salário: "sua pretensão salarial está um pouco desalinhada", "a faixa salarial
# que buscamos não está alinhada à sua expectativa", "a expectativa salarial apresenta uma
# divergência significativa". Só no presente ou passado: "caso esteja desalinhada" é condicional
# e aparece em confirmação.
_RE_SALARIO_FORA = re.compile(
    r"\b(?:faixa|pretensao|pretensoes|expectativa|expectativas) salaria(?:l|is)\b[^.!?]{0,120}?"
    r"\b(?:(?:esta|estao|ficou|ficaram) (?:\w+ ){0,3}desalinhad\w*"
    r"|nao (?:esta|estao|ficou|ficaram) (?:\w+ ){0,2}alinhad\w*"
    r"|(?<!nao )(?:apresenta|apresentam|apresentou|apresentaram) (?:\w+ ){0,3}divergencia\w*)")
_RE_CONDICIONAL = re.compile(r"\b(?:se|caso|quando)\s+(?:\w+\s+){0,2}$")

# Na InHire, o remetente é <empresa>@ses-mail.inhire.app, com o mesmo nome curto do link da vaga.
_RE_REMETENTE_INHIRE = re.compile(r"([a-z0-9-]+)@(?:[a-z0-9-]+\.)*inhire\.app\b")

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
    for m in _RE_SALARIO_FORA.finditer(texto):
        if not _RE_CONDICIONAL.search(texto[:m.start()]):
            return m.group(0)
    return None


def frase_de_confirmacao(email):
    """A frase de confirmação de candidatura no assunto ou no texto, ou None."""
    texto = normalizar(f"{email.get('assunto', '')} {email.get('texto', '')}")
    return next((f for f in FRASES_CONFIRMACAO if f in texto), None)


def extrair_id(email):
    """ID da vaga citado no e-mail, ex.: "(ID: 90000111)". None se não houver."""
    m = _RE_ID.search(f"{email.get('assunto', '')}\n{email.get('texto', '')}")
    return (m.group(1) or m.group(2)) if m else None


def extrair_cargo(email):
    """Cargo citado ("para o cargo de X (ID: N)", "for the position of X"), ou ""."""
    for campo in ("texto", "assunto"):
        m = _RE_CARGO.search(email.get(campo) or "")
        if m:
            return " ".join(m.group("c").split()).strip(" -:,.")
    return ""


def extrair_empresa(email):
    """Empresa: fim do assunto ("… na Amazon."), nome do remetente ou domínio do e-mail."""
    m = _RE_EMPRESA_ASSUNTO.search((email.get("assunto") or "").strip())
    if m:
        return m.group("e").strip(" .")
    nome = [p for p in re.findall(r"[A-Za-zÀ-ÿ0-9&]+", email.get("nome_remetente") or "")
            if normalizar(p) not in _GENERICOS_REMETENTE]
    if nome:
        return " ".join(nome)
    if _empresa_inhire(email):
        return _empresa_inhire(email).capitalize()
    dominio = (email.get("de") or "").rpartition("@")[2].lower()
    partes = [p for p in re.split(r"[.\-]", dominio) if p and p not in _GENERICOS_REMETENTE]
    return partes[0].capitalize() if partes else ""


def _empresa_inhire(email):
    """Nome curto da empresa no remetente da InHire ("gama@ses-mail.inhire.app" -> "gama"), ou ""."""
    m = _RE_REMETENTE_INHIRE.search((email.get("de") or "").lower())
    nome = m.group(1) if m else ""
    return "" if nome.replace("-", "") in _GENERICOS_REMETENTE else nome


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


def _empresa_no_cabecalho(k, v, email, cabecalho):
    """A empresa da vaga no remetente ou no assunto. Na InHire, basta o nome curto do remetente
    ser o do link da vaga: "XYZ" na fila pode escrever como "grupoxyz"."""
    curto = _empresa_inhire(email)
    if curto and (k.startswith(f"inhire:{curto}:")
                  or f"//{curto}.inhire.app/" in (v.get("link") or "").lower()):
        return True
    return _empresa_aparece(v.get("empresa", ""), cabecalho)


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


def _cabecalho_e_corpo(email):
    """(remetente, nome e assunto; texto), normalizados para procurar a empresa e o cargo."""
    de, corpo = email.get("de", ""), normalizar(email.get("texto", ""))
    curto = _empresa_inhire(email)
    if curto:  # "inhire.app" no endereço e nos links é o sistema, não a empresa InHire
        de, corpo = curto, corpo.replace("inhire.app", " ")
    cabecalho = " ".join([de, email.get("nome_remetente", ""), email.get("assunto", "")])
    return normalizar(cabecalho.replace("@", " ").replace(".", " ")), corpo


def _vagas_da_empresa(fila_atual, email, status):
    """Vagas com esse status cuja empresa aparece no e-mail, da maior para a menor cobertura
    do cargo. Devolve (candidatas, so_no_corpo), cada uma como [(chave, cobertura)]."""
    cabecalho, corpo = _cabecalho_e_corpo(email)
    tudo = cabecalho + " " + corpo
    candidatas, so_no_corpo = [], []
    for k, v in fila_atual["vagas"].items():
        if v.get("status") != status:
            continue
        no_cabecalho = _empresa_no_cabecalho(k, v, email, cabecalho)
        no_corpo = _empresa_aparece(v.get("empresa", ""), corpo)
        if not (no_cabecalho or no_corpo):
            continue
        cobertura = _cobertura_do_cargo(v.get("cargo", ""), tudo)
        if not no_cabecalho and cobertura < 1.0:
            # Empresa só no corpo (ex.: "clara" numa frase) não basta para mover, mas a vaga
            # pode ser essa (cargo digitado de outro jeito): fica "a decidir", nada muda.
            so_no_corpo.append((k, cobertura))
            continue
        candidatas.append((k, cobertura))
    candidatas.sort(key=lambda c: -c[1])
    return candidatas, so_no_corpo


def _reprovada_a_mao(fila_atual, email, ligadas):
    """(chave, cobertura) da vaga "Reprovado" que o e-mail descreve e que nenhum outro e-mail
    explica (fora de `ligadas`), ou None. Um ID de outra vaga no e-mail descarta a vaga."""
    id_ext = extrair_id(email)
    for k, cobertura in _vagas_da_empresa(fila_atual, email, fila.REPROVADO)[0]:
        if cobertura < 0.75:
            break
        outro_id = id_ext and len(id_ext) >= 5 and not _id_na_vaga(id_ext, fila_atual["vagas"][k])
        if k not in ligadas and not outro_id:
            return k, cobertura
    return None


def casar(fila_atual, email, ligadas=()):
    """Devolve (resultado, chave_ou_None, candidatas).

    resultado: MOVIDA (casamento claro, chave preenchida), DUVIDA, SEM_VAGA, NAO_NEGATIVA ou
    JA_REPROVADA (a vaga do e-mail já foi marcada à mão como "Reprovado").
    candidatas: [(chave, cobertura)] das vagas "Aplicado" da empresa, para o relatório.
    ligadas: chaves das vagas cuja negativa já veio de outro e-mail.
    """
    if not frase_de_negativa(email):
        return NAO_NEGATIVA, None, []
    candidatas, so_no_corpo = _vagas_da_empresa(fila_atual, email, fila.APLICADO)
    reprovada = _reprovada_a_mao(fila_atual, email, ligadas)
    if reprovada:
        maior = max((c for _, c in candidatas + so_no_corpo), default=0.0)
        if reprovada[1] - maior >= 0.25:
            return JA_REPROVADA, reprovada[0], [reprovada]
        if candidatas and candidatas[0][1] - reprovada[1] < 0.25:
            return DUVIDA, None, candidatas  # pode ser a negativa que a pessoa já marcou
    if not candidatas:
        if so_no_corpo:
            return DUVIDA, None, so_no_corpo
        return SEM_VAGA, None, []
    melhor = candidatas[0]
    segunda = candidatas[1][1] if len(candidatas) > 1 else None
    if len(candidatas) == 1 and melhor[1] >= 0.5:
        return MOVIDA, melhor[0], candidatas
    if melhor[1] >= 0.75 and (segunda is None or melhor[1] - segunda >= 0.25):
        return MOVIDA, melhor[0], candidatas
    return DUVIDA, None, candidatas


def _id_na_vaga(id_ext, v):
    if not id_ext:
        return False
    if str(v.get("id") or "") == id_ext:
        return True
    return re.search(r"(?<![0-9A-Za-z])" + re.escape(id_ext) + r"(?![0-9A-Za-z])",
                     v.get("link") or "") is not None


def casar_confirmacao(fila_atual, email):
    """Para um e-mail de confirmação de candidatura. Devolve (resultado, chave, candidatas).

    resultado: CONFIRMADA (vai para Aplicado), JA_APLICADA, SUGERIR (dúvida ou vaga
    Descartado: nada muda) ou EXTERNA (nenhuma vaga da fila corresponde)."""
    id_ext = extrair_id(email)
    cabecalho, corpo = _cabecalho_e_corpo(email)
    tudo = cabecalho + " " + corpo
    vagas = [(k, v) for k, v in fila_atual["vagas"].items() if not v.get("vetada")]
    if id_ext and len(id_ext) >= 5:
        por_id = [k for k, v in vagas if _id_na_vaga(id_ext, v)]
        if len(por_id) == 1:
            return _decidir_confirmacao(fila_atual, por_id[0], claro=True), por_id[0], [(por_id[0], 1.0)]
    por_link = [k for k, v in vagas if _link_no_email(v, email)]
    if len(por_link) == 1:
        return _decidir_confirmacao(fila_atual, por_link[0], claro=True), por_link[0], [(por_link[0], 1.0)]
    candidatas = []
    for k, v in vagas:
        no_cabecalho = _empresa_no_cabecalho(k, v, email, cabecalho)
        no_corpo = _empresa_aparece(v.get("empresa", ""), corpo)
        if not (no_cabecalho or no_corpo):
            continue
        cobertura = _cobertura_do_cargo(v.get("cargo", ""), tudo)
        if (not no_cabecalho and cobertura < 1.0) or cobertura < 0.5:
            continue
        candidatas.append((k, cobertura))
    if not candidatas:
        return EXTERNA, None, []
    candidatas.sort(key=lambda c: -c[1])
    melhor = candidatas[0]
    segunda = candidatas[1][1] if len(candidatas) > 1 else None
    # Com o ID no e-mail e nenhuma vaga com esse ID, o cargo parecido não basta.
    claro = not id_ext and (
        (len(candidatas) == 1 and melhor[1] >= 0.75)
        or (melhor[1] >= 0.9 and (segunda is None or melhor[1] - segunda >= 0.25)))
    if not claro:
        if id_ext and all(fila_atual["vagas"][k].get("id") for k, _ in candidatas):
            return EXTERNA, None, candidatas
        return SUGERIR, None, candidatas
    return _decidir_confirmacao(fila_atual, melhor[0], claro=True), melhor[0], candidatas


def _link_no_email(v, email):
    link = (v.get("link") or "").strip().rstrip("/")
    return len(link) > 20 and link in (email.get("texto") or "")


def _decidir_confirmacao(fila_atual, k, claro):
    """Vaga já Aplicado/Reprovado: nada a sugerir. Qualquer outra: sugestão (nunca grava)."""
    if fila_atual["vagas"][k].get("status") in (fila.APLICADO, fila.REPROVADO):
        return JA_APLICADA
    return SUGERIR


def base_da_confirmacao(fila_atual, email, k):
    """Em que a sugestão se apoia: POR_ID, POR_LINK ou POR_CARGO."""
    id_ext = extrair_id(email)
    v = fila_atual["vagas"].get(k) if k else None
    if v is None:
        return POR_ID if id_ext and len(id_ext) >= 5 else POR_CARGO
    if id_ext and _id_na_vaga(id_ext, v):
        return POR_ID
    if _link_no_email(v, email):
        return POR_LINK
    return POR_CARGO


def _chave_externa(empresa, id_ext, cargo):
    base = id_ext or hashlib.sha1(normalizar(cargo).encode("utf-8")).hexdigest()[:10]
    return f"{normalizar(empresa) or '?'}:{base}"


def registrar_externa(estado, email, status, agora):
    """Guarda (ou atualiza) a candidatura que não está na fila. status: aplicada|reprovada.
    Uma negativa atualiza a candidatura com o mesmo ID, ou o mesmo cargo na mesma empresa."""
    return _registrar(estado, extrair_empresa(email), extrair_id(email), extrair_cargo(email),
                      email.get("data"), email.get("id"), status, agora)


def _registrar(estado, empresa, id_ext, cargo, data, mid, status, agora):
    externas = estado.setdefault("candidaturas_externas", {})
    k = _chave_externa(empresa, id_ext, cargo)
    if k not in externas:
        for k2, e in externas.items():
            mesmo_id = id_ext and len(id_ext) >= 5 and e.get("id") == id_ext
            mesmo_cargo = (not id_ext and cargo and normalizar(e.get("cargo")) == normalizar(cargo)
                           and normalizar(e.get("empresa")) == normalizar(empresa))
            if mesmo_id or mesmo_cargo:
                k = k2
                break
    atual = externas.get(k, {})
    externas[k] = {"empresa": empresa or atual.get("empresa", ""), "cargo": cargo or atual.get("cargo", ""),
                   "id": id_ext or atual.get("id"),
                   "status": "reprovada" if status == "reprovada" or atual.get("status") == "reprovada" else "aplicada",
                   "data": atual.get("data") if status != "reprovada" and atual.get("data") else data,
                   "aplicada_em": atual.get("aplicada_em") or (data if status == "aplicada" else None),
                   "email": str(mid or ""), "em": agora}
    return k


def externas_da_tela(estado):
    """Lista para equivalencia.anotar: [{empresa, cargo, id, status, data}]."""
    return [{"empresa": e.get("empresa"), "cargo": e.get("cargo"), "id": e.get("id"),
             "status": e.get("status"), "data": e.get("data")}
            for e in (estado or {}).get("candidaturas_externas", {}).values()]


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
        if not mid:
            continue
        anterior = estado["processados"].get(mid)
        if anterior is not None and not (anterior.get("resultado") in (OUTRO, NAO_NEGATIVA)
                                         and frase_de_negativa(email)):
            continue  # já processado; só volta se antes não parecia negativa e agora parece
        email = dict(email, texto=(email.get("texto") or "")[:LIMITE_TEXTO])
        ligadas = {r.get("chave") for r in estado["processados"].values()
                   if r.get("resultado") in (MOVIDA, JA_REPROVADA)}
        resultado, k, candidatas = casar(fila_nova, email, ligadas)
        externa = None
        if resultado == MOVIDA:
            fila_nova = _anotar_e_marcar(fila_nova, k, fila.REPROVADO,
                                         _nota(email, frase_de_negativa(email)), agora)
        elif resultado == SEM_VAGA:
            externa = registrar_externa(estado, email, "reprovada", agora)
        elif resultado == NAO_NEGATIVA:
            if frase_de_confirmacao(email):
                # Só sugere: nada é gravado na fila nem nas candidaturas externas.
                resultado, k, candidatas = casar_confirmacao(fila_nova, email)
            else:
                resultado = OUTRO
        info = {"id": mid, "data": email.get("data"), "de": email.get("de"),
                "assunto": email.get("assunto"), "resultado": resultado, "chave": k,
                "candidatas": [c for c, _ in candidatas], "externa": externa,
                "cargo_citado": extrair_cargo(email), "id_citado": extrair_id(email)}
        registro = {"data": email.get("data"), "resultado": resultado,
                    "chave": k, "candidatas": info["candidatas"],
                    "assunto": email.get("assunto"), "em": agora}
        if resultado in (SUGERIR, EXTERNA):
            info["base"] = base_da_confirmacao(fila_nova, email, k)
            registro.update(base=info["base"], empresa_citada=extrair_empresa(email),
                            cargo_citado=info["cargo_citado"], id_citado=info["id_citado"])
        estado["processados"][mid] = registro
        resultados.append(info)
    return fila_nova, estado, resultados


def _instante(texto):
    try:
        return datetime.fromisoformat((texto or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def restaurar(fila_atual, estado, agora):
    """Refaz negativas já aplicadas que sumiram da fila (ex.: uma tela aberta com uma cópia
    antiga gravou por cima). Só volta para "Reprovado" a vaga que está "Aplicado" com
    marcação ANTERIOR à negativa; se a pessoa marcou "Aplicado" depois, a escolha é dela.
    Devolve (nova_fila, [chaves restauradas])."""
    nova, feitas = fila_atual, []
    for r in (estado or {}).get("processados", {}).values():
        k = r.get("chave")
        if r.get("resultado") != MOVIDA or k not in nova["vagas"]:
            continue
        v = nova["vagas"][k]
        marcado, movida = _instante(v.get("marcado_em")), _instante(r.get("em"))
        if v.get("status") != fila.APLICADO or not marcado or not movida or marcado >= movida:
            continue
        assunto = " ".join((r.get("assunto") or "").split())[:120]
        nota = (f"Negativa por e-mail em {(r.get('data') or '')[:10]}: «{assunto}» "
                "(refeita: a marcação de Reprovado tinha se perdido)")
        nova = _anotar_e_marcar(nova, k, fila.REPROVADO, nota, agora)
        feitas.append(k)
    return nova, feitas


def _anotar_e_marcar(fila_atual, k, status, nota, agora, aplicado_em=None):
    v = fila_atual["vagas"][k]
    obs = (v.get("observacao") or "").strip()
    obs = (obs + "\n" + nota if obs else nota)[-fila.LIMITE_OBSERVACAO:]
    return fila.marcar(fila_atual, k, status, obs, agora, aplicado_em=aplicado_em)


def _nota_confirmacao(r):
    data = (r.get("data") or "")[:10]
    assunto = " ".join((r.get("assunto") or "").split())[:120]
    ident = r.get("id_citado")
    return (f"Candidatura confirmada por e-mail em {data}: «{assunto}»"
            + (f" (ID {ident})" if ident else ""))


def _externa_ja_registrada(estado, r):
    ident = r.get("id_citado")
    return bool(ident and len(ident) >= 5 and any(
        e.get("id") == ident and e.get("aplicada_em")
        for e in (estado or {}).get("candidaturas_externas", {}).values()))


def sugestoes(fila_atual, estado):
    """Confirmações ainda não confirmadas pela pessoa: vagas da fila que ainda não estão como
    Aplicado/Reprovado (SUGERIR) e candidaturas fora da fila (EXTERNA). Cada uma traz "base"."""
    saida = []
    for mid, r in (estado or {}).get("processados", {}).items():
        if r.get("resultado") == SUGERIR:
            vivas = [k for k in r.get("candidatas", [])
                     if fila_atual["vagas"].get(k, {}).get("status") not in (None, fila.APLICADO, fila.REPROVADO)]
            if vivas:
                saida.append(dict(r, id=mid, candidatas=vivas))
        elif r.get("resultado") == EXTERNA and not _externa_ja_registrada(estado, r):
            saida.append(dict(r, id=mid, candidatas=[]))
    return saida


def confirmar(fila_atual, estado, escolhas, agora):
    """Grava as sugestões que a pessoa confirmou. escolhas: ["<id do e-mail>" ou
    "<id do e-mail>=<chave da vaga>"]. Devolve (nova_fila, novo_estado, feitos, erros).
    Vaga da fila vai para Aplicado (com nota); fora da fila vira candidatura externa."""
    fila_nova = json.loads(json.dumps(fila_atual))
    estado = json.loads(json.dumps(estado or {"processados": {}}))
    feitos, erros = [], []
    abertas = {s["id"]: s for s in sugestoes(fila_nova, estado)}
    for escolha in escolhas:
        mid, _, chave = str(escolha).strip().partition("=")
        s = abertas.get(mid)
        if s is None:
            erros.append(f"{mid}: não há sugestão aberta com esse e-mail")
            continue
        if s["resultado"] == EXTERNA:
            if not (s.get("cargo_citado") or s.get("id_citado")):
                erros.append(f"{mid}: o e-mail não traz cargo nem ID; nada foi gravado")
                continue
            _registrar(estado, s.get("empresa_citada") or "", s.get("id_citado"),
                       s.get("cargo_citado") or "", s.get("data"), mid, "aplicada", agora)
            feitos.append(f"{s.get('cargo_citado') or '?'} · {s.get('empresa_citada') or '?'}: "
                          "candidatura fora da fila registrada")
        else:
            if not chave and len(s["candidatas"]) == 1:
                chave = s["candidatas"][0]
            if chave not in s["candidatas"]:
                erros.append(f"{mid}: diga qual vaga ({mid}=<chave>): " + ", ".join(s["candidatas"]))
                continue
            fila_nova = _anotar_e_marcar(fila_nova, chave, fila.APLICADO, _nota_confirmacao(s), agora,
                                         aplicado_em=s.get("data"))
            feitos.append(f"{_descrever(fila_nova, chave)}: marcada como Aplicado")
        estado["processados"][mid].update(resultado=CONFIRMADA, chave=chave or None, confirmado_em=agora)
        abertas.pop(mid)
    return fila_nova, estado, feitos, erros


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


def relatorio(fila_atual, resultados, duvidas, agora, sugeridas=(), estado=None, restauradas=()):
    linhas = [f"# Negativas por e-mail ({agora[:16].replace('T', ' ')})", ""]
    if restauradas:
        linhas.append(f"- Reprovado refeito (a marcação tinha se perdido na fila): {len(restauradas)}")
        linhas += [f"  - {_descrever(fila_atual, k)}" for k in restauradas]
    movidas = [r for r in resultados if r["resultado"] == MOVIDA]
    sem = [r for r in resultados if r["resultado"] == SEM_VAGA]
    linhas.append(f"- E-mails novos lidos: {len(resultados)}")
    linhas.append(f"- Movidas para Reprovado: {len(movidas)}")
    for r in movidas:
        linhas.append(f"  - {_descrever(fila_atual, r['chave'])} ← «{r['assunto']}»")
    ja_reprovadas = [r for r in resultados if r["resultado"] == JA_REPROVADA]
    if ja_reprovadas:
        linhas.append(f"- Negativas de vagas que já estavam como Reprovado: {len(ja_reprovadas)}")
        linhas += [f"  - {_descrever(fila_atual, r['chave'])} ← «{r['assunto']}»" for r in ja_reprovadas]
    linhas.append(f"- Negativas sem vaga \"Aplicado\" correspondente na fila: {len(sem)}")
    for r in sem:
        linhas.append(f"  - «{r['assunto']}» ({r['de']}, {(r['data'] or '')[:10]})")
    linhas.append(f"- A decidir (casamento com dúvida; nada foi mudado): {len(duvidas)}")
    for r in duvidas:
        linhas.append(f"  - «{r['assunto']}» ({(r['data'] or '')[:10]}): " +
                      "; ".join(_descrever(fila_atual, k) for k in r["candidatas"]))
    ja = [r for r in resultados if r["resultado"] == JA_APLICADA]
    externas = [r for r in resultados if r.get("externa")]
    linhas += ["", "## Candidaturas confirmadas por e-mail", ""]
    linhas.append(f"- Já estavam como Aplicado/Reprovado: {len(ja)}")
    fortes = [r for r in sugeridas if r.get("base") in (POR_ID, POR_LINK)]
    fracas = [r for r in sugeridas if r.get("base") not in (POR_ID, POR_LINK)]
    linhas.append(f"- Sugestão: marcar Aplicado (ID ou link da vaga no e-mail; nada foi gravado): {len(fortes)}")
    linhas += _linhas_sugestao(fila_atual, fortes)
    linhas.append(f"- Possível candidatura (só o cargo bate; confira antes; nada foi gravado): {len(fracas)}")
    linhas += _linhas_sugestao(fila_atual, fracas)
    if sugeridas:
        linhas.append("- Para gravar: python negativas.py --confirmar <id do e-mail>[=<chave da vaga>],...")
    linhas.append(f"- Negativas registradas como candidatura fora da fila: {len(externas)}")
    regs = (estado or {}).get("candidaturas_externas", {})
    for r in externas:
        e = regs.get(r["externa"], {})
        linhas.append(f"  - {e.get('cargo') or '?'} · {e.get('empresa') or '?'}"
                      + (f" (ID {e['id']})" if e.get("id") else "") + f": {e.get('status')}")
    return "\n".join(linhas) + "\n"


def _linhas_sugestao(fila_atual, itens):
    saida = []
    for r in itens:
        onde = ("; ".join(_descrever(fila_atual, k) for k in r["candidatas"]) if r["candidatas"]
                else f"fora da fila: {r.get('cargo_citado') or '?'} · {r.get('empresa_citada') or '?'}"
                + (f" (ID {r['id_citado']})" if r.get("id_citado") else ""))
        saida.append(f"  - [{r['id']}] «{r['assunto']}» ({(r['data'] or '')[:10]}): {onde}")
    return saida


def _carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8-sig") as f:
        return json.load(f)


def main(argv=None, relogio=None):
    import agente_vagas  # só aqui: o módulo de regras não depende do motor
    p = argparse.ArgumentParser(description="Negativas -> Reprovado; confirmações viram sugestões, "
                                "gravadas só com --confirmar.")
    grupo = p.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--emails", help="JSON com a lista de e-mails candidatos")
    grupo.add_argument("--confirmar", help="sugestões a gravar: <id do e-mail>[=<chave da vaga>],...")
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
        emails = _carregar_json(args.emails, None) if args.emails else []
        estado = _carregar_json(caminho_estado, {"processados": {}})
        if not isinstance(emails, list) or not isinstance(estado.get("processados"), dict):
            raise ValueError("formato inesperado")
    except (OSError, ValueError, AttributeError) as exc:
        print(f"[ERRO] não consegui ler os e-mails ou o estado ({exc}). Nada foi alterado.",
              file=sys.stderr)
        return 2
    if args.confirmar:
        escolhas = [x for x in args.confirmar.split(",") if x.strip()]
        nova, novo_estado, feitos, erros = confirmar(atual, estado, escolhas, agora)
        if not args.simular and feitos:
            fila.salvar(caminho_fila, nova)
            fila.salvar(caminho_estado, novo_estado)
        print(("[SIMULAÇÃO: nada foi gravado]\n" if args.simular else "")
              + "\n".join([f"- {x}" for x in feitos] + [f"[AVISO] {x}" for x in erros]))
        return 0 if not erros else 3
    atual, restauradas = restaurar(atual, estado, agora)
    nova, novo_estado, resultados = processar(atual, emails, estado, agora)
    texto = relatorio(nova, resultados, pendentes(nova, novo_estado), agora,
                      sugestoes(nova, novo_estado), novo_estado, restauradas)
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
