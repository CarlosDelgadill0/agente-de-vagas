"""Verificação de segurança antes de publicar: segredos e dados pessoais nunca vão para o Git.

Uso:  python verificar_publicacao.py --preparados       # o que vai no próximo commit (gancho)
      python verificar_publicacao.py --mensagem ARQUIVO # a mensagem do commit (gancho)
      python verificar_publicacao.py --tudo             # todos os arquivos versionados
      python verificar_publicacao.py --tudo --testes    # e roda os testes (antes de publicar)

Procura chave, senha, CPF, telefone, e-mail, caminho com nome de usuário e arquivo que devia
ficar fora do Git. Os termos da própria pessoa (nome, rua, empresas) ficam em
perfil/termos_privados.txt, um por linha, fora do Git. O aviso mostra o arquivo, a linha e o
tipo, e nunca o conteúdo achado. Falso positivo conhecido: "verificacao: ok" na mesma linha.

Os ganchos ficam em .githooks e são ligados com:  git config core.hooksPath .githooks
"""

import argparse
import glob
import os
import re
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.abspath(__file__))
TERMOS = os.path.join("perfil", "termos_privados.txt")
LIBERADA = "verificacao: ok"
PROIBIDOS = re.compile(
    r"^(perfil/|exportacoes/|cache_mapas/|\.env|fila_status\.json|estado_vagas\.json|vagas_produto\.csv|resumo_vagas\.md"
    r"|exportacoes_estado\.json|negativas_(entrada|estado|relatorio)\.)|\.(pem|pfx|p12|key|docx?|pdf|zip)$", re.I)
REGRAS = {
    "chave ou token": re.compile(
        r"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}"
        r"|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{20,}\.[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"),
    "senha ou segredo": re.compile(
        r"(?i)\b(?:api[_-]?key|app[_-]?key|secret|token|senha|password|passwd|bearer)[\"']?\s*[=:]\s*"
        r"[\"'](?=[^\"'\s]*\d)[^\"'\s]{12,}[\"']"),
    "telefone": re.compile(r"(?<!\d)(?:\+?55\s?)?\(?[1-9]\d\)?\s?9\d{4}[- ]?\d{4}(?!\d)"),
    "caminho com nome de usuário": re.compile(r"(?i)\b[a-z]:[\\/]+users[\\/]+(?!public\b|<)\w+"),
}
_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
# Domínios reservados para exemplos, endereços automáticos e remetente fictício dos testes.
_EMAIL_LIVRE = re.compile(r"(?i)(?:^|\.)(?:invalid|example|test|localhost|example\.(?:com|org)|exemplo\.com(?:\.br)?"
                          r"|noreply\.github\.com|anthropic\.com|inhire\.app)$")


def cpf_valido(texto):
    d = [int(c) for c in texto if c.isdigit()]
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return all((sum(n * p for n, p in zip(d, range(t + 1, 1, -1))) * 10 % 11) % 10 == d[t] for t in (9, 10))


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def carregar_termos(raiz):
    """Regex com os termos da pessoa, ou None (no GitHub o arquivo não existe)."""
    try:
        with open(os.path.join(raiz, TERMOS), encoding="utf-8") as f:
            termos = [sem_acento(t.strip()) for t in f if t.strip() and not t.startswith("#")]
    except FileNotFoundError:
        return None
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, termos)) + r")(?![a-z0-9])") if termos else None


def problemas_da_linha(linha, termos=None):
    """Tipos de problema na linha. Nunca devolve o conteúdo."""
    if LIBERADA in linha:
        return []
    achados = [tipo for tipo, regra in REGRAS.items() if regra.search(linha)]
    if any(cpf_valido(m.group(0)) for m in _CPF.finditer(linha)):
        achados.append("CPF")
    if any(not _EMAIL_LIVRE.search(m.group(1)) for m in _EMAIL.finditer(linha)):
        achados.append("e-mail")
    if termos is not None and termos.search(sem_acento(linha)):
        achados.append("termo privado")
    return achados


def git(raiz, *args):
    r = subprocess.run(["git", "-C", raiz, *args], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip() or "falha no git")
    return r.stdout


def examinar(raiz, preparados, termos):
    """[(onde, tipo)] dos arquivos versionados, ou só dos que vão no próximo commit."""
    comando = (["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"] if preparados else ["ls-files", "-z"])
    achados = []
    for nome in filter(None, git(raiz, *comando).decode("utf-8").split("\0")):
        if PROIBIDOS.search(nome):
            achados.append((nome, "arquivo que fica fora do Git"))
        dados = git(raiz, "show", f":{nome}")  # a versão que vai para o commit, não a do disco
        if b"\0" in dados[:8000]:
            continue
        for n, linha in enumerate(dados.decode("utf-8", "replace").splitlines(), 1):
            achados += [(f"{nome}:{n}", tipo) for tipo in problemas_da_linha(linha, termos)]
        achados += [(nome, "termo privado no nome")] if termos and termos.search(sem_acento(nome)) else []
    return achados


def rodar_testes(raiz):
    """Roda cada módulo de testes num processo, 6 por vez. Devolve (total, módulos com falha)."""
    modulos = sorted("tests." + os.path.basename(p)[:-3] for p in glob.glob(os.path.join(raiz, "tests", "test_*.py")))

    def um(modulo):
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "unittest", modulo], cwd=raiz, capture_output=True)
        saida = r.stderr.decode("utf-8", "replace")
        m = re.search(r"^Ran (\d+) test", saida, re.M)
        return modulo, r.returncode, int(m.group(1)) if m else 0, saida

    with ThreadPoolExecutor(max_workers=6) as ex:
        feitos = list(ex.map(um, modulos))
    for modulo, codigo, _, saida in feitos:
        if codigo:
            print(f"--- {modulo}\n{saida[-3000:]}", file=sys.stderr)
    return sum(f[2] for f in feitos), [f[0] for f in feitos if f[1]]


def main(argv=None, raiz=RAIZ):
    p = argparse.ArgumentParser(description="Verificação de segurança antes de publicar.")
    p.add_argument("--preparados", action="store_true")
    p.add_argument("--tudo", action="store_true")
    p.add_argument("--mensagem", metavar="ARQUIVO")
    p.add_argument("--testes", action="store_true")
    args = p.parse_args(argv)
    if not (args.preparados or args.tudo or args.mensagem or args.testes):
        p.error("escolha --preparados, --tudo, --mensagem ou --testes")
    termos, achados = carregar_termos(raiz), []
    try:
        if args.preparados or args.tudo:
            achados += examinar(raiz, args.preparados and not args.tudo, termos)
        if args.mensagem:
            with open(args.mensagem, encoding="utf-8", errors="replace") as f:
                achados += [(f"mensagem do commit:{n}", t) for n, linha in enumerate(f, 1)
                            if not linha.startswith("#") for t in problemas_da_linha(linha, termos)]
    except (RuntimeError, OSError) as exc:
        print(f"[ERRO] não deu para verificar: {exc}", file=sys.stderr)
        return 1
    for onde, tipo in achados:
        print(f"[BLOQUEADO] {onde}: {tipo}", file=sys.stderr)
    if achados:
        print(f"{len(achados)} problema(s). Nada foi publicado.", file=sys.stderr)
        return 1
    if args.preparados or args.tudo or args.mensagem:
        print("Segurança: nenhum segredo ou dado pessoal encontrado.")
    if args.testes:
        total, falhas = rodar_testes(raiz)
        if falhas or not total:
            print(f"[BLOQUEADO] testes com falha: {', '.join(falhas) or 'nenhum teste rodou'}", file=sys.stderr)
            return 1
        print(f"Testes: {total} OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
