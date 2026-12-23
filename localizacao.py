"""Localização de uma vaga: o grupo da tela (etapa 8) e o alcance (dá para trabalhar nela
morando no Brasil?), usado pelo critério "exterior_so_remoto" (ver alcance(), no fim).

GRUPO. Calculado na hora de mostrar, a partir de "localidade" e "modalidade"; nunca gravado.
Não descarta, não veta, não muda ranking nem CSV. Regra conservadora: só é "fora do
Brasil" o que é claramente incompatível; falta de informação nunca esconde uma vaga.

  LOCAL_BRASIL   algum local no Brasil (presencial, híbrido ou sem modalidade).
                 Não quer dizer viável: deslocamento e frequência ficam a confirmar.
  REMOTO_BRASIL  remoto com algum local no Brasil.
  A_CONFIRMAR    todo o resto que não é claramente incompatível. Inclui remoto sem país e
                 remoto ligado a outro país: os campos atuais (localidade e modalidade) não
                 dizem com segurança se a contratação se restringe àquele país, então
                 nesta versão remoto fora do Brasil nunca é recolhido.
  FORA           presencial ou híbrido declarado, com TODOS os locais reconhecidos como
                 exterior. Cidade desconhecida ou modalidade ausente -> A_CONFIRMAR.

ALCANCE. Pedido da pessoa (2026-12-23): do exterior, só vaga 100% remota que aceite quem
mora no Brasil. Lê também a descrição, porque o campo de local erra nos dois sentidos: há
"UK - London" cujo texto diz São Paulo e "remoto" cujo texto exige morar na Argentina.
"""

import re

LOCAL_BRASIL = "local_brasil"
REMOTO_BRASIL = "remoto_brasil"
A_CONFIRMAR = "a_confirmar"
FORA = "fora_do_brasil"
GRUPOS = [LOCAL_BRASIL, REMOTO_BRASIL, A_CONFIRMAR, FORA]

# Um falso "Brasil" nunca esconde vaga (só a deixa na lista principal), então a lista
# pode ser generosa. "BZ - " é o prefixo que a Airwallex usa para São Paulo.
_BRASIL = re.compile(
    r"(?i)\b(brasil|brazil|s[ãa]o pa[uo]lo|rio de janeiro|belo horizonte|curitiba|campinas|"
    r"porto alegre|florian[óo]polis|recife|(?<!el )(?<!san )salvador|fortaleza|bras[íi]lia|goi[âa]nia|"
    r"joinville|blumenau|uberl[âa]ndia|ribeir[ãa]o preto|s[ãa]o jos[ée] dos campos|"
    r"sorocaba|santos|vit[óo]ria|manaus|bel[ée]m|natal|jo[ãa]o pessoa|macei[óo]|"
    r"londrina|maring[áa]|osasco|barueri|alphaville|guarulhos|santo andr[ée]|"
    r"s[ãa]o bernardo do campo|jundia[íi]|niter[óo]i|nova lima|minas gerais|santa catarina|"
    r"pernambuco|bahia|cear[áa]|goi[áa]s|esp[íi]rito santo|rio grande do (?:sul|norte)|"
    r"distrito federal|mato grosso)\b|\bBZ - |(?-i:\b(SP|RJ)\b)")

_REMOTO = re.compile(r"(?i)\b(remot[oe]|anywhere|home office|work from home)\b")
_PRESENCIAL = re.compile(r"(?i)\b(on-?site|in-office|presencial|hybrid|h[íi]brido)\b")

# Um falso "exterior" esconderia vaga, então só entra aqui o que é inequívoco.
_EXTERIOR = re.compile(
    r"(?i)^((us|sg|au|uk|nl|hk|cn|jp|ca|de|fr|es|mx|co|ar|in|ae|ie|il|my|nz|kr|ch) - .+|"
    r".*\b(united states|usa|mexico|m[ée]xico|ciudad de m[ée]xico|mexico city|bogot[áa]|colombia|"
    r"argentina|buenos aires|chile|santiago de chile|(?<!nova )lima|peru|per[úu]|montevideo|uruguay|"
    r"ecuador|spain|espa[ñn]a|madrid|barcelona|lisbon|lisboa|portugal|france|paris|"
    r"germany|berlin|united kingdom|london|amsterdam|netherlands|zurich|switzerland|"
    r"dublin|ireland|singapore|sydney|melbourne|australia|johannesburg|south africa|"
    r"miami|new york|nyc|san francisco|palo alto|seattle|austin|toronto|vancouver|canada|"
    r"dubai|tokyo|hong kong|shanghai|beijing|bangalore|bengaluru|india)\b.*)$")

_SEPARADORES = re.compile(r";|\||/|\bor\b|\bou\b|\band\b|\be\b|&")
_PONTAS = " ,.-()[]"


def _locais(localidade):
    sem_modalidade = _PRESENCIAL.sub("", _REMOTO.sub("", localidade))
    partes = (p.strip(_PONTAS) for p in _SEPARADORES.split(sem_modalidade))
    return [p for p in partes if p]


def grupo(localidade, modalidade=None):
    """Devolve LOCAL_BRASIL, REMOTO_BRASIL, A_CONFIRMAR ou FORA (ver o topo do módulo)."""
    loc = localidade or ""
    mod = modalidade or None  # "" (fila) = não declarada
    remoto = mod == "remoto" or (mod is None and bool(_REMOTO.search(loc)))
    if _BRASIL.search(loc):
        return REMOTO_BRASIL if remoto else LOCAL_BRASIL
    if remoto:
        return A_CONFIRMAR
    presencial = mod in ("presencial", "híbrido") or (mod is None and bool(_PRESENCIAL.search(loc)))
    locais = _locais(loc)
    if presencial and locais and all(_EXTERIOR.match(l) for l in locais):
        return FORA
    return A_CONFIRMAR


# --- Alcance: dá para trabalhar nesta vaga morando no Brasil? -------------------------
# Três respostas. Só NAO_ALCANCA tira a vaga da fila, e só com prova escrita no local ou no
# texto do anúncio; o que o anúncio não diz fica CONFIRMAR, com o motivo na tela.
ALCANCA, CONFIRMAR, NAO_ALCANCA = "alcança", "confirmar", "não alcança"

# Regiões que incluem o Brasil. "North America" e "Central America" não entram.
_REGIAO_COM_BRASIL = (
    r"(?:latam|latin america|am[ée]rica latina|south america|am[ée]rica do sul|sudam[ée]rica|"
    r"americas|worldwide|world|globally|global|anywhere|qualquer lugar|mundo)")
_REGIAO = re.compile(rf"(?i)\b{_REGIAO_COM_BRASIL}\b")
# Região no lugar da cidade já quer dizer trabalho à distância ("global" sozinho, não).
_REGIAO_REMOTA = re.compile(r"(?i)\b(latam|latin america|am[ée]rica latina|south america|"
                            r"am[ée]rica do sul|sudam[ée]rica|americas|worldwide|anywhere)\b")
_LATAM = re.compile(r"(?i)\b(latam|latin america|am[ée]rica latina|south america|am[ée]rica do sul|"
                    r"sudam[ée]rica|americas)\b")
_QUALQUER_LUGAR = re.compile(r"(?i)\b(worldwide|anywhere|qualquer lugar)\b")
_SEM_BRASIL = re.compile(r"(?i)\b(excluding|excludes|except|exceto|menos|outside|not (?:in|available in))\b"
                         r"[^.;|)]{0,25}\bbra[sz]il\b")

# Países, regiões e cidades de fora, além dos de _EXTERIOR.
_NOMES_FORA = (
    r"united states|u\.s\.a?\.?|usa|united kingdom|u\.k\.|great britain|england|scotland|wales|"
    r"ireland|canada|mexico|m[ée]xico|colombia|argentina|chile|peru|per[úu]|uruguay|paraguay|"
    r"bolivia|ecuador|venezuela|costa rica|panama|panam[áa]|guatemala|honduras|nicaragua|"
    r"el salvador|dominican republic|puerto rico|cuba|jamaica|spain|espa[ñn]a|portugal|france|"
    r"germany|austria|switzerland|italy|belgium|netherlands|luxembourg|denmark|sweden|norway|"
    r"finland|iceland|poland|czech republic|czechia|slovakia|slovenia|hungary|romania|bulgaria|"
    r"serbia|croatia|greece|turkey|t[üu]rkiye|cyprus|malta|estonia|latvia|lithuania|ukraine|"
    r"georgia|armenia|israel|egypt|morocco|nigeria|kenya|ghana|south africa|india|pakistan|"
    r"bangladesh|sri lanka|china|hong kong|taiwan|japan|south korea|korea|singapore|malaysia|"
    r"thailand|vietnam|indonesia|philippines|australia|new zealand|united arab emirates|"
    r"saudi arabia|qatar|europe|european union|european economic area|emea|apac|asia|africa|"
    r"middle east|oceania|north america|central america|nordics|dach|mena|"
    r"london|manchester|edinburgh|dublin|paris|montpellier|lyon|berlin|munich|hamburg|amsterdam|"
    r"rotterdam|brussels|madrid|barcelona|valencia|lisbon|lisboa|milan|rome|zurich|geneva|"
    r"vienna|prague|warsaw|krakow|krak[óo]w|wroclaw|budapest|bucharest|sofia|belgrade|athens|"
    r"istanbul|stockholm|copenhagen|oslo|helsinki|tallinn|riga|vilnius|kyiv|tel aviv|dubai|"
    r"abu dhabi|riyadh|cairo|lagos|nairobi|cape town|johannesburg|bangalore|bengaluru|mumbai|"
    r"new delhi|delhi|hyderabad|pune|chennai|gurgaon|gurugram|noida|shanghai|beijing|shenzhen|"
    r"tokyo|seoul|taipei|bangkok|jakarta|manila|kuala lumpur|ho chi minh|hanoi|sydney|melbourne|"
    r"brisbane|auckland|toronto|vancouver|montreal|ottawa|calgary|new york|san francisco|"
    r"bay area|los angeles|san diego|san jose|palo alto|mountain view|menlo park|sunnyvale|"
    r"seattle|portland|austin|dallas|houston|denver|boulder|chicago|boston|atlanta|miami|"
    r"philadelphia|phoenix|minneapolis|detroit|nashville|salt lake city|washington|"
    r"mexico city|ciudad de m[ée]xico|guadalajara|monterrey|bogot[áa]|medell[íi]n|cali|"
    r"california|texas|florida|virginia|pennsylvania|new jersey|connecticut|massachusetts|"
    r"illinois|indiana|missouri|ohio|michigan|minnesota|wisconsin|colorado|utah|arizona|nevada|"
    r"oregon|maryland|north carolina|south carolina|tennessee|kentucky|louisiana|alabama|iowa|"
    r"kansas|oklahoma|nebraska|new hampshire|vermont|maine|rhode island|delaware|idaho|montana|"
    r"pittsburgh|ontario|quebec|qu[ée]bec|alberta|british columbia|manitoba|nova scotia|"
    r"kuwait|bahrain|makati|cebu|canc[úu]n|bosnia|"
    r"buenos aires|c[óo]rdoba|santiago|(?<!nova )lima|quito|guayaquil|montevideo|asunci[óo]n|"
    r"eua|estados unidos|reino unido|europa|alemanha|fran[çc]a|espanha|canad[áa]|cingapura")
# Siglas só em maiúsculas ("us" é palavra). Estados dos EUA que não são sigla de UF.
_SIGLAS_FORA = r"(?:US|USA|UK|EU|EEA|UAE|NYC|EMEA|APAC|DACH|MENA|ANZ|NAMER)"
_ESTADO_EUA = re.compile(r",\s*(CA|NY|TX|WA|FL|IL|CO|GA|NC|NJ|VA|OR|AZ|UT|MI|MN|OH|DC|TN|MD|NV|WI)\b")
_FORA_INICIO = re.compile(  # lugar de fora logo no começo do trecho; fuso não é residência
    rf"^\W*(?:(?i:the|any|either|one of)\s+)*(?:(?i:{_NOMES_FORA})|{_SIGLAS_FORA})(?![\w])"
    r"(?!\W+(?i:time|hours|business|eastern|pacific|est\b|pst\b|client|customer|market))")
_FORA_NOME = re.compile(rf"(?<!\w)(?:(?i:{_NOMES_FORA})|{_SIGLAS_FORA})(?!\w)")

_MODAL = (r"(?:must|should|(?:will |would )?needs? to|will|has to|have to|required to|"
          r"['’]ll|deve[m]?|precisa[m]?|dever[áa])")
_JEITO = (r"(?:\W+(?:be|to be|is|fully|100%|remote|remotely|hybrid|on-?site|in-office|full-?time|or|and|"
          r"a|also|only|currently|physically|permanently|legally|already|estar|ser))*\W+")
_VERBO = r"(?:based|located|reside|residing|live|living|residir|morar|sediad[oa]|localizad[oa])"
_EM = r"(?:\s+out)?\s+(?:of|in|within|em|no|na|nos|nas)\b"
# Prova forte: o anúncio diz onde a pessoa precisa morar ou trabalhar.
_RESIDENCIA = [re.compile(p) for p in (
    rf"(?i)\b(?:role|position|job|opportunity|vaga|posi[çc][ãa]o)\s+(?:is|will be|must be|[ée]|ser[áa])"
    rf"{_JEITO}{_VERBO}{_EM}",
    rf"(?i){_MODAL}{_JEITO}{_VERBO}{_EM}",
    rf"(?i)^\W*{_VERBO}{_EM}",
    r"(?i)\b(?:only|exclusively|currently|open|available)\s+(?:open\s+|available\s+)?(?:to|hiring|considering|"
    r"accepting)\s+(?:only\s+)?(?:candidates|applicants|residents|people)?\s*"
    r"(?:(?:who are\s+)?(?:based|located|residing|living)\s+)?(?:in|from|of|within)\b",
    r"(?i)^\W*(?:(?:eligible|hiring|supported|available)\s+)?(?:countries|locations?|pa[íi]ses|local)\s*:",
)]
# Prova fraca: autorização de trabalho ou "remote in X", que às vezes é só a faixa salarial.
_INDICIO = [re.compile(p) for p in (
    r"(?i)\b(?:authori[sz]ed|authori[sz]ation|eligible|eligibility|right|legally able)\s+"
    r"(?:to\s+(?:live\s+and\s+)?work|for\s+work)\b[^.;:]{0,20}?\b(?:in|within)\b",
    r"(?i)\bremote(?:ly)?(?:\s+(?:within|in|from|across|based in))?\b[\s,(:\-–—|/]*",
)]
_DE_QUALQUER_LUGAR = re.compile(r"(?i)\bfrom anywhere\b(?:\s+(?:in|within|across))?")
_BENEFICIO = re.compile(r"(?i)\b(weeks?|days?|months?|semanas?|dias?|meses)\b")  # "por 4 semanas ao ano"
_SO_DE_LA = re.compile(rf"(?:{_SIGLAS_FORA}|(?i:canada|europe|united states))[- ](?i:only\b|(?:based )?"
                       r"(?:candidates|applicants|residents|citizens) only\b)")
# Fim do lugar na frase: "based in Singapore and works with Brazil" fala só de Singapura.
_FIM_DO_LUGAR = re.compile(r"(?i)[.;]|\b(?:works?|working|with|to|who|where|report\w*|you|we|our|support\w*|"
                           r"serv\w*|cover\w*|lead\w*|for|while|but|que|para|com)\b")
_PORTUGUES = re.compile(r"(?i)\b(voc[êe]|n[ãa]o|nossa|nosso|experi[êe]ncia|est[áa]|s[ãa]o)\b")


def _frases(texto):
    texto = re.sub(r"\bU\.\s?S\.(?:\s?A\.)?", "US", texto or "").replace("U.K.", "UK")
    return [" ".join(f.split()) for f in re.split(r"[\n;•]|(?<=[.!?])\s+", texto) if f.strip()]


def _citar(frase, limite=110):
    return "«" + (frase if len(frase) <= limite else frase[:limite - 1].rstrip() + "…") + "»"


def _provas(descricao):
    """Primeira frase de cada tipo: "brasil" (o texto põe a vaga no Brasil), "latam",
    "qualquer" (de qualquer lugar), "residencia" (exige morar fora) e "indicio" (fraca)."""
    achados = {}
    for frase in _frases(descricao):
        if _SEM_BRASIL.search(frase) or _SO_DE_LA.search(frase):
            achados.setdefault("residencia", frase)
            continue
        for padroes, forte in ((_RESIDENCIA, True), (_INDICIO, False)):
            for m in (m for p in padroes for m in p.finditer(frase)):
                lugar = _FIM_DO_LUGAR.split(frase[m.end():m.end() + 160])[0]
                lugar = re.sub(r"(?i)\banywhere (?:in|within|across)\b", "", lugar)
                if _BRASIL.search(lugar):
                    achados.setdefault("brasil", frase)
                elif _LATAM.search(lugar):
                    achados.setdefault("latam", frase)
                elif _FORA_INICIO.match(lugar):
                    achados.setdefault("residencia" if forte else "indicio", frase)
                elif _QUALQUER_LUGAR.search(lugar) and not _BENEFICIO.search(frase[m.end():]):
                    achados.setdefault("qualquer", frase)
        m = _DE_QUALQUER_LUGAR.search(frase)
        if m and not _BENEFICIO.search(frase[m.end():m.end() + 45]):
            tipo = "residencia" if _FORA_INICIO.match(frase[m.end():]) else "qualquer"
            achados.setdefault(tipo, frase)
    return achados


def _fora(parte):
    return bool(_EXTERIOR.match(parte) or _FORA_NOME.search(parte) or _ESTADO_EUA.search(parte))


def alcance(localidade, modalidade=None, descricao=""):
    """(resposta, motivo): a pessoa mora no Brasil e do exterior só quer vaga 100% remota.

    1. Local com Brasil, ou texto que põe a vaga no Brasil -> ALCANCA (qualquer modalidade).
    2. Presencial, híbrida ou sem modalidade, com todos os locais no exterior -> NAO_ALCANCA.
    3. Remota: região que inclui o Brasil ou "de qualquer lugar" -> ALCANCA; só outros países
       no local, ou o texto exige morar fora -> NAO_ALCANCA. "Work from anywhere" é também
       slogan de benefício: não vence um local que diz "India".
    4. O resto -> CONFIRMAR (remota sem país, cidade desconhecida, local contra texto).
    """
    loc, mod = localidade or "", modalidade or None
    if _SEM_BRASIL.search(loc):
        return NAO_ALCANCA, f"o local exclui o Brasil ({loc})"
    if _BRASIL.search(loc):
        return ALCANCA, ""
    provas = _provas(descricao)
    residencia, latam = provas.get("residencia"), provas.get("latam")
    if provas.get("brasil"):
        return ALCANCA, f"o texto aceita o Brasil: {_citar(provas['brasil'])}"

    regiao = bool(_REGIAO.search(loc)) and not re.search(
        rf"(?i)\banywhere (?:in|within) (?:the )?(?:{_NOMES_FORA})\b", loc)
    remota = mod == "remoto" or (mod is None and bool(_REMOTO.search(loc) or _REGIAO_REMOTA.search(loc)))
    # Um lugar de fora reconhecido e nenhum do Brasil bastam ("Mexico City / CMX / Mexico").
    fora = any(_fora(p) for p in _locais(loc))
    contra_texto = f"confirmar se aceita quem mora no Brasil (local {loc}; o texto diz outra coisa): "
    if not remota:
        if fora and latam and not residencia and mod is None:
            return CONFIRMAR, contra_texto + _citar(latam)
        if fora:
            return NAO_ALCANCA, f"{mod or 'sem trabalho remoto declarado'} em {loc}"
        if residencia and not latam:
            return NAO_ALCANCA, f"exige morar fora: {_citar(residencia)}"
        return CONFIRMAR, ""  # cidade desconhecida ou local vazio: a modalidade já é pendência

    if regiao:
        if residencia:
            return NAO_ALCANCA, f"remota, mas exige morar fora: {_citar(residencia)}"
        if provas.get("indicio"):
            return CONFIRMAR, contra_texto + _citar(provas["indicio"])
        return ALCANCA, f"remota em {loc}"
    # "Londres; Remoto" ou "San Francisco or Remote": há uma opção remota sem país.
    entradas = [e for e in re.split(r";|\bor\b|\bou\b", loc) if e.strip()]
    remoto_solto = len(entradas) > 1 and any(not _REMOTO.sub("", e).strip(_PONTAS) for e in entradas)
    if fora and not remoto_solto:
        if latam and not residencia:
            return CONFIRMAR, contra_texto + _citar(latam)
        return NAO_ALCANCA, f"remota só para {loc}"
    aceita = latam or provas.get("qualquer")
    if residencia:
        return NAO_ALCANCA, f"remota, mas exige morar fora: {_citar(residencia)}"
    if aceita:
        return ALCANCA, f"remota: {_citar(aceita)}"
    if provas.get("indicio"):
        return NAO_ALCANCA, f"remota, mas só para outro país: {_citar(provas['indicio'])}"
    if len(_PORTUGUES.findall(descricao or "")) >= 5:  # anúncio em português, sem país
        return ALCANCA, "remota, com anúncio em português"
    return CONFIRMAR, "confirmar se aceita quem mora no Brasil (remota sem dizer o país)"
