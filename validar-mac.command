#!/bin/bash
# Uso: abrir o ficheiro, ou no Terminal: PERFIL=quadient ./validar-mac.command pasta
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "Abre primeiro o instalar-mac.command"; exit 1; }
ABRIR="--abrir"; [ -n "$CI" ] && ABRIR=""
.venv/bin/python -m validador validar "${1:-local/pdf}" --perfil "${PERFIL:-generico}" $ABRIR
