#!/usr/bin/env bash
# SAMU-SMA: prepara tudo na primeira vez e abre o painel (Linux e macOS).
# Uso: bash iniciar.sh
set -e
cd "$(dirname "$0")"
export PYTHONUTF8=1

if [ -x venv/bin/python ] && ! venv/bin/python -c "import spade" 2>/dev/null; then
  echo "O ambiente venv está incompleto ou veio de outro PC. Recriando..."
  rm -rf venv
fi

if [ ! -x venv/bin/python ]; then
  PY=""
  for c in python3.12 python3.13 python3.11 python3.10 python3.14 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; exit(0 if (3,10) <= sys.version_info[:2] <= (3,14) else 1)"; then
      PY="$c"; break
    fi
  done
  if [ -z "$PY" ]; then
    echo "[ERRO] Não encontrei o Python 3.10 a 3.14."
    echo "  Ubuntu/Debian: sudo apt install python3 python3-venv"
    echo "  macOS: instale o Python 3.12 em https://www.python.org/downloads/"
    exit 1
  fi
  echo "=== Primeira execução: preparando o ambiente com $PY ==="
  "$PY" -m venv venv
  venv/bin/python -m pip install --upgrade pip --quiet --disable-pip-version-check
  venv/bin/python -m pip install -r requirements.txt --disable-pip-version-check
fi

echo "=== Abrindo o painel em http://localhost:8080 (Ctrl+C para encerrar) ==="
venv/bin/python painel.py --abrir
