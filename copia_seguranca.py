"""Cópia de segurança dos dados que ficam fora do Git (fila, perfil, currículos, respostas).

Uso:  python copia_seguranca.py                              # faz uma cópia agora
      python copia_seguranca.py --conferir ARQUIVO.zip       # relê e confere cada arquivo
      python copia_seguranca.py --restaurar ARQUIVO.zip --para PASTA_VAZIA

Os destinos ficam em perfil/copia_seguranca.json (fora do Git): {"destinos": ["C:/..."], "manter": 14}.
Sem esse arquivo, nada é copiado. O lote do dia faz uma cópia por dia antes de atualizar a fila.

Cada cópia é um .zip novo, relido depois de gravado. As antigas saem do destino só quando há
mais de "manter", e só arquivos com o nome que este programa dá. Restaurar nunca escreve por
cima: a pasta escolhida precisa estar vazia. O .zip não tem senha: guarde-o onde só você acessa.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime

RAIZ = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join("perfil", "copia_seguranca.json")
MANTER = 14
PASTAS = ("perfil", "exportacoes")
ARQUIVOS = ("fila_status.json", "estado_vagas.json", "vagas_produto.csv", "exportacoes_estado.json",
            "negativas_estado.json", "negativas_entrada.json", "negativas_relatorio.md", "resumo_vagas.md")
INDICE = "indice_sha256.json"
_NOME = re.compile(r"^agente-de-vagas-(\d{4}-\d{2}-\d{2})-\d{6}\.zip$")


class CopiaInvalida(Exception):
    """Configuração, arquivo ou destino que não dá para usar."""


def carregar_config(raiz):
    """{"destinos": [...], "manter": N}, ou None se a pessoa ainda não configurou."""
    caminho = os.path.join(raiz, CONFIG)
    if not os.path.exists(caminho):
        return None
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
        destinos, manter = dados["destinos"], dados.get("manter", MANTER)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CopiaInvalida(f"{CONFIG} inválido: {exc}") from exc
    if not isinstance(destinos, list) or not destinos or not all(isinstance(d, str) and os.path.isabs(d) for d in destinos):
        raise CopiaInvalida(f"{CONFIG}: 'destinos' precisa de pelo menos um caminho completo")
    if isinstance(manter, bool) or not isinstance(manter, int) or manter < 2:
        raise CopiaInvalida(f"{CONFIG}: 'manter' precisa ser um número a partir de 2")
    return {"destinos": destinos, "manter": manter}


def listar(raiz):
    """Caminhos relativos (com /) de tudo que entra na cópia."""
    achados = [n for n in ARQUIVOS if os.path.isfile(os.path.join(raiz, n))]
    for pasta in PASTAS:
        for atual, _, nomes in os.walk(os.path.join(raiz, pasta)):
            achados += [os.path.relpath(os.path.join(atual, n), raiz).replace(os.sep, "/")
                        for n in nomes if not n.endswith(".tmp")]
    return sorted(achados)


def copias(destino):
    """Cópias feitas por este programa no destino, da mais antiga para a mais nova."""
    return sorted(n for n in os.listdir(destino) if _NOME.match(n)) if os.path.isdir(destino) else []


def fazer(raiz, destino, agora, manter=MANTER):
    """Grava e confere uma cópia nova. Devolve (caminho, quantos_arquivos, cópias_removidas)."""
    real, raiz_real = (os.path.normcase(os.path.realpath(p)) for p in (destino, raiz))
    if real == raiz_real or real.startswith(raiz_real + os.sep):
        raise CopiaInvalida("o destino fica dentro do projeto; escolha uma pasta fora dele")
    arquivos = listar(raiz)
    if not arquivos:
        raise CopiaInvalida("nenhum dado local para copiar")
    os.makedirs(destino, exist_ok=True)
    final = os.path.join(destino, f"agente-de-vagas-{agora:%Y-%m-%d-%H%M%S}.zip")
    parcial, indice = final + ".tmp", {}
    try:
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            for nome in arquivos:
                with open(os.path.join(raiz, nome), "rb") as f:
                    dados = f.read()
                indice[nome] = hashlib.sha256(dados).hexdigest()
                z.writestr(nome, dados)
            z.writestr(INDICE, json.dumps(indice, ensure_ascii=False, indent=1))
        conferir(parcial)
        os.replace(parcial, final)
    except BaseException:
        if os.path.exists(parcial):
            os.remove(parcial)
        raise
    sobra = copias(destino)[:-manter]
    for nome in sobra:
        os.remove(os.path.join(destino, nome))
    return final, len(arquivos), len(sobra)


def conferir(caminho):
    """Relê a cópia e compara cada arquivo com o índice. Devolve quantos conferiu."""
    try:
        with zipfile.ZipFile(caminho) as z:
            indice = json.loads(z.read(INDICE))
            nomes = set(z.namelist()) - {INDICE}
            errados = [n for n in indice if n not in nomes or hashlib.sha256(z.read(n)).hexdigest() != indice[n]]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise CopiaInvalida(f"cópia ilegível: {exc}") from exc
    if errados or nomes != set(indice):
        raise CopiaInvalida(f"cópia com arquivos diferentes do índice: {errados or sorted(nomes ^ set(indice))}")
    return len(indice)


def restaurar(caminho, pasta):
    """Abre a cópia numa pasta vazia. Devolve quantos arquivos gravou."""
    total = conferir(caminho)
    if os.path.isdir(pasta) and os.listdir(pasta):
        raise CopiaInvalida("a pasta de destino não está vazia")
    base = os.path.realpath(pasta)
    with zipfile.ZipFile(caminho) as z:
        for nome in z.namelist():
            if not os.path.realpath(os.path.join(base, nome)).startswith(base + os.sep):
                raise CopiaInvalida(f"nome de arquivo suspeito na cópia: {nome}")
        z.extractall(base, [n for n in z.namelist() if n != INDICE])
    return total


def diaria(raiz, agora):
    """Uma cópia por dia em cada destino configurado. Devolve mensagens; nunca levanta erro."""
    try:
        config = carregar_config(raiz)
    except (CopiaInvalida, OSError) as exc:
        return [f"[AVISO] cópia de segurança: {exc}"]
    avisos = []
    for destino in (config or {}).get("destinos", []):
        try:
            if any(_NOME.match(n).group(1) == f"{agora:%Y-%m-%d}" for n in copias(destino)):
                continue
            caminho, total, _ = fazer(raiz, destino, agora, config["manter"])
            avisos.append(f"Cópia de segurança: {caminho} ({total} arquivos)")
        except (CopiaInvalida, OSError) as exc:
            avisos.append(f"[AVISO] cópia de segurança em {destino}: {exc}")
    return avisos


def main(argv=None, raiz=RAIZ, agora=None):
    p = argparse.ArgumentParser(description="Cópia de segurança dos dados fora do Git.")
    grupo = p.add_mutually_exclusive_group()
    grupo.add_argument("--conferir", metavar="ZIP")
    grupo.add_argument("--restaurar", metavar="ZIP")
    p.add_argument("--para", metavar="PASTA", help="pasta vazia para restaurar")
    args = p.parse_args(argv)
    try:
        if args.conferir:
            print(f"Cópia íntegra: {conferir(args.conferir)} arquivos")
        elif args.restaurar:
            if not args.para:
                p.error("--restaurar pede --para PASTA")
            print(f"Restaurados {restaurar(args.restaurar, args.para)} arquivos em {args.para}")
        else:
            config = carregar_config(raiz)
            if config is None:
                raise CopiaInvalida(f"crie {CONFIG} com os destinos (veja o começo deste arquivo)")
            for destino in config["destinos"]:
                caminho, total, saiu = fazer(raiz, destino, agora or datetime.now(), config["manter"])
                print(f"Cópia feita e conferida: {caminho} ({total} arquivos; {saiu} cópia(s) antiga(s) removida(s))")
    except (CopiaInvalida, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
