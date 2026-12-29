#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_PID=""
FRONTEND_PID=""
OLLAMA_PID=""

cleanup() {
  trap - EXIT INT TERM
  for pid in "$FRONTEND_PID" "$BACKEND_PID" "$OLLAMA_PID"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT INT TERM

command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
command -v npm >/dev/null || { echo 'Node.js and npm are required.' >&2; exit 1; }
command -v ollama >/dev/null || { echo 'Ollama is required. Install it and try again.' >&2; exit 1; }
command -v curl >/dev/null || { echo 'curl is required.' >&2; exit 1; }

if [[ ! -x "$BACKEND_DIR/.venv/bin/python" ]]; then
  echo 'Creating backend Python environment...'
  python3 -m venv "$BACKEND_DIR/.venv"
fi

if ! "$BACKEND_DIR/.venv/bin/python" -c 'import fastapi, uvicorn, multipart, faster_whisper, av, importlib.metadata as m; assert int(m.version("av").split(".")[0]) < 19' >/dev/null 2>&1; then
  echo 'Installing backend dependencies...'
  "$BACKEND_DIR/.venv/bin/python" -m pip install -r "$BACKEND_DIR/requirements.txt"
fi

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo 'Installing frontend dependencies...'
  (cd "$FRONTEND_DIR" && npm ci)
fi

if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo 'Starting Ollama...'
  ollama serve &
  OLLAMA_PID=$!
  for _ in {1..30}; do
    curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break
    sleep 1
  done
  curl -fsS http://127.0.0.1:11434/api/tags >/dev/null || { echo 'Ollama did not start.' >&2; exit 1; }
fi

models="$(cd "$BACKEND_DIR" && "$BACKEND_DIR/.venv/bin/python" -c 'from app.config import load_settings; settings = load_settings(); print(settings.chat_model); print(settings.embedding_model)')"
while IFS= read -r model; do
  if ! ollama show "$model" >/dev/null 2>&1; then
    echo "Downloading Ollama model $model..."
    ollama pull "$model"
  fi
done <<< "$models"

echo 'Starting AutoLegacy backend...'
(cd "$BACKEND_DIR" && exec "$BACKEND_DIR/.venv/bin/python" -m uvicorn app.main:app --port 8000) &
BACKEND_PID=$!

echo 'Starting AutoLegacy frontend...'
(cd "$FRONTEND_DIR" && exec "$FRONTEND_DIR/node_modules/.bin/vite" --host 127.0.0.1) &
FRONTEND_PID=$!

echo 'Open http://127.0.0.1:5173 — press Ctrl+C to stop AutoLegacy.'
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done
echo 'An AutoLegacy process stopped. Shutting down.' >&2
exit 1
