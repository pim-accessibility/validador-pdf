#!/bin/bash
# Transfere ou atualiza a ferramenta em ~/validador-pdf, instala tudo e testa os exemplos.
# Não apaga os teus PDF (local), os relatórios nem as estruturas aprovadas.
set -e
cd "$HOME"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "A transferir o validador-pdf…"
curl -fsSL https://github.com/pim-accessibility/validador-pdf/archive/refs/heads/main.zip -o "$TMP/v.zip"
unzip -q "$TMP/v.zip" -d "$TMP"
mkdir -p validador-pdf
cp -R "$TMP/validador-pdf-main/." validador-pdf/
bash validador-pdf/instalar-mac.command
bash validador-pdf/validar-mac.command exemplos/pdf
echo
echo "TUDO INSTALADO. A partir de agora: põe os PDF em validador-pdf/local/pdf e abre validar-mac.command"
