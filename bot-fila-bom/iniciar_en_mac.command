#!/bin/bash
# Doble clic para abrir el bot de fila en la Mac.
# Si macOS no lo deja abrir: clic derecho > Abrir.
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null; then
  python3 fila_bom.py "$@"
else
  echo "No encontré Python 3."
  echo "Instalalo desde https://www.python.org/downloads/ (o en la Terminal: xcode-select --install)"
  echo "y volvé a abrir este archivo."
fi
echo
read -r -p "Apretá Enter para cerrar..." _
