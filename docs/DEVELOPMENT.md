# Development

## Environment

```bash
conda env update -f environment.yml --prune
conda activate biblio-mcp
```

Python dependencies are listed in `requirements.txt`; project configuration is
in `pyproject.toml`.

## Local checks

Run tests and checks before opening a pull request:

```bash
pytest
ruff check app tests scripts/start.py tests/test_start.py
docker compose config
```

The unit tests do not require a database. Ingestion, search, and schema checks
require PostgreSQL, pgvector, and Ollama to be running.

The startup launcher can be exercised manually with:

```bash
./scripts/start.sh
```

It reports the availability of Docker, PostgreSQL, the Ollama CLI, the Ollama
server, and the embedding model before starting the HTTP server.

## Conventions

- keep the MCP server read-only;
- use `BIBLIO_DSN` only for ingestion and `BIBLIO_MCP_DSN` for the server;
- never commit personal documents, databases, tokens, or `.env` files;
- add focused tests for every new behavior;
- update the documentation when commands, variables, or transports change.

## Schema changes

`app/schema.sql` is executed automatically only when the PostgreSQL volume is
initialized. After changing the schema, use a new development database or
apply an explicit migration; do not delete real data without a verified backup.
