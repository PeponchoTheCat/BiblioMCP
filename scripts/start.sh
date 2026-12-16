#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi

: "${POSTGRES_PASSWORD:=biblio-local-test}"
: "${BIBLIO_DB_PORT:=55432}"
: "${BIBLIO_OLLAMA_PORT:=11434}"
: "${BIBLIO_EMBED_MODEL:=bge-m3}"
: "${BIBLIO_EMBED_URL:=http://127.0.0.1:${BIBLIO_OLLAMA_PORT}}"
: "${BIBLIO_MCP_HOST:=127.0.0.1}"
: "${BIBLIO_MCP_PORT:=8765}"
: "${BIBLIO_MCP_DSN:?Imposta BIBLIO_MCP_DSN con la password del ruolo biblio_mcp}"
: "${BIBLIO_TOKEN:=$(openssl rand -hex 32)}"

export POSTGRES_PASSWORD BIBLIO_EMBED_MODEL BIBLIO_EMBED_URL BIBLIO_MCP_DSN BIBLIO_TOKEN

echo "Avvio PostgreSQL/pgvector..."
docker compose up -d db

echo "Attendo PostgreSQL..."
for _ in $(seq 1 30); do
    if docker compose exec -T db pg_isready -U postgres -d biblio >/dev/null 2>&1; then
        break
    fi
    sleep 2
done
docker compose exec -T db pg_isready -U postgres -d biblio >/dev/null

ollama_started=0
if ! curl --fail --silent "${BIBLIO_EMBED_URL}/api/tags" >/dev/null; then
    command -v ollama >/dev/null || {
        echo "Ollama non è raggiungibile e il comando ollama non è installato." >&2
        exit 1
    }
    echo "Avvio Ollama..."
    ollama serve >/tmp/biblio-ollama.log 2>&1 &
    ollama_pid=$!
    ollama_started=1
    trap 'if [[ "$ollama_started" == 1 ]]; then kill "$ollama_pid" 2>/dev/null || true; fi' EXIT
    for _ in $(seq 1 30); do
        if curl --fail --silent "${BIBLIO_EMBED_URL}/api/tags" >/dev/null; then
            break
        fi
        sleep 2
    done
fi

if ! ollama list | awk 'NR > 1 {print $1}' | grep -Fxq "${BIBLIO_EMBED_MODEL}:latest"; then
    echo "Scarico il modello embedding ${BIBLIO_EMBED_MODEL}..."
    ollama pull "$BIBLIO_EMBED_MODEL"
fi

echo "Server MCP: http://${BIBLIO_MCP_HOST}:${BIBLIO_MCP_PORT}/mcp"
echo "Token MCP: ${BIBLIO_TOKEN}"
echo "Arresto: Ctrl+C"

exec conda run --no-capture-output -n biblio-mcp \
    python app/server.py \
    --http \
    --host "$BIBLIO_MCP_HOST" \
    --port "$BIBLIO_MCP_PORT" \
    --allowed-host "${BIBLIO_MCP_HOST}:${BIBLIO_MCP_PORT}"
