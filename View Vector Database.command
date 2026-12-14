#!/bin/zsh
cd "${0:A:h}" || exit 1

PYTHON="$PWD/.venv/bin/python3"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$PWD/venv/bin/python3"
fi
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3)"
fi
if [[ -z "$PYTHON" ]]; then
  print -u2 "Install Python 3 and the optional requirements to view vectors."
  read -r
  exit 1
fi

if [[ ! -f 'RAG Application/vector_database.parquet' ]]; then
  "$PYTHON" library/export_vectors.py || exit 1
fi
exec "$PYTHON" website/vector_viewer.py "$@"
