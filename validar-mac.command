#!/bin/bash
# Uso: abrir o ficheiro, ou no Terminal: PERFIL=quadient ./validar-mac.command pasta ou ficheiros
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "Abre primeiro o instalar-mac.command"; exit 1; }
ABRIR="--abrir"; [ -n "$CI" ] && ABRIR=""
[ $# -gt 0 ] || set -- local/pdf
.venv/bin/python -m validador validar "$@" --perfil "${PERFIL:-generico}" $ABRIR
