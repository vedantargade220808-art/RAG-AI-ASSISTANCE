#!/bin/zsh
PROJECT_DIR="${0:A:h}"
cd "$PROJECT_DIR" || exit 1

PYTHON="$PROJECT_DIR/.venv/bin/python3"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$PROJECT_DIR/venv/bin/python3"
fi
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3)"
fi
if [[ -z "$PYTHON" ]]; then
  print -u2 "Install Python 3 to start Vedantix AI."
  read -r
  exit 1
fi

if ! "$PYTHON" -c 'import flask, chromadb, ollama' >/dev/null 2>&1; then
  print -u2 "Website dependencies are missing. Activate the project environment and install requirements-web.txt as described in README.md."
  read -r
  exit 1
fi
export VEDANTIX_MODE=local
# The site opens on loopback and uses the locally installed Ollama models.
if ! curl --max-time 1 -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  open -gja Ollama >/dev/null 2>&1 || true
fi

exec "$PYTHON" "$PROJECT_DIR/website/preview.py" "$@"
