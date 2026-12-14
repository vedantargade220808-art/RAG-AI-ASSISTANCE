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

# The site opens immediately. Device setup checks Ollama and its model downloads.
if ! curl --max-time 1 -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  open -gja Ollama >/dev/null 2>&1 || true
fi

exec "$PYTHON" "$PROJECT_DIR/website/preview.py" "$@"
