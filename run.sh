#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-$HOME/.venvs/history-shorts}"
if grep -q '^SCRIPT_BACKEND=openai' .env 2>/dev/null && grep -q '127.0.0.1:11434' .env 2>/dev/null; then
  bash scripts/start-ollama.sh
fi
exec uv run history-shorts "$@"