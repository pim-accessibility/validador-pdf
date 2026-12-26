#!/bin/bash
cd "$(dirname "$0")" || exit 1
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Falta o Python 3.10 ou superior. Instalar em https://www.python.org/downloads/ e abrir este ficheiro de novo."
  exit 1
fi
"$PY" -m venv .venv && .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt && .venv/bin/python instalar_ferramentas.py || exit 1
mkdir -p local/pdf
echo
echo "Instalado. Coloca os PDF em $(pwd)/local/pdf e abre validar-mac.command"
