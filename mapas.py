"""Vagas pelo mapa do site: para portais sem API pública, mas abertos a programas de busca.

Dois padrões públicos e documentados, os mesmos que o Google usa para achar vagas:
  sitemap.xml            https://www.sitemaps.org/protocol.html  (a lista de páginas de vaga)
  JobPosting (JSON-LD)   https://schema.org/JobPosting           (os dados da vaga, na página dela)

Só entra portal cujo robots.txt libera essas páginas e que não proíbe a leitura automática nas
regras de uso (Apple e Meta proíbem: ficam de fora). Nada de rota interna, login ou texto
raspado da tela: página sem JobPosting é ignorada. Bloqueio (403, 429) interrompe a leitura.

Abrir centenas de páginas todo dia seria abuso. Por isso: o título ou o país no endereço, quando
existe, já descarta a maioria; vaga de fora do Brasil não é reaberta, e a do Brasil só quando a
data do mapa muda; a leitura é lenta de propósito e tem um teto por busca (as mais recentes
primeiro, o resto na busca seguinte). A Uber bloqueou (429) depois de ~400 páginas em 1 minuto.
"""

import json
import os
import re
import tempfile
import time
import urllib.error
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlsplit

from regras import eh_vaga_de_produto, normalizar

PAGINAS_POR_BUSCA = 40
PAGINAS_EM_PARALELO = 2
INTERVALO = 1.0  # segundos entre uma página e outra, em cada leitura paralela
BLOQUEIOS = (401, 403, 429)

# Endereço da página de uma vaga em cada portal; "titulo" quando ele aparece no endereço.
ENDERECO_DA_VAGA = {
    "eightfold": re.compile(r"^https://[\w-]+\.eightfold\.ai/careers/job/(?P<id>\d+)(?:-(?P<titulo>[^/?#]+))?"),
    "workday": re.compile(r"^https://[\w.-]+\.myworkdayjobs\.com/(?:[^/?#]+/)+job/(?:[^/?#]+/)?"
                          r"(?P<titulo>[^/?#]+)_(?P<id>[^/?#_]+)"),
    "uber": re.compile(r"^https://jobs\.uber\.com/[a-z-]+/jobs/(?P<id>\d+)"),
}
_RE_JSON_LD = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)
_BRASIL = {"br", "bra", "brasil", "brazil"}


def _lista(valor):
    return valor if isinstance(valor, list) else [] if valor is None else [valor]


def _texto(valor):
    return " ".join(valor.split()) if isinstance(valor, str) else ""


def paginas_do_mapa(texto, plataforma, host):
    """[{"id", "titulo", "url", "data"}] das páginas de vaga do mapa, sem repetir. Endereço de
    outro site é ignorado: o mapa não manda o app para fora do portal da empresa."""
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError as exc:
        raise ValueError(f"mapa do site ilegível (formato inesperado): {exc}") from exc
    if raiz.tag.rsplit("}", 1)[-1] != "urlset":
        raise ValueError("resposta sem a lista 'urlset' do mapa do site (formato inesperado)")
    paginas = {}
    for no in raiz:
        campos = {filho.tag.rsplit("}", 1)[-1]: (filho.text or "").strip() for filho in no}
        url = campos.get("loc", "")
        m = ENDERECO_DA_VAGA[plataforma].match(url)
        if m and urlsplit(url).hostname == host:
            partes = m.groupdict()
            paginas.setdefault(partes["id"], {
                "id": partes["id"], "url": url, "data": campos.get("lastmod", ""),
                "titulo": unquote(partes.get("titulo") or "").replace("-", " ").strip()})
    return list(paginas.values())


def vale_abrir(plataforma, pagina):
    """O endereço já mostra que a vaga não interessa? Então a página nem é aberta. Sem título no
    endereço, só a página responde. O cargo oficial passa depois pelo filtro de sempre."""
    titulo = normalizar(pagina["titulo"])
    if not titulo:
        return True
    if plataforma == "eightfold" and not titulo.endswith((" brazil", " brasil")):
        return False  # neste portal o endereço termina com o país
    return eh_vaga_de_produto(titulo) or re.search(r"\bprodu(ct|to)s?\b", titulo) is not None


def vaga_da_pagina(html):
    """O primeiro JobPosting da página, ou None."""
    for bloco in _RE_JSON_LD.findall(html or ""):
        try:
            dados = json.loads(bloco, strict=False)
        except ValueError:
            continue
        for item in _lista(dados):
            for no in _lista(item.get("@graph") or item) if isinstance(item, dict) else []:
                if isinstance(no, dict) and "JobPosting" in _lista(no.get("@type")) and _texto(no.get("title")):
                    return no
    return None


def _nome_do_pais(valor):
    return _texto(valor.get("name") if isinstance(valor, dict) else valor)


def locais_da_vaga(posting):
    """(locais, no_brasil, remoto). Os locais são só os do Brasil, quando há algum."""
    todos, brasil = [], []
    for local in _lista(posting.get("jobLocation")):
        endereco = local.get("address") if isinstance(local, dict) else None
        if not isinstance(endereco, dict):
            continue
        pais = _nome_do_pais(endereco.get("addressCountry"))
        no_brasil = normalizar(pais) in _BRASIL
        cidade = re.sub(r"^(brazil|brasil)\s*-\s*", "", _texto(endereco.get("addressLocality")), flags=re.I)
        estado = re.sub(r",\s*[A-Z]{2}$", "", _texto(endereco.get("addressRegion")))
        partes = []
        for parte in (cidade, estado, "Brasil" if no_brasil else pais):
            if parte and normalizar(parte) not in [normalizar(p) for p in partes]:
                partes.append(parte)
        texto = ", ".join(partes)
        for destino in (todos, brasil) if no_brasil else (todos,):
            if texto and texto not in destino:
                destino.append(texto)
    remoto = "TELECOMMUTE" in _lista(posting.get("jobLocationType"))
    if remoto and not brasil and any(normalizar(_nome_do_pais(p)) in _BRASIL
                                     for p in _lista(posting.get("applicantLocationRequirements"))):
        brasil = ["Brasil"]  # remota que aceita quem mora no Brasil
    return brasil or todos, bool(brasil), remoto


def _resumo(posting):
    """O que o app usa da vaga, ou None quando ela não é do Brasil."""
    locais, no_brasil, remoto = locais_da_vaga(posting)
    if not no_brasil:
        return None
    descricao = posting.get("description")
    return {"cargo": _texto(posting["title"]), "locais": locais, "remoto": remoto,
            "descricao": descricao if isinstance(descricao, str) else ""}


def _carregar(caminho):
    """O que já foi lido. Arquivo ausente ou estragado = nada guardado: as páginas são relidas."""
    try:
        with open(caminho, encoding="utf-8") as f:
            guardadas = json.load(f)
    except (OSError, ValueError):
        return {}
    return guardadas if isinstance(guardadas, dict) else {}


def _salvar(caminho, guardadas):
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".mapa_", suffix=".tmp", dir=pasta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(guardadas, f, ensure_ascii=False)
        os.replace(tmp, caminho)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def buscar(fonte, baixar, pasta):
    """Lê o mapa e as páginas que faltam. baixar(url) devolve o texto ou lança exceção.

    Devolve {"vagas", "total", "pendentes"}: total é quantas vagas o mapa lista no portal todo;
    pendentes, as páginas que ficaram para a próxima busca. Se nenhuma página puder ser lida
    agora, a fonte falha, em vez de parecer em dia com o que estava guardado.
    """
    host = urlsplit(fonte.url).hostname
    mapa = paginas_do_mapa(baixar(fonte.url), fonte.plataforma, host)
    interessam = {p["url"]: p for p in mapa if vale_abrir(fonte.plataforma, p)}
    caminho = os.path.join(pasta, re.sub(r"[^\w.-]+", "_", fonte.chave) + ".json")
    antes = _carregar(caminho)
    guardadas = {u: antes[u] for u, p in interessam.items()
                 if isinstance(antes.get(u), dict)
                 and (antes[u].get("vaga") is None or antes[u].get("data") == p["data"])}
    faltam = sorted((p for u, p in interessam.items() if u not in guardadas),
                    key=lambda p: p["data"], reverse=True)
    bloqueio, erros, sem_dados = [], [], []

    def ler_pagina(pagina):
        if bloqueio:
            return
        time.sleep(INTERVALO)
        try:
            posting = vaga_da_pagina(baixar(pagina["url"]))
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):  # saiu do ar depois que o mapa foi gerado
                guardadas[pagina["url"]] = {"data": pagina["data"], "vaga": None}
            else:
                (bloqueio if exc.code in BLOQUEIOS else erros).append(exc)
            return
        except Exception as exc:  # noqa: BLE001 - rede: a página fica para a próxima busca
            erros.append(exc)
            return
        if posting is None:
            sem_dados.append(pagina)
            return
        guardadas[pagina["url"]] = {"data": pagina["data"], "vaga": _resumo(posting)}

    lidas_antes = len(guardadas)
    if faltam:
        with ThreadPoolExecutor(max_workers=PAGINAS_EM_PARALELO) as ex:
            list(ex.map(ler_pagina, faltam[:PAGINAS_POR_BUSCA]))
    if len(guardadas) > lidas_antes:
        for pagina in sem_dados:  # página avulsa sem os dados: não é relida todo dia
            guardadas[pagina["url"]] = {"data": pagina["data"], "vaga": None}
    if guardadas != antes:
        _salvar(caminho, guardadas)
    if faltam and len(guardadas) == lidas_antes:
        if bloqueio or erros:
            raise (bloqueio or erros)[0]
        raise ValueError("as páginas de vaga vieram sem os dados JobPosting (formato inesperado)")
    vagas = [{**guardadas[u]["vaga"], "id": p["id"], "link": u}
             for u, p in interessam.items() if u in guardadas and guardadas[u].get("vaga")]
    return {"vagas": vagas, "total": len(mapa), "pendentes": len(interessam) - len(guardadas)}
