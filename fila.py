"""Fila de vagas da tela local (etapa 7): suas marcações + o que a última busca encontrou.

Regras puras e gravação do arquivo da fila (fila_status.json, fora do Git). Não acessa a
rede nem muda ranking, vetos ou detecção de novas: só junta o resultado do motor
(agente_vagas.executar) com as marcações que você fez na tela.

- Chave da vaga: fonte + ID (ex.: "ifoodcarreiras:8882122002").
- Status: "A revisar", "Em espera", "Aplicado", "Reprovado", "Descartado". Vaga elegível
  nova entra como "A revisar". "Em espera" guarda uma vaga para depois (ex.: aguardando a
  candidatura a uma vaga mais sênior da mesma empresa); pode apontar a vaga ou a empresa
  aguardada. "Reprovado" é a negativa de uma candidatura: só uma vaga "Aplicado" vai para ele.
- Nenhuma busca apaga uma marcação. Vaga que some fica na fila com o aviso "não apareceu na
  última busca" (se a fonte respondeu) ou "fonte falhou na última busca" (se não respondeu);
  nunca é dada como fechada.
- Vagas vetadas ("não") não entram na fila. Uma vaga que já estava na fila e passou a ser
  vetada fica guardada (com sua marcação), mas escondida da lista.
- Vaga do exterior que não aceita quem mora no Brasil ("exterior_so_remoto" nos critérios)
  também não entra. Se já estava na fila sem nenhuma marcação sua, sai dela; com marcação
  (aplicada, reprovada, em espera, descartada, com observação ou adicionada por link), fica
  como está e continua visível.
- Vaga adicionada por link (etapa 8): link oficial, empresa e cargo digitados pela pessoa.
  O link nunca é aberto nem lido. Fonte "manual"; a busca não a marca como ausente. Se uma
  coleta trouxer o mesmo link normalizado, vira um cartão só, com status, motivo e
  observação preservados. Links diferentes nunca são tratados como a mesma vaga.
- Vaga que vinha de um agregador e passa a vir do quadro da própria empresa: também um cartão
  só, com a marcação preservada. Exige mesma empresa, mesmo cargo e modalidade, sem dúvida.
- Disponibilidade (verificar_links.py), separada do status: "Aberta", "Encerrada" ou
  "A confirmar", com motivo e data, em "disponibilidade". Só a API oficial da plataforma
  encerra (404/410 ou vaga inativa); link quebrado de outro site, erro ou bloqueio ficam
  "A confirmar". Vaga encerrada "A revisar"/"Em espera" vai para "Descartado" com o motivo
  "Vaga encerrada ou link indisponível"; "Aplicado" e "Reprovado" nunca mudam de status
  (só passam a mostrar "Encerrada").
"""

import csv
import hashlib
import json
import os
import re

import aderencia
import conectores
import equivalencia
import localizacao
import novidades
import requisitos
from aderencia import SIM
from regras import normalizar
from resumo import _curto, _pendencia_curta

A_REVISAR, EM_ESPERA, APLICADO, DESCARTADO = "A revisar", "Em espera", "Aplicado", "Descartado"
REPROVADO = "Reprovado"  # negativa da empresa; só a partir de "Aplicado"
STATUS = [A_REVISAR, EM_ESPERA, APLICADO, REPROVADO, DESCARTADO]
NOMES_ANTIGOS = {"Candidatado": APLICADO}  # nome usado antes de 2026-12-04; lido como o novo
# Motivos de descarte (opcionais; só valem com status "Descartado"). Salário desconhecido
# não é motivo (fica "a confirmar"), e o veto à contratante continua automático.
MOTIVOS_DESCARTE = [
    "Remuneração abaixo do mínimo",
    "Local ou frequência presencial inviável",
    "Escopo pouco aderente",
    "Requisito obrigatório que não atendo",
    "Vaga encerrada ou link indisponível",
    "Vaga duplicada",
    "Outro",
]
PRESENTE, AUSENTE, FONTE_FALHOU = "presente", "ausente", "fonte_falhou"
FONTE_MANUAL = MANUAL = "manual"  # fonte e situacao_busca da vaga adicionada por link
MODALIDADES = ["", "presencial", "híbrido", "remoto"]
LIMITE_CAMPO = 300
LIMITE_LINK = 2000
VERSAO = 1
LIMITE_OBSERVACAO = 2000


class FilaInvalida(Exception):
    pass


def chave(fonte, id_vaga):
    return f"{fonte}:{id_vaga}"


def vazia():
    return {"versao": VERSAO, "ultima_busca": None, "vagas": {}}


# --- Arquivo ---------------------------------------------------------------------------
def validar(fila):
    if not isinstance(fila, dict) or fila.get("versao") != VERSAO:
        raise FilaInvalida("formato desconhecido (esperado versao 1)")
    vagas = fila.get("vagas")
    if not isinstance(vagas, dict):
        raise FilaInvalida("campo 'vagas' ausente ou inválido")
    for k, v in vagas.items():
        if isinstance(v, dict) and v.get("status") in NOMES_ANTIGOS:
            v["status"] = NOMES_ANTIGOS[v["status"]]
        if not isinstance(v, dict) or v.get("status") not in STATUS:
            raise FilaInvalida(f"vaga {k}: status inválido ({v.get('status') if isinstance(v, dict) else v!r})")
        if v.get("motivo_descarte") not in [None, *MOTIVOS_DESCARTE]:  # ausente = sem motivo
            raise FilaInvalida(f"vaga {k}: motivo de descarte inválido ({v['motivo_descarte']!r})")
        if not _aguardando_valido(v.get("aguardando")):  # ausente = sem vínculo
            raise FilaInvalida(f"vaga {k}: campo 'aguardando' inválido ({v['aguardando']!r})")
    return fila


def carregar(caminho):
    """Fila do arquivo; se ele não existe, None. Arquivo ilegível -> FilaInvalida (nada é sobrescrito)."""
    if not os.path.exists(caminho):
        return None
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            return validar(json.load(f))
    except (OSError, ValueError) as exc:
        raise FilaInvalida(str(exc)) from exc


def salvar(caminho, fila):
    """Grava num .tmp ao lado e troca de uma vez. Erros (OSError) sobem para quem chamou."""
    tmp = caminho + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(fila, f, ensure_ascii=False, indent=1)
        os.replace(tmp, caminho)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# --- Juntar uma busca com as marcações ------------------------------------------------
def _motivos(a):
    return [f"{s['dominio']} («{_curto(s['trecho'], 70)}»)" for s in a["sinais"][:2]]


def _dados_da_vaga(v, a, nova):
    return {"fonte": v["fonte"], "empresa": v["empresa"], "id": str(v["id"]),
            "cargo": " ".join(v["cargo"].split()), "link": v["link"],
            "localidade": v.get("localidade") or "", "modalidade": v.get("modalidade") or "",
            "forca": a["forca"], "ordem": a.get("ordem"), "motivos": _motivos(a),
            "pendencias": [_pendencia_curta(p) for p in a["pendencias"]], "nova": nova,
            # Avisos antes de abrir a vaga e hashes das frases (não o texto) para achar a
            # mesma vaga com outro ID. Ver requisitos.py e equivalencia.py.
            "eliminatorios": requisitos.eliminatorios(v["cargo"], v.get("descricao")),
            "assinatura": equivalencia.assinatura(v.get("descricao"))}


def sem_marcacao(fila, k):
    """True se a pessoa nunca mexeu na vaga e nenhuma outra em espera aponta para ela."""
    e = fila["vagas"][k]
    return (e["status"] == A_REVISAR and not (e.get("observacao") or "").strip()
            and e.get("origem") != "link" and e.get("fonte") != FONTE_MANUAL
            and not any((o.get("aguardando") or {}).get("vaga") == k for o in fila["vagas"].values()))


def _de_agregador(fonte):
    conector = conectores.CONECTORES.get((fonte or "").split(":")[0])
    return bool(conector and conector.get("agregador"))


def _mesma_vaga_no_quadro_oficial(vagas, finais):
    """{chave da vaga no quadro da empresa: chave dela na fila, vinda de um agregador}.

    Quando a empresa entra na lista com quadro próprio, a vaga que chegava por agregador passa
    a vir de lá com outro ID. Só vale quando não há dúvida: mesma empresa e mesmo cargo, uma
    única de cada lado, e modalidade igual (ou não declarada no quadro).
    """
    def par(v):
        return normalizar(v["empresa"]), normalizar(v["cargo"])

    antigas, diretas = {}, {}
    for k, e in vagas.items():
        if _de_agregador(e.get("fonte")):
            antigas.setdefault(par(e), []).append(k)
    for v in finais:
        if not _de_agregador(v["fonte"]):
            diretas.setdefault(par(v), []).append(v)
    mapa = {}
    for p, ks in antigas.items():
        modalidade = vagas[ks[0]].get("modalidade") or ""
        iguais = [v for v in diretas.get(p, []) if (v.get("modalidade") or modalidade) == modalidade]
        if len(ks) == 1 and len(iguais) == 1 and chave(iguais[0]["fonte"], iguais[0]["id"]) not in vagas:
            mapa[chave(iguais[0]["fonte"], iguais[0]["id"])] = ks[0]
    return mapa


def juntar(fila, finais, avaliacoes, chaves_novas, relatorio, situacao, agora):
    """Devolve uma NOVA fila: dados atualizados pela busca, marcações preservadas."""
    fila = json.loads(json.dumps(fila or vazia()))  # cópia: a original não muda
    vagas = fila["vagas"]
    manuais = {}  # link normalizado -> chave da vaga adicionada por link
    for k, e in vagas.items():
        if e.get("fonte") == FONTE_MANUAL:
            manuais.setdefault(normalizar_link(e.get("link")), k)
    respondeu = {r["token"] for r in relatorio
                 if r["ok"] and situacao[r["token"]]["tipo"] != novidades.VAZIA_SUSPEITA}
    do_agregador = _mesma_vaga_no_quadro_oficial(vagas, finais)
    vistas, novas_na_fila, vetadas, fora_do_brasil, sairam = set(), 0, 0, 0, 0
    for v, a in zip(finais, avaliacoes):
        k = chave(v["fonte"], v["id"])
        mesma = manuais.pop(normalizar_link(v.get("link")), None) or do_agregador.get(k)
        if mesma is not None and k not in vagas:
            # A coleta achou, no quadro da empresa, a vaga que a pessoa adicionou por link ou
            # que vinha de um agregador: um cartão só, que passa a ser da fonte e mantém
            # status, motivo, observação e data da marcação.
            vagas[k] = vagas.pop(mesma)
            vagas[k].update(fonte=v["fonte"], id=str(v["id"]), link=v["link"])
            for e in vagas.values():  # "Em espera" que aguardava a vaga antiga segue apontando
                if (e.get("aguardando") or {}).get("vaga") == mesma:
                    e["aguardando"] = {"vaga": k}
        vistas.add(k)
        if a["vale"] != SIM:
            if a.get("fora_do_alcance"):
                fora_do_brasil += 1
                if k in vagas and sem_marcacao(fila, k):
                    del vagas[k]
                    sairam += 1
                elif k in vagas:  # histórico da pessoa: não some da tela
                    vagas[k].update(nova=False, vetada=False, situacao_busca=PRESENTE, ultima_vez=agora)
                continue
            vetadas += 1
            if k in vagas:
                vagas[k]["vetada"] = True
                vagas[k]["situacao_busca"] = PRESENTE
            continue
        nova = (v["empresa"], str(v["id"])) in chaves_novas
        entrada = vagas.get(k)
        if entrada is None:
            entrada = {"status": A_REVISAR, "observacao": "", "marcado_em": None,
                       "primeira_vez": agora}
            vagas[k] = entrada
            novas_na_fila += 1
        entrada.update(_dados_da_vaga(v, a, nova))
        entrada.update(vetada=False, situacao_busca=PRESENTE, ultima_vez=agora)
    for k, entrada in vagas.items():
        if k not in vistas and entrada.get("fonte") != FONTE_MANUAL:
            entrada["nova"] = False
            entrada["situacao_busca"] = AUSENTE if entrada["fonte"] in respondeu else FONTE_FALHOU
    problemas = [{"empresa": r["empresa"],
                  "erro": r["erro"] if not r["ok"] else
                  f"respondeu com 0 vagas, mas tinha {situacao[r['token']]['vagas_na_referencia']}"}
                 for r in relatorio if r["token"] not in respondeu]
    iniciais = [r["empresa"] for r in relatorio
                if situacao[r["token"]]["tipo"] == novidades.INICIAL]
    fila["ultima_busca"] = {
        "em": agora, "origem": "busca", "completa": not problemas, "problemas": problemas,
        "fontes": [r["empresa"] for r in relatorio], "primeira_consulta": iniciais,
        "elegiveis": sum(1 for a in avaliacoes if a["vale"] == SIM),
        "vetadas": vetadas, "fora_do_brasil": fora_do_brasil, "sairam_da_fila": sairam, "novas": sum(1 for e in vagas.values()
                                         if e.get("nova") and not e.get("vetada")),
        "entraram_na_fila": novas_na_fila}
    return fila


# --- Primeira carga a partir do CSV já coletado ---------------------------------------
def _dividir(texto, separador):
    """Divide fora das aspas «…» (os trechos citados podem conter o separador)."""
    partes, atual, dentro = [], "", 0
    i = 0
    while i < len(texto):
        c = texto[i]
        if c == "«":
            dentro += 1
        elif c == "»" and dentro:
            dentro -= 1
        if not dentro and texto.startswith(separador, i):
            partes.append(atual)
            atual = ""
            i += len(separador)
            continue
        atual += c
        i += 1
    partes.append(atual)
    return [p.strip() for p in partes if p.strip()]


def importar_csv(caminho_csv, fonte_por_empresa, agora):
    """Monta a fila com as vagas elegíveis de um vagas_produto.csv já coletado (com
    --criterios). Todas entram como "A revisar". Sem as colunas de aderência -> None."""
    if not os.path.exists(caminho_csv):
        return None
    with open(caminho_csv, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f))
    if not linhas or "vale_candidatar" not in linhas[0]:
        return None
    fila = vazia()
    for l in linhas:
        fonte = fonte_por_empresa.get(l["empresa"])
        if fonte is None or l["vale_candidatar"] != SIM:
            continue
        motivos = []
        for m in _dividir(l["evidencias"], " | ")[:2]:  # "domínio: «trecho»", como no CSV
            dominio, _, trecho = m.partition(": «")
            motivos.append(f"{dominio} («{_curto(trecho.rstrip('»'), 70)}»)" if trecho else m)
        fila["vagas"][chave(fonte, l["id_vaga"])] = {
            "status": A_REVISAR, "observacao": "", "marcado_em": None, "primeira_vez": agora,
            "fonte": fonte, "empresa": l["empresa"], "id": l["id_vaga"],
            "cargo": " ".join(l["cargo"].split()), "link": l["link"],
            "localidade": l["localidade"], "modalidade": l["modalidade"],
            "forca": l["forca"], "ordem": int(l["ordem_preparo"]) if l["ordem_preparo"] else None,
            "motivos": motivos,
            "pendencias": [_pendencia_curta(p) for p in _dividir(l["pendencias"], "; ")],
            "nova": l["nova"] == "sim", "vetada": False, "situacao_busca": PRESENTE,
            "ultima_vez": agora}
    fila["ultima_busca"] = {"em": agora, "origem": "csv", "completa": None, "problemas": [],
                            "fontes": [], "primeira_consulta": [],
                            "elegiveis": len(fila["vagas"]), "vetadas": None, "novas": None,
                            "entraram_na_fila": len(fila["vagas"])}
    return fila


# --- Vaga adicionada por link -------------------------------------------------------
# Só parâmetros reconhecidamente de rastreio. Os demais (gh_jid, jobId, id...) podem
# identificar a vaga e ficam.
_RASTREIO = re.compile(r"(?i)^(utm_[a-z0-9_]*|gclid|fbclid|msclkid|dclid|gbraid|wbraid|"
                       r"mc_cid|mc_eid|_hsenc|_hsmi|igshid|yclid)$")


def normalizar_link(url):
    """Link para comparar vagas: tira só o fragmento (#...) e os parâmetros de rastreio.
    O resto fica exatamente como veio (inclusive maiúsculas, barra final e ordem)."""
    url = (url or "").strip().split("#", 1)[0]
    base, sep, consulta = url.partition("?")
    if not sep:
        return base
    mantidos = [p for p in consulta.split("&") if p and not _RASTREIO.match(p.split("=", 1)[0])]
    return base + ("?" + "&".join(mantidos) if mantidos else "")


def _texto(valor, nome, obrigatorio, limite=LIMITE_CAMPO):
    if valor is None:
        valor = ""
    if not isinstance(valor, str):
        raise ValueError(f"{nome} inválido")
    valor = " ".join(valor.split())
    if obrigatorio and not valor:
        raise ValueError(f"informe {nome}")
    if len(valor) > limite:
        raise ValueError(f"{nome} longo demais (até {limite} caracteres)")
    return valor


_LINK_VALIDO = re.compile(r"^https://[^\s/?#@]+\.[^\s/?#@]+([/?#][^\s]*)?$")


def adicionar_manual(fila, link, empresa, cargo, agora, criterios, localidade="",
                     modalidade="", observacao="", confirmacao=None):
    """Adiciona uma vaga pelo link oficial. Este módulo não abre o link.

    confirmacao: resultado de portais.confirmar (opcional, feito por quem chama). Com
    "aberta", a vaga entra marcada como confirmada no portal, com os avisos de requisitos
    da descrição oficial; os demais estados viram uma pendência com o motivo.

    Devolve (nova_fila, chave, ja_existia). Se o link normalizado já está na fila (de
    qualquer fonte, inclusive vetada), devolve a fila sem mudança, a chave existente e True.
    Erro -> ValueError (nada muda): campo faltando ou inválido, ou empresa bloqueada.
    """
    if not isinstance(link, str) or not _LINK_VALIDO.match(link.strip()) or len(link) > LIMITE_LINK:
        raise ValueError("informe o link oficial completo, começando com https://")
    link = link.strip()
    empresa = _texto(empresa, "a empresa", True)
    cargo = _texto(cargo, "o cargo", True)
    localidade = _texto(localidade, "a localidade", False)
    observacao = _texto(observacao, "a observação", False, LIMITE_OBSERVACAO)
    if modalidade not in MODALIDADES and modalidade is not None:
        raise ValueError(f"modalidade inválida: {modalidade!r}")
    alvo = normalizar_link(link)
    for k, e in fila["vagas"].items():
        if normalizar_link(e.get("link")) == alvo:
            return fila, k, True
    bloqueio, pendencias = aderencia.avaliar_contratante({"empresa": empresa}, [], criterios)
    if bloqueio:  # o mesmo veto de contratante da busca
        raise ValueError(f"{bloqueio}: a vaga não foi adicionada")
    id_vaga = hashlib.sha1(alvo.encode("utf-8")).hexdigest()[:12]
    k = chave(FONTE_MANUAL, id_vaga)
    descricao = ""
    if confirmacao and confirmacao.get("estado") == "aberta":
        descricao = confirmacao.get("descricao") or ""
        pendencias = pendencias + [f"confirmada aberta no portal oficial em {agora[:10]} "
                                   f"({confirmacao.get('motivo')}); requisitos e salário a "
                                   "conferir no anúncio"]
    else:
        if confirmacao:
            pendencias = pendencias + [f"não confirmada no portal: {confirmacao.get('motivo')}"]
        pendencias = pendencias + ["adicionada por link: a página não foi lida; requisitos, "
                                   "salário e modalidade a confirmar no anúncio"]
    fila = json.loads(json.dumps(fila))
    fila["vagas"][k] = {
        "status": A_REVISAR, "observacao": observacao, "marcado_em": None, "primeira_vez": agora,
        "fonte": FONTE_MANUAL, "empresa": empresa, "id": id_vaga, "cargo": cargo, "link": link,
        "localidade": localidade, "modalidade": modalidade or "",
        "forca": aderencia.A_CONFIRMAR, "ordem": None, "motivos": [],
        "pendencias": pendencias,
        "nova": False, "vetada": False, "situacao_busca": MANUAL, "ultima_vez": None,
        "origem": "link", "eliminatorios": requisitos.eliminatorios(cargo, descricao),
        "assinatura": equivalencia.assinatura(descricao)}
    if confirmacao and confirmacao.get("estado") == "aberta":
        fila["vagas"][k]["confirmada_em"] = agora
    return fila, k, False


# --- Vaga encerrada -----------------------------------------------------------------
ENCERRADA = "Vaga encerrada ou link indisponível"
ENCERRAVEIS = (A_REVISAR, EM_ESPERA)  # quem já aplicou guarda o status da candidatura


DISPONIBILIDADES = ("Aberta", "Encerrada", "A confirmar")


def registrar_disponibilidade(fila, k, estado, motivo, agora):
    """Guarda {"estado", "motivo", "em"} em "disponibilidade". Não mexe no status."""
    if estado not in DISPONIBILIDADES:
        raise ValueError(f"disponibilidade inválida: {estado!r}")
    if k not in fila["vagas"]:
        raise ValueError(f"vaga não está na fila: {k}")
    nova = json.loads(json.dumps(fila))
    nova["vagas"][k]["disponibilidade"] = {"estado": estado, "motivo": motivo, "em": agora}
    return nova


def encerrar(fila, k, motivo, agora):
    """Vaga encerrada no portal oficial: disponibilidade "Encerrada". "A revisar"/"Em espera"
    vão para "Descartado" com o motivo "Vaga encerrada ou link indisponível" e uma nota na
    observação (ex.: "Greenhouse respondeu HTTP 404"). "Aplicado"/"Reprovado" (e "Descartado")
    guardam o status: nunca viram "Descartado" por isso."""
    fila = registrar_disponibilidade(fila, k, "Encerrada", motivo, agora)
    e = fila["vagas"][k]
    if e["status"] not in ENCERRAVEIS:
        return fila
    nota = f"Encerrada automaticamente em {agora[:10]}: {motivo}"
    obs = (e.get("observacao") or "").strip()
    obs = (obs + "\n" + nota if obs else nota)[-LIMITE_OBSERVACAO:]
    return marcar(fila, k, DESCARTADO, obs, agora, motivo=ENCERRADA)


# --- Marcar e listar ------------------------------------------------------------------
def _aguardando_valido(ag):
    if ag is None:
        return True
    if not isinstance(ag, dict) or len(ag) != 1:
        return False
    (tipo, valor), = ag.items()
    return tipo in ("vaga", "empresa") and isinstance(valor, str) and 0 < len(valor) <= LIMITE_CAMPO


def data_da_inscricao(v):
    """Quando a pessoa se candidatou: aplicado_em; sem ele, o marcado_em de uma vaga ainda
    "Aplicado" (filas de antes de 2026-12-16). Reprovado sem aplicado_em -> None."""
    if v.get("aplicado_em"):
        return v["aplicado_em"]
    return v.get("marcado_em") if v.get("status") == APLICADO else None


def marcar(fila, k, status, observacao, agora, motivo=None, aguardando=None, aplicado_em=None):
    """Muda status, observação, motivo de descarte e vínculo de espera de uma vaga da fila.

    motivo: um de MOTIVOS_DESCARTE ou None/"" (sem motivo); só aceito com "Descartado".
    aguardando: None/{} (sem vínculo), {"vaga": chave de outra vaga da fila} ou
    {"empresa": nome}; só aceito com "Em espera".
    "Reprovado" só é aceito para uma vaga que está como "Aplicado" (ou já "Reprovado").
    Ao sair de "Descartado" ou de "Em espera", motivo e vínculo são apagados; a observação
    fica como foi enviada. Erro -> ValueError (nada muda).

    aplicado_em (data da candidatura): gravado ao entrar em "Aplicado" vindo de outro status
    (A revisar, Em espera, Descartado), ou com o valor dado (ex.: data do e-mail de
    confirmação). Mantido em Aplicado <-> Reprovado, em edição de observação e em
    "Descartado" depois de aplicar; apagado ao voltar para "A revisar" ou "Em espera"
    (marcação desfeita).
    """
    if status not in STATUS:
        raise ValueError(f"status inválido: {status!r} (use {', '.join(STATUS)})")
    if not isinstance(observacao, str) or len(observacao) > LIMITE_OBSERVACAO:
        raise ValueError(f"observação inválida (texto de até {LIMITE_OBSERVACAO} caracteres)")
    motivo = motivo or None
    if motivo is not None and motivo not in MOTIVOS_DESCARTE:
        raise ValueError(f"motivo de descarte inválido: {motivo!r}")
    if motivo is not None and status != DESCARTADO:
        raise ValueError(f"motivo de descarte só vale para \"{DESCARTADO}\"")
    if k not in fila["vagas"]:
        raise ValueError(f"vaga não está na fila: {k}")
    if status == REPROVADO and fila["vagas"][k]["status"] not in (APLICADO, REPROVADO):
        raise ValueError(f"só uma vaga \"{APLICADO}\" pode ir para \"{REPROVADO}\"")
    aguardando = aguardando or None
    if aguardando is not None:
        if status != EM_ESPERA:
            raise ValueError(f"vaga aguardada só vale para \"{EM_ESPERA}\"")
        if isinstance(aguardando, dict) and list(aguardando) == ["empresa"] and isinstance(aguardando["empresa"], str):
            aguardando = {"empresa": " ".join(aguardando["empresa"].split())}
        if not _aguardando_valido(aguardando):
            raise ValueError("vaga aguardada inválida (escolha uma vaga da fila ou uma empresa)")
        alvo = aguardando.get("vaga")
        if alvo is not None and (alvo == k or alvo not in fila["vagas"]):
            raise ValueError(f"a vaga aguardada precisa ser outra vaga da fila: {alvo}")
    anterior = fila["vagas"][k]
    inscricao = data_da_inscricao(anterior)
    if aplicado_em:
        inscricao = aplicado_em
    elif status == APLICADO and anterior["status"] not in (APLICADO, REPROVADO):
        inscricao = agora
    elif status in (A_REVISAR, EM_ESPERA):
        inscricao = None
    fila = json.loads(json.dumps(fila))
    fila["vagas"][k].update(status=status, observacao=observacao.strip(), marcado_em=agora,
                            motivo_descarte=motivo, aguardando=aguardando, aplicado_em=inscricao)
    return fila


def _descrever_aguardando(fila, ag):
    """Para a tela: o que a vaga em espera aguarda, com o status ATUAL da vaga aguardada."""
    if not ag:
        return None
    if "empresa" in ag:
        return {"tipo": "empresa", "empresa": ag["empresa"]}
    e = fila["vagas"].get(ag["vaga"])
    if e is None:
        return {"tipo": "vaga", "chave": ag["vaga"], "existe": False}
    return {"tipo": "vaga", "chave": ag["vaga"], "existe": True, "cargo": e.get("cargo"),
            "empresa": e.get("empresa"), "localidade": e.get("localidade"), "status": e.get("status")}


def listar(fila):
    """Vagas visíveis (sem as vetadas): as que apareceram na última busca na ordem de
    preparo; depois as que não apareceram. Cada item leva a sua chave e o grupo de
    localização (calculado aqui, nunca gravado; só organiza a tela)."""
    itens = [dict(v, chave=k, grupo_local=localizacao.grupo(v.get("localidade"), v.get("modalidade")),
                  aguardando_info=_descrever_aguardando(fila, v.get("aguardando")))
             for k, v in fila["vagas"].items() if not v.get("vetada")]
    itens.sort(key=lambda v: (v["situacao_busca"] != PRESENTE, v.get("ordem") or 10**6, v["chave"]))
    return itens


def contagens(fila):
    c = {s: 0 for s in STATUS}
    for v in listar(fila):
        c[v["status"]] += 1
    return c
