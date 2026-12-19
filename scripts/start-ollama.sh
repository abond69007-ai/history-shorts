#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/ollama-dist/bin:$HOME/.local/bin:$PATH"
if curl -sS --max-time 3 http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
  echo "ollama already running"
  exit 0
fi
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-1h}"
nohup ollama serve > "$HOME/.ollama-wsl.log" 2>&1 &
for i in $(seq 1 60); do
  if curl -sS --max-time 2 http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
    echo "ollama started"
    exit 0
  fi
  sleep 2
done
echo "ollama failed to start; see $HOME/.ollama-wsl.log" >&2
exit 1