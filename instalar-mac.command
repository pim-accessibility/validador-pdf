#!/bin/bash
cd "$(dirname "$0")" || exit 1
PY=""
if [ -z "$FORCAR_PYTHON" ]; then
  for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then PY="$c"; break; fi
  done
fi
if [ -z "$PY" ]; then
  # Sem Python: instala uma cópia própria em «ferramentas», com o uv (https://docs.astral.sh/uv/).
  echo "Python: a transferir…"
  ARQ=x86_64; [ "$(uname -m)" = arm64 ] && ARQ=aarch64
  UV="uv-$ARQ-apple-darwin"
  mkdir -p ferramentas/uv
  ( cd ferramentas/uv &&
    curl -fsSLO "https://github.com/astral-sh/uv/releases/latest/download/$UV.tar.gz" &&
    curl -fsSLO "https://github.com/astral-sh/uv/releases/latest/download/$UV.tar.gz.sha256" &&
    shasum -a 256 -c "$UV.tar.gz.sha256" >/dev/null && tar -xzf "$UV.tar.gz" ) || { echo "ERRO: não foi possível transferir o Python."; exit 1; }
  export UV_PYTHON_INSTALL_DIR="$PWD/ferramentas/python" UV_PYTHON_PREFERENCE=only-managed UV_PYTHON_INSTALL_BIN=0
  "ferramentas/uv/$UV/uv" python install -q 3.13 && PY="$("ferramentas/uv/$UV/uv" python find 3.13)" || { echo "ERRO: não foi possível instalar o Python."; exit 1; }
  echo "Python: instalado."
  rm -rf .venv
fi
"$PY" -m venv .venv && .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt && .venv/bin/python instalar_ferramentas.py || exit 1
mkdir -p local/pdf
.venv/bin/python atalho.py
echo
echo "Instalado. Coloca os PDF em $(pwd)/local/pdf e abre validar-mac.command"
