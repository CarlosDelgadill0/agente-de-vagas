"""Agente de Vagas (protótipo): lê vagas públicas (Greenhouse e Lever) e gera um
CSV com as vagas de Produto.

Uso:  python agente_vagas.py [--saida ARQUIVO.csv] [--estado ARQUIVO.json] [--somente-remoto]
                            [--criterios perfil/criterios.json] [--resumo resumo_vagas.md]

Saída: o CSV completo (coluna "nova" = sim/não), o relatório por fonte no stderr
e a lista de vagas novas de Produto no stdout. Com --criterios, o CSV ganha as
colunas de aderência (aderencia.py) e o stdout ganha a lista "Preparar primeiro".

Cada plataforma tem um conector em conectores.py (APIs oficiais, públicas, só leitura).
"""

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import aderencia
import conectores
import mapas
import novidades
import resumo
from conectores import Fonte
from regras import classificar_remoto, deduplicar, eh_vaga_de_produto, normalizar

# A "chave" é o nome da fonte na referência (estado_vagas.json). iFood e Wellhub
# mantêm a chave antiga (o token) para a referência existente continuar valendo.
FONTES = [
    Fonte("iFood", "greenhouse", "ifoodcarreiras", chave="ifoodcarreiras"),
    Fonte("Wellhub", "greenhouse", "gympass", chave="gympass"),
    Fonte("CI&T", "lever", "ciandt", chave="lever:ciandt"),
    Fonte("Nubank", "ashby", "nubank", chave="ashby:nubank"),
    # Etapa 8: mesmo conector Greenhouse. Chave com prefixo, como Lever e Ashby; iFood e
    # Wellhub mantêm as chaves antigas para não reiniciar a referência.
    Fonte("VTEX", "greenhouse", "vtex", chave="greenhouse:vtex"),
    Fonte("QuintoAndar", "greenhouse", "quintoandar", chave="greenhouse:quintoandar"),
    Fonte("EBANX", "greenhouse", "ebanx", chave="greenhouse:ebanx"),
    Fonte("Jusbrasil", "greenhouse", "jusbrasil", chave="greenhouse:jusbrasil"),
    Fonte("Jeeves", "lever", "tryjeeves", chave="lever:tryjeeves"),
    Fonte("Airwallex", "ashby", "airwallex", chave="ashby:airwallex"),
    # Etapa 8, descoberta ampla (2026-12-07): quadros oficiais conferidos pelo nome do
    # quadro e pelo texto das vagas. Ver FONTES.md. Alguns hoje sem vaga de Produto.
    Fonte("Clara", "greenhouse", "clara", chave="greenhouse:clara"),
    Fonte("BTG Pactual", "greenhouse", "btgpactual", chave="greenhouse:btgpactual"),
    Fonte("Agibank", "greenhouse", "agibank", chave="greenhouse:agibank"),
    Fonte("C6 Bank", "greenhouse", "c6bank", chave="greenhouse:c6bank"),
    Fonte("XP Inc.", "greenhouse", "xpinc", chave="greenhouse:xpinc"),
    Fonte("Inter", "greenhouse", "inter", chave="greenhouse:inter"),
    Fonte("Stone", "greenhouse", "stone", chave="greenhouse:stone"),
    Fonte("Banco PAN", "greenhouse", "bancopan", chave="greenhouse:bancopan"),
    Fonte("Hotmart", "inhire", "hotmart", chave="inhire:hotmart"),  # era Greenhouse até 26/12/2026
    Fonte("Wildlife Studios", "greenhouse", "wildlifestudios", chave="greenhouse:wildlifestudios"),
    Fonte("Blip", "greenhouse", "blip-global", chave="greenhouse:blip-global"),
    Fonte("RD Station", "greenhouse", "rdstation", chave="greenhouse:rdstation"),
    Fonte("Arco Educação", "greenhouse", "arcoeducacao", chave="greenhouse:arcoeducacao"),
    Fonte("Mobiauto", "greenhouse", "mobiauto", chave="greenhouse:mobiauto"),
    Fonte("ília", "greenhouse", "ilia", chave="greenhouse:ilia"),
    Fonte("Platform Science", "greenhouse", "platformscience", chave="greenhouse:platformscience"),
    Fonte("Arena.im", "greenhouse", "arenaim", chave="greenhouse:arenaim"),
    Fonte("Airbnb", "greenhouse", "airbnb", chave="greenhouse:airbnb"),
    Fonte("Flash", "lever", "flashapp", chave="lever:flashapp"),
    Fonte("Swile", "lever", "swile", chave="lever:swile"),
    Fonte("Neon", "lever", "neon", chave="lever:neon"),
    Fonte("Decolar", "lever", "despegar", chave="lever:despegar"),
    Fonte("Belvo", "ashby", "belvo", chave="ashby:belvo"),
    # Conector SmartRecruiters (só vagas no Brasil; ver conectores.py).
    Fonte("Serasa Experian", "smartrecruiters", "Experian", chave="smartrecruiters:Experian"),
    Fonte("Itaú Unibanco", "smartrecruiters", "ItauUnibanco", chave="smartrecruiters:ItauUnibanco"),
    Fonte("Bosch", "smartrecruiters", "BoschGroup", chave="smartrecruiters:BoschGroup"),
    Fonte("Wise", "smartrecruiters", "Wise", chave="smartrecruiters:Wise"),
    # Lote InHire + Getnet (2026-12-11): rota pública documentada da InHire, uma linha por
    # empresa; Getnet reaproveita o Greenhouse. Inclui quadros sem vaga de Produto hoje.
    Fonte("Getnet", "greenhouse", "getnet", chave="greenhouse:getnet"),
    *[Fonte(nome, "inhire", tenant, chave=f"inhire:{tenant}") for nome, tenant in [
        ("Alelo", "alelo"), ("Nuvemshop", "nuvemshop-tiendanube"), ("Loggi", "loggi"),
        ("Olist", "olist"), ("Webmotors", "webmotors"), ("Neoway", "neoway"),
        ("Sympla", "sympla"), ("Conta Azul", "contaazul"), ("Avenue", "avenue"),
        ("Daki", "daki"), ("Dock", "dock"), ("Livelo", "livelo"), ("Cielo", "cielo"),
        ("QI Tech", "qitech"), ("Dafiti", "dafiti"), ("Enjoei", "enjoei"),
        ("Magazine Luiza", "magalu"), ("Appmax", "appmax"), ("VR", "vr"),
        ("Celcoin", "celcoin"), ("Cora", "cora"), ("Unico", "unico")]],
    # Lote de dezembro (2026-12-16): sondagem de ~600 nomes em 8 sistemas e descoberta por
    # cargo. Quadros oficiais conferidos pelo nome do quadro e pelos locais das vagas; entram
    # os que têm vaga ou time no Brasil (ou remoto LatAm/Américas), mesmo sem vaga de Produto
    # hoje. Ficaram de fora os quadros com quase todo o Produto no exterior. Ver FONTES.md.
    *[Fonte(nome, "greenhouse", slug, chave=f"greenhouse:{slug}") for nome, slug in [
        ("OpenFX", "openfx"), ("Exame", "exame"), ("LumiMeds", "lumimeds"),
        ("CharterUP", "charterup"), ("AE Studio", "aestudio"), ("CodeRoad", "coderoad"),
        ("Arionkoder", "arionkoder"), ("Alpaca", "alpaca")]],
    *[Fonte(nome, "ashby", slug, chave=f"ashby:{slug}") for nome, slug in [
        ("Enter", "enter-ai"), ("PPRO", "ppro"), ("Oscilar", "oscilar"), ("Avra", "avra")]],
    *[Fonte(nome, "lever", slug, chave=f"lever:{slug}") for nome, slug in [
        ("Banco BV", "bv"), ("Oowlish", "oowlish"), ("Remedy Product Studio", "remedyproductstudio")]],
    # Teamtailor: feed RSS documentado. A Swile publica no Lever e no Teamtailor (migração);
    # a mesma vaga nos dois aparece com o aviso de equivalente na tela.
    *[Fonte(nome, "teamtailor", slug, chave=f"teamtailor:{slug}") for nome, slug in [
        ("Loft", "loft"), ("Swile", "swile")]],
    *[Fonte(nome, "inhire", tenant, chave=f"inhire:{tenant}") for nome, tenant in [
        ("Mottu", "mottu"), ("BRQ", "brq"), ("Jeitto", "jeitto"), ("Makasí", "makasi"),
        ("UpFlux", "upflux"), ("Grupo Algar", "algar"), ("Sicredi", "sicredi"),
        ("Banco BS2", "bancobs2"), ("Toro Investimentos", "toroinvestimentos"), ("Vórtx", "vortx"),
        ("Foxbit", "foxbit"), ("Matera", "matera"), ("Transfero", "transfero"), ("CERC", "cerc"),
        ("B3", "b3"), ("Hubla", "hubla"), ("Kiwify", "kiwify"), ("Nomad", "nomadglobal"),
        ("Pier", "pier"), ("Azos", "azos"), ("Pipo Saúde", "piposaude"), ("Mevo", "mevo"),
        ("Sanar", "sanar"), ("Medway", "medway"), ("Orizon", "orizon"), ("Alice", "alice"),
        ("Tera", "tera"), ("AMARO", "amaro"), ("Westwing", "westwing"), ("Frete.com", "frete"),
        ("Quero Passagem", "queropassagem"), ("Omnibees", "omnibees"), ("Housi", "housi"),
        ("Estapar", "estapar"), ("Paytrack", "paytrack"), ("InstaCarro", "instacarro"),
        ("Vammo", "vammo"), ("Nibo", "nibo"), ("Involves", "involves"), ("Neogrid", "neogrid"),
        ("Venturus", "venturus"), ("dti digital", "dtidigital"), ("Objective", "objective"),
        ("South System", "southsystem")]],
    # Remoto internacional (2026-12-23): empresas de fora que têm hoje vaga (de qualquer área)
    # no Brasil, na América Latina ou "de qualquer lugar". Antes ficavam de fora porque a maior
    # parte do Produto delas é no exterior; o critério "exterior_so_remoto" agora barra essa
    # parte. Ver FONTES.md.
    *[Fonte(nome, "greenhouse", slug, chave=f"greenhouse:{slug}") for nome, slug in [
        ("OKX", "okx"), ("Wikimedia Foundation", "wikimedia"), ("Canonical", "canonical"), ("SumUp", "sumup"),
        ("Binance", "binance"), ("Brex", "brex"), ("Adyen", "adyen"), ("Ebury", "ebury"),
        ("Coinbase", "coinbase"), ("Payoneer", "payoneer"), ("Customer.io", "customerio"),
        ("GitLab", "gitlab"), ("Caylent", "caylent"), ("Consensys", "consensys"),
        ("Braze", "braze"), ("Valtech", "valtech")]],
    *[Fonte(nome, "ashby", slug, chave=f"ashby:{slug}") for nome, slug in [
        ("Kraken", "kraken.com"), ("Supabase", "supabase"), ("Hopper", "hopper"), ("ARQ", "arq"),
        ("Decagon", "decagon"), ("Truelogic", "truelogic"), ("TRM Labs", "trm-labs"),
        ("Resend", "resend"), ("Addi", "addi"), ("Simetrik", "simetrik"), ("PostHog", "posthog"),
        ("LatamCent", "latamcent")]],
    *[Fonte(nome, "lever", slug, chave=f"lever:{slug}") for nome, slug in [
        ("Metabase", "metabase"), ("Loadsmart", "loadsmart"), ("Superside", "superside")]],
    # Intermediária: publica para empresas parceiras (a tela avisa "contratante a confirmar").
    # São ~3.700 vagas; "location" é filtro documentado da Lever.
    Fonte("Jobgether", "lever", "jobgether", chave="lever:jobgether", filtro="&location=Brazil"),
    Fonte("Himalayas", "himalayas", "BR", chave="himalayas:BR"),
    # Expansão de 26/12/2026: nomes de quadros achados em índices públicos de endereços (Internet
    # Archive e Common Crawl) e testados na API pública de cada sistema: ~2.500 no Ashby, ~460
    # na InHire, ~1.800 no Lever, ~7.000 no Greenhouse e ~3.800 no Teamtailor. Ver FONTES.md.
    # InHire com vaga de Produto no dia do teste:
    *[Fonte(nome, "inhire", tenant, chave=f"inhire:{tenant}") for nome, tenant in [
        ("180 Seguros", "180seguros"), ("Barte", "barte"), ("Betha Sistemas", "betha"),
        ("Cappta", "cappta"), ("Cubos Tecnologia", "cubos"), ("DB1 Group", "db1"),
        ("Direcional Engenharia", "direcionalengenharia"), ("Eclipseworks", "eclipseworks"),
        ("FacilitaPay", "facilitapay"), ("Familhão", "familhao"), ("Gogroup", "gogroup"),
        ("Growdev", "growdev"), ("Grupo Comolatti", "grupocomolatti"),
        ("Banco Daycoval", "grupodaycoval"), ("Grupo Protege", "grupoprotege"),
        ("SRM", "gruposrm"), ("GX2 Tecnologia", "gx2"), ("hunterstack.io", "hunterstackio"),
        ("ICON Solutions", "iconit"), ("MATH", "mathgroup"), ("Media Hero", "mediahero"),
        ("MJV Innovation", "mjv"), ("Plusoft", "plusoft"), ("Premiersoft", "premiersoft"),
        ("Projectiva", "projectivaholding"), ("QuickSoft", "quicksoft"),
        ("Reclame AQUI", "reclameaqui"), ("Rock Encantech", "rockencantech"), ("Segura", "segura"),
        ("Solfácil", "solfacil"), ("Tinnova", "tinnova"), ("TownSq", "townsq"),
        ("Trampay", "trampay"), ("ValeCard", "valecard"), ("Vertigo Tecnologia", "vertigo"),
        ("wehandle", "wehandle"), ("Zappts", "zappts")]],
    # InHire de tecnologia, finanças, seguros e comércio digital, sem vaga de Produto no dia:
    *[Fonte(nome, "inhire", tenant, chave=f"inhire:{tenant}") for nome, tenant in [
        ("Aarin", "aarin"), ("Alloyal", "alloyal"), ("allu", "allugator"),
        ("Alura e FIAP", "alun"), ("Autopass", "autopass"), ("Auvo", "auvotecnologia"),
        ("Banco Pine", "bancopine"), ("Bankme", "bankme"), ("Bemobi", "bemobi"),
        ("benup", "benup"), ("Bipa", "bipa"), ("Brick", "brick"), ("CAF", "caf"),
        ("CAF", "certta"), ("Car Big Data", "carbigdata"), ("CashMe", "cashme"),
        ("ClickBus", "clickbus"), ("Cobli", "cobli"), ("Conta Simples", "contasimples"),
        ("Contabilizei", "contabilizei"), ("CrediPronto", "credipronto"), ("Crown", "crown"),
        ("CSU Digital", "csu"), ("DealerSpace", "dealerspace"), ("DM", "vocedm"),
        ("Educbank", "educbank"), ("EQI", "eqi"), ("EXA", "exa"), ("Extractta", "extractta"), ("Farmtech", "farmtech"),
        ("FindUP", "findup"), ("Fretadão", "fretadao"), ("Gabriel", "gabriel"),
        ("GCB", "grupogcb"), ("Genyo", "genyo"), ("Grupo Boticário", "grupoboticario"),
        ("i4pro", "i4pro"), ("Icatu Seguros", "icatu"), ("idwall", "idwall"),
        ("Infleet", "infleet"), ("Insider Store", "insiderstore"), ("Justos", "justos"),
        ("Kamino", "kamino"), ("Kanastra", "kanastra"), ("Kobe Apps", "kobe"),
        ("Labi Saúde", "labisaude"), ("Lastlink", "lastlink"), ("Lemon Energia", "lemonenergia"),
        ("Letrus", "letrus"), ("Líber", "liber"), ("Listo", "listo"), ("LiveMode", "livemode"),
        ("Liv Up", "livup"), ("LWSA", "lwsa"), ("Magazine Luiza", "magazineluiza"),
        ("Magazord", "magazord"), ("Mercado Bitcoin", "mb"), ("Monkey", "monkey"),
        ("nstech", "nstech"), ("Núclea", "nuclea"), ("Pottencial", "pottencial"),
        ("Praso", "praso"), ("Pravaler", "pravaler"), ("PX.Center", "pxcenter"),
        ("Qeevo", "qeevo"), ("Qive", "qive"), ("Quero Delivery", "querodelivery"),
        ("RankMyApp", "rankmyapp"), ("Remessa Online", "remessaonline"), ("Rentcars", "rentcars"),
        ("Seazone", "seazone"), ("Skyone", "skyone"), ("Stoque", "stoque"),
        ("SuperFrete", "superfrete"), ("Superlógica", "superlogica"), ("Tarken", "tarken"),
        ("TC", "tc"), ("Telavita", "telavita"), ("Ticket360", "ticket360"), ("Turbi", "turbi"),
        ("Ubots", "ubots"), ("Ume", "ume"), ("V360", "v360"), ("vhsys", "vhsys"),
        ("Vixtra", "vixtra"), ("Vobi", "vobi"), ("VOLL", "govoll"), ("Warren", "warren"),
        ("Wellz by Wellhub", "wellz"), ("Winnin", "winnin"), ("Yampi", "yampi"),
        ("Yandeh", "yandeh"), ("Zig", "zig"), ("AMcom", "amcom"), ("Avivatec", "avivatec"),
        ("DBServices", "dbservices"), ("Deal Group", "deal"), ("e-Core", "ecore"),
        ("EloGroup", "elogroup"), ("Indicium", "indicium"), ("Luby", "luby"), ("Lyncas", "lyncas"),
        ("NAVA", "nava"), ("Peers", "peers"), ("Platform Builders", "platformbuilders"), ("TQI", "tqi"),
        ("Zallpy", "zallpy")]],
    # De fora, com vaga (de qualquer área) no Brasil, na América Latina ou de qualquer lugar:
    *[Fonte(nome, "greenhouse", slug, chave=f"greenhouse:{slug}") for nome, slug in [
        ("Intercom", "intercom"), ("Axon", "axon"), ("Enveritas", "enveritas"),
        ("DoorDash", "doordashinternational"), ("Coforge", "encora10"), ("Capco", "capco"),
        ("Enforce", "enforce"), ("Incognia", "incognia"), ("Agilize", "agilize"),
        ("Kunumi", "kunumi"), ("Sezzle", "sezzle"), ("Navan", "tripactions"),
        ("Riskified", "riskified"), ("Verifone", "verifone"), ("Ripple", "ripple"),
        ("Bybit", "bybit"), ("Miro", "realtimeboardglobal"), ("Fever", "feverup"),
        ("Amplemarket", "amplemarket"), ("Cision", "cision"), ("Appnovation", "appnovation"),
        ("Syndigo", "syndigo"), ("Taboola", "taboola"), ("dunnhumby", "dunnhumby"),
        ("Modus Create", "moduscreate"), ("Nimble Gravity", "nimblegravity"),
        ("SecurityScorecard", "securityscorecard"), ("OpenMined", "openmined"),
        ("DoiT", "doitintl")]],
    *[Fonte(nome, "ashby", slug, chave=f"ashby:{slug}") for nome, slug in [
        ("Mural Pay", "careers.mural"), ("Sensor Tower", "sensor-tower"),
        ("ClickHouse", "clickhouse"), ("Trust Wallet", "trust-wallet"), ("Ava Labs", "ava-labs"),
        ("Nomic Foundation", "nomic.foundation"), ("Skydropx", "skydropx"),
        ("Doctoralia", "doctoralia-brasil"), ("Docplanner", "docplanner"),
        ("Articul8", "articul8"), ("Taktile", "taktile"), ("Trustly", "trustly"),
        ("Amplitude", "amplitude"), ("Constructor", "constructor"), ("Hostinger", "hostinger"),
        ("UiPath", "uipath"), ("Aplazo", "aplazo"), ("Paymentology", "paymentology"),
        ("Manychat", "manychat"), ("Snyk", "snyk"), ("DuckDuckGo", "duck-duck-go"),
        ("RevenueCat", "revenuecat"), ("Circle.so", "circle"), ("Oneleet", "oneleet"),
        ("Clipboard Health", "clipboard"), ("Oyster", "oyster"), ("Toku", "toku"),
        ("Voldex", "voldex"), ("Optery", "optery"), ("Mimica", "mimica"), ("adjoe", "adjoe"),
        ("HappyRobot", "happyrobot.ai"), ("Aleph", "aleph"), ("Flex", "flex"), ("Fonio", "fonio"),
        ("Clutch", "withclutch"), ("Nivoda", "nivoda"), ("ElevenLabs", "elevenlabs")]],
    *[Fonte(nome, "lever", slug, chave=f"lever:{slug}") for nome, slug in [
        ("Distru", "distru"), ("DEUNA", "deuna"), ("Okendo", "okendo"),
        ("ActiveCampaign", "activecampaign"), ("Veritran", "veritran"), ("BlaBlaCar", "blablacar"),
        ("Lalamove", "lalamove"), ("Toptal", "toptal"), ("Nium", "nium"),
        ("Anchorage Digital", "anchorage"), ("Fanatee", "fanatee"), ("doola", "doola"),
        ("VRChat", "vrchat")]],
    *[Fonte(nome, "teamtailor", slug, chave=f"teamtailor:{slug}") for nome, slug in [
        ("Leroy Merlin", "leroymerlinbrasil"), ("Keyrus", "keyrusgroup"),
        ("Search Atlas", "searchatlas.na"), ("Sinch", "sinchgroup"), ("Ripio", "ripio"),
        ("Marvik", "marvik.na"), ("edrone", "edrone"), ("Moove", "mooveafrica"),
        ("Crystal Intelligence", "crystalintelligence"), ("Insense", "insense.na")]],
    # Expansão de 28/12/2026: nomes de empresas brasileiras e clientes que a própria InHire divulga
    # em carreira.inhire.com.br, testados na API pública de cada sistema. Ver FONTES.md.
    # Com vaga de Produto no dia do teste:
    *[Fonte(nome, "inhire", slug, chave=f"inhire:{slug}") for nome, slug in [
        ("byx", "byx"), ("Clarke Energia", "clarke"), ("DEEP ESG", "deepesg"),
        ("Elevor", "elevor"), ("InHire", "carreiras"), ("Scanntech", "scanntech"),
        ("Seguros SURA", "segurossura"), ("Suflex", "suflex"), ("Takeat", "takeat"),
        ("Tech6 Group", "tech6group")]],
    Fonte("EVEN", "ashby", "even", chave="ashby:even"),
    # Tecnologia, consultoria, finanças, seguros, educação e comércio digital, sem Produto no dia:
    Fonte("Elo", "greenhouse", "elo", chave="greenhouse:elo"),
    Fonte("Stark Bank", "lever", "starkbank", chave="lever:starkbank"),
    Fonte("Zippi", "lever", "zippi", chave="lever:zippi"),
    *[Fonte(nome, "inhire", slug, chave=f"inhire:{slug}") for nome, slug in [
        ("7COMm", "7comm"), ("Acessórias", "acessorias"), ("Aiko", "aiko"),
        ("Akad Seguros", "akadseguros"), ("Allintra", "allintra"), ("alt.bank", "altbank"),
        ("AltoQi", "altoqi"), ("Amigo Tech", "amigotech"), ("Aprix", "aprix"),
        ("ASC Solutions", "ascsolutions"), ("Asper", "asper"),
        ("Atlas Technologies", "atlastechnol"), ("Atlântico", "atlantico"),
        ("Autoglass", "autoglass"), ("Axenya", "axenya"), ("B2", "b2"),
        ("Banco Toyota", "bancotoyota"), ("BEE4", "bee4"), ("BHub", "bhub"),
        ("Bilheteria Digital", "bilheteriadigital"), ("Bionexo", "bionexo"),
        ("Bradesco", "bradesco"), ("Brasil Paralelo", "brasilparalelo"),
        ("Brasoftware", "brasoftware"), ("Bridge & Co.", "bridge"), ("Brivia", "brivia"),
        ("BTO", "bto"), ("Cardápio Web", "cardapioweb"), ("Caveo", "caveo"),
        ("Ceisc", "ceisc"), ("Cinga", "cinga"), ("Clavis", "clavis"),
        ("Clínica Experts", "clinicaexperts"), ("Coaktion", "coaktion"),
        ("CondoConta", "condoconta"), ("Construmarket", "construmarket"),
        ("CRM Bonus", "crmbonus"), ("CSP Tech", "csptech"), ("CTA Smart", "link2pump"),
        ("CTC", "ctctech"), ("Datacrazy", "datacrazy"), ("Datanomik", "datanomik"),
        ("Dataside", "dataside"), ("Dati", "dati"), ("Dattos", "dattos"),
        ("Deloitte", "deloitte"), ("Digix", "digix"), ("Doity", "doity"),
        ("DOT Group", "dotgroup"), ("DP6", "dp6"), ("Econodata", "econodata"),
        ("Eleflow", "eleflow"), ("Envolti", "envolti"), ("Escola Conquer", "escolaconquer"),
        ("Esfera Energia", "esferaenergia"), ("Essence", "essenceit"), ("EVEO", "eveo"),
        ("Exati", "exati"), ("Excelsior Seguros", "excelsiorseguros"),
        ("Expert Integrado", "expertintegrado"), ("Extreme Digital Solutions", "extremegroup"),
        ("Facilita", "appfacilita"), ("Finlândia Seguros", "finlandiaseguros"),
        ("FURIA", "furia"), ("Genialcare", "genialcare"), ("Go Bravo", "gobravo"),
        ("GoCache", "gocache"), ("Grupo 3C", "3cplusnow"), ("Grupo Ecx", "ecx"),
        ("Grupo Primo", "grupoprimo"), ("Grupo SBF", "gruposbf"),
        ("Grupo Sifra", "gruposifra"), ("GuiaInvest", "grupoguiainvest"),
        ("Hero Seguros", "heroseguros"), ("Holy Learning", "holy-learning"),
        ("iMile", "imile"), ("Inteli", "inteli"), ("InterOp", "interop"),
        ("Inventa", "inventaunlock"), ("InvestSmart", "investsmart"), ("IORQ", "iorq"),
        ("IPNET by Vivo", "ipnet"), ("Iteris", "iteris"), ("ITS Group", "itsgroup"),
        ("Jaé", "jae"), ("JOTA", "jota"), ("Jump", "jump"),
        ("Juntos Somos Mais", "juntossomosmais"), ("Keyworks", "keyworks"),
        ("Knewin", "knewin"), ("KPMG", "kpmg"), ("LabWare", "labwarebrasil"),
        ("Livance", "livance"), ("Log Lab", "loglabdigital"), ("M7", "multi7"),
        ("MAG Seguros", "magseguros"), ("match.mt", "match-mt"), ("mazzatech", "mazzatech"),
        ("Mblabs", "mblabs"), ("Mereo", "mereo"), ("Mesha", "mesha"),
        ("MK Solutions", "mksolutions"), ("Monest", "monest"), ("Monte Bravo", "montebravo"),
        ("MSB Tecnologia", "msbtecnologia"), ("Mundiale", "mundiale"), ("Musa", "musa"),
        ("Namu", "namu"), ("Neo Crédito", "neocredito"), ("Nexxto", "nexxto"), ("Npu", "npu"),
        ("Nuvidio", "nuvidio"), ("Octafy", "octafy"), ("Ollie", "ollie"),
        ("Ouribank", "ouribank"), ("Outsera", "outsera"), ("Paipe", "paipe"),
        ("Pilar", "pilar"), ("Pitang", "pitang"), ("Poliedro Educação", "poliedroeducacao"),
        ("Porter", "portergroup"), ("Portofino", "pmfo"), ("Prime Control", "primecontrol"),
        ("Principia", "principia"), ("Procfit", "procfit"), ("Programmers", "programmers"),
        ("Quartavia", "quartavia"), ("Questor", "questores"), ("Raro Labs", "rarolabs"),
        ("RD Saúde", "raiadrogasil"), ("Rentbrella", "rentbrella"),
        ("Rhitmo Tech", "rhitmotech"), ("Safeweb", "safeweb"), ("Sallve", "sallve"),
        ("Samsung SDS", "samsung"), ("Sancor Seguros", "sancorsegurosbrasil"),
        ("Sephora", "sephora"), ("Seventh", "seventh"), ("SharePrime", "shareprime"),
        ("Shopee", "shopee"), ("Sincra", "sincra"), ("Softvaro", "softvaro"),
        ("Solutis", "solutis"), ("Somus Capital", "somuscapital"), ("SPS Group", "spsgroup"),
        ("Stays", "stays"), ("SuaQuadra", "suaquadra"), ("Superbid", "superbid"),
        ("SVN Investimentos", "svninvestimentos"), ("SysMap", "sysmap"),
        ("Tempest", "tempest"), ("Trackfy", "trackfy"), ("Trinca", "trinca"),
        ("Trinks", "trinks"), ("Tripla", "tripla"), ("TrueChange", "truechange"),
        ("Twygo", "twygo"), ("Unico Skill", "unicoskill"), ("Uninter", "uninter"),
        ("Unitech", "unitech"), ("V8 Tech", "v8tech"), ("Vinta", "vinta"),
        ("Virtueyes", "virtueyes"), ("Vitru Educação", "vitru"), ("Voiter", "voiter"),
        ("Way2", "way2"), ("Wevy", "wevy-cloud"), ("Woba", "woba"), ("Wtime", "wtime"),
        ("Zerezes", "zerezes"), ("Zetadados", "zetadados"), ("Ável", "avel")]],
    # Pedido da pessoa (2026-12-28): portais próprios. O Google publica um feed; Uber, Mercado
    # Livre e Coca-Cola, o mapa do site com os dados de cada vaga (mapas.py). Só vagas no Brasil.
    Fonte("Google", "google", "google", chave="google:google"),
    Fonte("Uber", "uber", "uber", chave="uber:uber"),
    Fonte("Mercado Livre", "eightfold", "mercadolibre", chave="eightfold:mercadolibre",
          filtro="?domain=mercadolibre.com"),
    Fonte("Coca-Cola", "workday", "coke.wd1.myworkdayjobs.com/coca-cola-careers",
          chave="workday:coke.wd1.myworkdayjobs.com/coca-cola-careers"),
    Fonte("FEMSA", "smartrecruiters", "FEMSA", chave="smartrecruiters:FEMSA"),
    Fonte("4dayweek", "4dayweek", "Brazil", chave="4dayweek:Brazil"),
]

# Nome que os agregadores usam para uma empresa que está na lista com outro nome.
OUTROS_NOMES = {"smartrecruiters:Experian": "Experian"}

# Fim de nome que não distingue empresas: "Nubank Brasil" e "Nubank S.A." são o Nubank.
_RE_FIM_DO_NOME = re.compile(r"(?: (?:do brasil|brasil|brazil|s a|sa|ltda|inc|llc|eireli))+$")


def nome_da_empresa(nome):
    """Nome para comparar o agregador com os quadros próprios da lista."""
    nome = normalizar(nome)
    return _RE_FIM_DO_NOME.sub("", nome) or nome


COLUNAS = ["nova", "empresa", "id_vaga", "cargo", "localidade", "remoto_explicito", "link",
           "modalidade"]


def buscar_json(url, timeout=20, cabecalhos=None):
    """Baixa um JSON. Lança exceção em qualquer falha. cabecalhos: extras exigidos pela
    documentação da fonte (ex.: X-Tenant da InHire)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "agente-vagas-prototipo/0.1", "Accept": "application/json",
                      **(cabecalhos or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def buscar_texto(url, timeout=20):
    """Baixa um feed (RSS/XML) como texto. Lança exceção em qualquer falha."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "agente-vagas-prototipo/0.1",
                      "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(5_000_000).decode("utf-8", "replace")


LIMITE_GRANDE = 60_000_000  # o feed do Google tem ~15 MB
PASTA_MAPAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache_mapas")  # fora do Git


def buscar_pagina(url, timeout=30, limite=LIMITE_GRANDE):
    """Baixa uma página, um mapa do site ou um feed grande, compactado quando o site aceita.
    Passar do limite é erro: meia resposta pareceria vaga encerrada."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "agente-vagas-prototipo/0.1", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        corpo = resp.read(limite + 1)
        if resp.headers.get("Content-Encoding") == "gzip":
            corpo = zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(corpo, limite + 1)
    if len(corpo) > limite:
        raise ValueError("resposta maior que o limite de leitura")
    return corpo.decode("utf-8", "replace")


def buscar_fonte(fonte):
    """Busca a resposta bruta de uma fonte na API oficial da plataforma dela.
    Plataforma paginada (SmartRecruiters, Teamtailor) junta as páginas no próprio conector;
    feed RSS (Teamtailor) vem como texto e o conector faz a leitura; portal lido pelo mapa do
    site abre as páginas de vaga que ainda não leu (mapas.py)."""
    conector = conectores.CONECTORES[fonte.plataforma]
    if conector.get("mapa"):
        return mapas.buscar(fonte, buscar_pagina, PASTA_MAPAS)
    if conector.get("grande"):
        return buscar_pagina(fonte.url)
    baixar = buscar_texto if conector.get("texto") else buscar_json
    paginar = conector.get("buscar")
    return paginar(fonte, baixar) if paginar else baixar(fonte.url)


def falha_passageira(exc):
    """Erro do servidor (5xx) ou demora: vale uma segunda tentativa. Bloqueio (403, 429) e
    quadro inexistente (404), não."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)


def descrever_erro(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(exc, urllib.error.URLError):
        return f"rede: {exc.reason}"
    if isinstance(exc, json.JSONDecodeError):
        return "resposta não é JSON válido"
    return f"{type(exc).__name__}: {exc}"


CONSULTAS_EM_PARALELO = 12  # ~570 fontes; ver FONTES.md
ESPERA_NOVA_TENTATIVA = 2  # segundos


def coletar(fontes, buscar=buscar_fonte):
    """Busca cada fonte de forma independente: a falha de uma não derruba as outras.

    buscar(fonte) devolve a resposta bruta; o conector da plataforma a converte.
    Retorna (vagas, relatorio). Cada item do relatório descreve uma fonte:
    {empresa, token (= chave da fonte), plataforma, ok, total, incompletas, erro}.
    """
    fontes = list(fontes)

    def baixar(fonte):
        for ultima in (False, True):
            try:
                return buscar(fonte), None
            except Exception as exc:  # noqa: BLE001 - reportado abaixo, como antes
                if ultima or not falha_passageira(exc):
                    return None, exc
                time.sleep(ESPERA_NOVA_TENTATIVA)

    # As consultas correm em paralelo (cada uma é um GET independente); a leitura e o
    # relatório seguem a ordem das fontes, como antes.
    with ThreadPoolExecutor(max_workers=max(1, min(CONSULTAS_EM_PARALELO, len(fontes)))) as ex:
        respostas = list(ex.map(baixar, fontes))
    diretas = {nome_da_empresa(f.empresa) for f in fontes
               if not conectores.CONECTORES[f.plataforma].get("agregador")}
    diretas |= {nome_da_empresa(OUTROS_NOMES[f.chave]) for f in fontes if f.chave in OUTROS_NOMES}
    de_agregador = set()  # (empresa, cargo) já trazidos por um agregador anterior
    vagas, relatorio = [], []
    for fonte, (dados, erro_busca) in zip(fontes, respostas):
        item = {"empresa": fonte.empresa, "token": fonte.chave, "plataforma": fonte.plataforma,
                "ok": False, "total": 0, "incompletas": 0, "erro": None}
        try:
            if erro_busca is not None:
                raise erro_busca
            vagas_da_fonte, total, incompletas = conectores.ler(fonte, dados)
        except Exception as exc:  # noqa: BLE001 - queremos reportar qualquer falha
            item["erro"] = descrever_erro(exc)
            relatorio.append(item)
            continue
        if conectores.CONECTORES[fonte.plataforma].get("agregador"):
            # Empresa com quadro próprio na lista vem de lá, com o link oficial: aqui repetiria.
            vagas_da_fonte = [v for v in vagas_da_fonte if nome_da_empresa(v["empresa"]) not in diretas]
            # Dois agregadores trazem a mesma vaga com IDs diferentes: fica a do primeiro da lista.
            repetidas = de_agregador
            de_agregador = de_agregador | {(normalizar(v["empresa"]), normalizar(v["cargo"]))
                                           for v in vagas_da_fonte}
            vagas_da_fonte = [v for v in vagas_da_fonte
                              if (normalizar(v["empresa"]), normalizar(v["cargo"])) not in repetidas]
        for v in vagas_da_fonte:
            v["fonte"] = fonte.chave  # fonte + ID identificam a vaga na fila da tela
        vagas.extend(vagas_da_fonte)
        item.update(ok=True, total=total, incompletas=incompletas)
        relatorio.append(item)
    return vagas, relatorio


def remoto_explicito(vaga):
    return classificar_remoto(vaga["localidade"], vaga.get("modalidade"))


def processar(vagas, somente_remoto=False):
    """Aplica filtro de Produto, filtro opcional de remoto e deduplicação."""
    produto = [v for v in vagas if eh_vaga_de_produto(v["cargo"])]
    if somente_remoto:
        produto = [v for v in produto if remoto_explicito(v) == "sim"]
    return deduplicar(produto)


def eh_nova(vaga, chaves_novas):
    return (vaga["empresa"], str(vaga["id"])) in chaves_novas


def escrever_csv(caminho, vagas, chaves_novas=frozenset(), avaliacoes=None):
    """avaliacoes: lista paralela a vagas (aderencia.avaliar) ou None (sem --criterios).

    Sem avaliações, o CSV é exatamente o de antes (as colunas de aderência nem aparecem).
    """
    # utf-8-sig: o Excel no Windows abre os acentos corretamente.
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS + (aderencia.COLUNAS_ADERENCIA if avaliacoes is not None else []))
        for i, v in enumerate(vagas):
            linha = [
                "sim" if eh_nova(v, chaves_novas) else "não",
                v["empresa"], v["id"], v["cargo"], v["localidade"],
                remoto_explicito(v),
                v["link"],
                v.get("modalidade") or "",  # vazio = a fonte não declarou
            ]
            if avaliacoes is not None:
                linha += aderencia.colunas_csv(avaliacoes[i])
            w.writerow(linha)


def avaliar_aderencia(vagas, criterios):
    """Avalia cada vaga e calcula a ordem de preparo. Retorna (avaliacoes, candidatas)."""
    pares = [(v, aderencia.avaliar(v, remoto_explicito(v), criterios)) for v in vagas]
    candidatas = aderencia.ordenar(pares)
    return [a for _, a in pares], candidatas


def imprimir_preparo(candidatas, total, out=None, limite=10):
    """Lista "Preparar primeiro" (stdout). Pendências não impedem o "sim"."""
    out = out or sys.stdout
    print(f"\n=== Preparar primeiro ({len(candidatas)} de {total} valem candidatura; "
          f"top {min(limite, len(candidatas))}) ===", file=out)
    for v, a in candidatas[:limite]:
        sinais = ", ".join(s["dominio"] for s in a["sinais"]) or "nenhum"
        print(f"{a['ordem']}. {v['empresa']} | {v['cargo']} | força {a['forca']}\n"
              f"   sinais para conferir: {sinais}\n"
              f"   bônus: {', '.join(a['bonus']) or 'nenhum'}\n"
              f"   pendências: {'; '.join(a['pendencias']) or 'nenhuma'}\n"
              f"   {v['link']}", file=out)
    if total > len(candidatas):
        print(f"{total - len(candidatas)} vaga(s) com 'não' (motivo na coluna vale_candidatar do CSV).",
              file=out)


def _data(iso):
    return iso[:16].replace("T", " ") if iso else "?"


def descrever_situacao(s, novas_produto):
    if s["tipo"] == novidades.INICIAL:
        return (f"referência inicial salva ({s['vagas_na_referencia']} vagas); "
                "nada marcado como novo nesta primeira consulta")
    if s["tipo"] == novidades.COMPARADA:
        return (f"comparado com a consulta de {_data(s['desde'])}: "
                f"{s['novas_no_board']} vagas novas no board, {novas_produto} de Produto")
    if s["tipo"] == novidades.PRESERVADA:
        return f"referência anterior preservada (consulta de {_data(s['desde'])})"
    if s["tipo"] == novidades.VAZIA_SUSPEITA:
        return (f"referência anterior preservada (consulta de {_data(s['desde'])}, "
                f"{s['vagas_na_referencia']} vagas); resposta vazia ignorada")
    return "ainda sem referência; será criada na próxima consulta bem-sucedida"


def imprimir_relatorio(relatorio, vagas_finais, duplicadas, caminho, situacao,
                       chaves_novas, caminho_estado, out=None):
    # Resolve sys.stderr na hora da chamada (um padrão "out=sys.stderr" seria fixado
    # na importação do módulo e ignoraria redirecionamentos feitos depois).
    out = out or sys.stderr
    print("\n=== Relatório por fonte ===", file=out)
    for r in relatorio:
        da_fonte = [v for v in vagas_finais if v.get("fonte", r["token"]) == r["token"]
                    and ("fonte" in v or v["empresa"] == r["empresa"])]
        novas_produto = sum(1 for v in da_fonte if eh_nova(v, chaves_novas))
        s = situacao[r["token"]]
        if s["tipo"] == novidades.VAZIA_SUSPEITA:
            print(f"[AVISO] {r['empresa']} ({r['token']}): respondeu com 0 vagas válidas, "
                  f"mas a última consulta válida tinha {s['vagas_na_referencia']}", file=out)
        elif r["ok"]:
            extra = f", {r['incompletas']} ignoradas por dados incompletos" if r["incompletas"] else ""
            print(f"[OK]    {r['empresa']} ({r['token']}): {r['total']} vagas lidas, "
                  f"{len(da_fonte)} de Produto no CSV{extra}", file=out)
        else:
            print(f"[FALHA] {r['empresa']} ({r['token']}): {r['erro']}", file=out)
        print(f"        {descrever_situacao(s, novas_produto)}", file=out)
    print(f"Duplicatas removidas (empresa+ID): {duplicadas}", file=out)
    print(f"CSV: {caminho} ({len(vagas_finais)} vagas)", file=out)
    print(f"Referência: {caminho_estado}", file=out)
    problemas = fontes_com_problema(relatorio, situacao)
    if problemas:
        print(f"ATENÇÃO: {len(problemas)} de {len(relatorio)} fonte(s) falharam ou vieram "
              "vazias; o CSV está INCOMPLETO.", file=out)


def fontes_com_problema(relatorio, situacao):
    """Fontes que falharam OU responderam vazias sem motivo aparente."""
    return [r for r in relatorio
            if not r["ok"] or situacao[r["token"]]["tipo"] == novidades.VAZIA_SUSPEITA]


def imprimir_novas(vagas_finais, situacao, chaves_novas, out=None):
    """Lista separada das vagas novas de Produto (no stdout, para poder redirecionar)."""
    out = out or sys.stdout
    novas = [v for v in vagas_finais if eh_nova(v, chaves_novas)]
    print(f"\n=== Vagas novas de Produto ({len(novas)}) ===", file=out)
    if not any(s["tipo"] == novidades.COMPARADA for s in situacao.values()):
        print("Nenhuma fonte tinha referência anterior: nada a comparar nesta execução.", file=out)
        return
    if not novas:
        print("Nenhuma vaga nova de Produto desde a última consulta.", file=out)
    for v in novas:
        print(f"- {v['empresa']} | {v['cargo']} | {v['localidade'] or 'sem localidade'}\n"
              f"  {v['link']}", file=out)


def agora_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


class ExtrasNaoGravados(Exception):
    """Um arquivo extra (resumo, fila da tela) não pôde ser gravado. A referência não foi salva."""


def executar(caminho_estado, caminho_csv, criterios=None, buscar=buscar_fonte, fontes=None,
             agora=None, somente_remoto=False, gravar_extras=None):
    """O motor inteiro, usado pela linha de comando e pela tela local.

    Lê a referência (pode lançar novidades.EstadoInvalido, antes de qualquer consulta),
    coleta, filtra, avalia, grava o CSV, chama gravar_extras(resultado) e só então salva a
    referência. Se gravar_extras falhar com OSError, lança ExtrasNaoGravados e a referência
    fica como estava: as vagas novas continuam novas na próxima tentativa.
    """
    estado = novidades.carregar_estado(caminho_estado)
    vagas, relatorio = coletar(FONTES if fontes is None else fontes, buscar)
    agora = agora or agora_iso()  # o mesmo horário na referência, no resumo e na fila
    chaves_novas, novo_estado, situacao = novidades.comparar(vagas, relatorio, estado, agora)
    finais, duplicadas = processar(vagas, somente_remoto)
    avaliacoes, candidatas = (avaliar_aderencia(finais, criterios) if criterios is not None
                              else (None, None))
    escrever_csv(caminho_csv, finais, chaves_novas, avaliacoes)
    resultado = {"finais": finais, "duplicadas": duplicadas, "avaliacoes": avaliacoes,
                 "candidatas": candidatas, "chaves_novas": chaves_novas,
                 "relatorio": relatorio, "situacao": situacao, "agora": agora}
    if gravar_extras is not None:
        try:
            gravar_extras(resultado)
        except OSError as exc:
            raise ExtrasNaoGravados(str(exc)) from exc
    if novo_estado != estado:
        novidades.salvar_estado(caminho_estado, novo_estado)
    return resultado


def main(argv=None, buscar=buscar_fonte, agora=None, fontes=None):
    """fontes: lista de Fonte (padrão: FONTES). Os testes passam respostas locais em buscar."""
    p = argparse.ArgumentParser(description="Gera CSV de vagas de Produto das empresas cadastradas em FONTES (ver FONTES.md) via APIs públicas.")
    p.add_argument("--saida", default="vagas_produto.csv", help="caminho do CSV (padrão: vagas_produto.csv)")
    p.add_argument("--estado", default="estado_vagas.json",
                   help="arquivo de referência para detectar vagas novas (padrão: estado_vagas.json)")
    p.add_argument("--somente-remoto", action="store_true",
                   help="manter só vagas cuja localidade diz explicitamente remoto/remote")
    p.add_argument("--criterios", default=None,
                   help="JSON de critérios pessoais (ex.: perfil/criterios.json). Sem ele, "
                        "não há colunas de aderência. Formato: criterios.exemplo.json")
    p.add_argument("--resumo", default=None,
                   help="grava um resumo legível com até 5 vagas para preparar (ex.: "
                        "resumo_vagas.md). Exige --criterios.")
    args = p.parse_args(argv)

    if args.resumo and not args.criterios:
        print("[ERRO] --resumo precisa de --criterios (o resumo usa a ordem de preparo).\n"
              "Nada foi alterado.", file=sys.stderr)
        return 4

    # Critérios também são lidos ANTES da rede: se estiverem errados, nada é tocado.
    criterios = None
    if args.criterios:
        try:
            criterios = aderencia.carregar_criterios(args.criterios)
        except aderencia.CriteriosInvalidos as exc:
            print(f"[ERRO] critérios inválidos: {exc}\nNada foi alterado.", file=sys.stderr)
            return 4

    # O resumo é gravado ANTES da referência (dentro de executar): se a gravação falhar, a
    # referência fica como estava e as vagas novas continuam novas na próxima tentativa.
    def gravar_resumo(r):
        resumo.gravar_resumo(args.resumo, resumo.montar_resumo(
            r["finais"], r["avaliacoes"], r["candidatas"], r["chaves_novas"],
            r["relatorio"], r["situacao"], r["agora"], args.saida))

    # A referência é lida ANTES da rede: se estiver corrompida, paramos sem tocar em nada.
    try:
        r = executar(args.estado, args.saida, criterios, buscar, fontes, agora,
                     args.somente_remoto, gravar_resumo if args.resumo else None)
    except novidades.EstadoInvalido as exc:
        print(f"[ERRO] referência inválida: {exc}\n"
              "Nada foi alterado. Corrija ou renomeie o arquivo para recriar a referência.",
              file=sys.stderr)
        return 3
    except ExtrasNaoGravados as exc:
        print(f"[ERRO] não foi possível gravar o resumo em {args.resumo}: {exc}\n"
              "A referência de vagas novas NÃO foi atualizada; rode de novo.",
              file=sys.stderr)
        return 5
    finais, candidatas, relatorio = r["finais"], r["candidatas"], r["relatorio"]
    situacao, chaves_novas = r["situacao"], r["chaves_novas"]
    imprimir_relatorio(relatorio, finais, r["duplicadas"], args.saida, situacao,
                       chaves_novas, args.estado)
    if args.resumo:
        print(f"Resumo: {args.resumo}", file=sys.stderr)
    imprimir_novas(finais, situacao, chaves_novas)
    if criterios is not None:
        imprimir_preparo(candidatas, len(finais))

    # Resposta vazia suspeita conta como problema, igual a uma falha.
    ok = len(relatorio) - len(fontes_com_problema(relatorio, situacao))
    if ok == len(relatorio):
        return 0
    # 1 = parcial, 2 = todas com problema, 3 = referência inválida, 4 = critérios inválidos,
    # 5 = resumo não gravado (referência não atualizada)
    return 1 if ok else 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    sys.exit(main())
