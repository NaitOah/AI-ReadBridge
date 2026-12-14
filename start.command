#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c "import readbridge.app,uvicorn" 2>/dev/null; then
  if command -v uv >/dev/null; then
    [[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
  fi
fi
exec .venv/bin/python scripts/control.py start "$@"
