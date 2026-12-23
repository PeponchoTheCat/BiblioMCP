# Operations guide

This guide covers running the MCP server from the repository root.

## Prerequisites

- Docker Compose;
- Conda;
- the Ollama CLI;
- a directory containing PDF and EPUB files.

Create or update the Python environment:

```bash
conda env update -f environment.yml --prune
conda activate biblio-mcp
```

The `.env` file is local and must not be committed:

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD, BIBLIO_DSN, and BIBLIO_MCP_DSN
docker compose up -d db
```

Set the application-role passwords:

```bash
docker compose exec db psql -U postgres -d biblio \
  -c "ALTER ROLE biblio_ingest PASSWORD '<pwd-ingest>'" \
  -c "ALTER ROLE biblio_mcp PASSWORD '<pwd-mcp>'"
```

The default PostgreSQL and Ollama ports are `55432` and `11434`; they can be
changed in `.env`.

## Indexing the library

```bash
export BIBLIO_DSN='postgresql://biblio_ingest:<pwd-ingest>@localhost:55432/biblio'
python app/ingest.py /path/to/library --prune
```

Multiple directories can be supplied. Ingestion:

- skips unchanged files;
- re-indexes modified files;
- removes missing database entries with `--prune`;
- reads metadata from `<filename>.meta.json` sidecars when present;
- warns about PDFs that are probably scans;
- displays progress and results through Rich.

Example sidecar:

```json
{
  "citekey": "eco1977tesi",
  "title": "How to Write a Thesis",
  "authors": ["Eco, Umberto"],
  "year": 1977,
  "publisher": "Bompiani",
  "item_type": "book",
  "tags": ["methodology"],
  "collections": ["methodology"]
}
```

## Starting the HTTP server

The recommended launcher starts PostgreSQL, checks Docker and Ollama, ensures
the embedding model is available, and shows a Rich startup dashboard:

```bash
./scripts/start.sh
```

The console reports whether Docker, PostgreSQL, the Ollama CLI, the Ollama
server, and the embedding model are available. Press `Ctrl+C` to stop the
server.

## Connecting an MCP client over stdio

Use stdio when the client runs on the same machine. Find the environment's
Python interpreter:

```bash
conda run -n biblio-mcp which python
```

Example configuration:

```json
{
  "mcpServers": {
    "library": {
      "command": "/path/to/biblio-mcp-environment/python",
      "args": ["/absolute/path/to/biblio_mcp/app/server.py"],
      "env": {
        "BIBLIO_MCP_DSN": "postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio",
        "BIBLIO_EMBED_URL": "http://localhost:11434"
      }
    }
  }
}
```

The same structure can be adapted for Claude Desktop, Claude Code, Codex CLI,
Gemini CLI, and Cursor according to each client's configuration format.

## Running the HTTP server manually

Use HTTP only when the client cannot start the stdio process locally. The token
must contain at least 32 characters:

```bash
export BIBLIO_TOKEN="$(openssl rand -hex 32)"
export BIBLIO_MCP_DSN='postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio'
export BIBLIO_EMBED_URL='http://localhost:11434'

python app/server.py \
  --http \
  --host 127.0.0.1 \
  --port 8765 \
  --allowed-host 127.0.0.1:8765
```

The client uses `http://127.0.0.1:8765/mcp` with this header:

```text
Authorization: Bearer <BIBLIO_TOKEN>
```

For LAN access, use `--host 0.0.0.0` and the correct LAN hostname with
`--allowed-host`. The token is sent over plain HTTP, so use a TLS reverse proxy
in untrusted environments and do not expose the port directly to the Internet.

## MCP tools

- `search_library`: hybrid search with author, year, and collection filters;
- `read_passage`: reads a complete passage and, optionally, its context;
- `get_reference`: returns author-date, BibTeX, and CSL-JSON references;
- `list_works`: lists works by metadata without searching their contents.

The `scrivi_con_fonti` prompt guides the client to search, verify, and cite
passages before composing a bibliography.

## Evaluating search quality

With a populated database:

```bash
export BIBLIO_MCP_DSN='postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio'
python scripts/evaluate_golden_set.py
```

## Common problems

### `connection refused`

Check the services and ports:

```bash
docker compose ps
```

The startup console also reports whether PostgreSQL and Ollama are reachable.

### PDF without text

Run OCR, then re-index:

```bash
ocrmypdf input.pdf output.pdf
python app/ingest.py /path/to/library --prune
```

### No results

Rephrase the query, temporarily remove filters, and verify that Ollama responds:

```bash
curl http://localhost:11434/api/tags
```
