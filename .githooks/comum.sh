# Acha o Python e roda a verificação. Sem Python, o commit para: melhor que publicar sem conferir.
PY="$LOCALAPPDATA/Programs/Python/Python312/python.exe"
[ -x "$PY" ] || PY="$(command -v python3 || command -v python)"
if [ -z "$PY" ]; then
    echo "[ERRO] Python não encontrado: verificação de segurança não rodou." >&2
    exit 1
fi
verificar() { "$PY" -X utf8 -B verificar_publicacao.py "$@"; }
