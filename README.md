# BiblioMCP

Read-only [MCP](https://modelcontextprotocol.io/) server for searching and
citing a personal library of PDF and EPUB files. Search combines local
embeddings with PostgreSQL full-text search; the project does not upload
documents to external services.

> **Status:** v0.1, personal project under development. Before using it in
> production, verify your environment's configuration, backups, and privacy
> policies.

## Features

- incremental ingestion of PDF and EPUB files;
- hybrid semantic and lexical search with PostgreSQL and `pgvector`;
- four read-only MCP tools: `search_library`, `read_passage`, `get_reference`,
  and `list_works`;
- author-date, BibTeX, and CSL-JSON citations;
- embeddings generated locally through Ollama;
- Rich-powered progress and startup console;
- stdio or Streamable HTTP transport protected by a Bearer token;
- OCR flagged for PDFs without text.

## Architecture

```text
MCP client
    │ stdio or HTTP
    ▼
app/server.py ── Ollama (embedding)
    │
    ▼
PostgreSQL + pgvector
```

The PostgreSQL role used by the server is read-only. Ingestion uses a separate
role with write permissions.

## Quick start

Prerequisites: Docker Compose, Conda, and the Ollama CLI. Run the commands from
the repository root.

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD, BIBLIO_DSN, and BIBLIO_MCP_DSN in .env

conda env update -f environment.yml --prune
conda activate biblio-mcp

docker compose up -d db
```

Set the passwords for the two application roles created by the schema:

```bash
docker compose exec db psql -U postgres -d biblio \
  -c "ALTER ROLE biblio_ingest PASSWORD '<pwd-ingest>'" \
  -c "ALTER ROLE biblio_mcp PASSWORD '<pwd-mcp>'"
```

Index one or more folders:

```bash
python app/ingest.py ~/Biblioteca --prune
```

Start the HTTP server with the advanced Rich console:

```bash
./scripts/start.sh
```

The launcher starts PostgreSQL, starts Ollama when needed, downloads the
embedding model when missing, and prints the MCP URL and token. Press `Ctrl+C`
to stop it. For local stdio transport, run `python app/server.py` instead.

![BiblioMCP Rich startup console](docs/images/startup-console.png)

For MCP client configuration, HTTP startup, sidecar metadata, and
troubleshooting, see [`docs/USAGE.md`](docs/USAGE.md).

## Example sourced response

Example obtained by querying the actual library with `search_library`,
`read_passage`, and `get_reference`:

> **User:** Which properties of wood are important when choosing material for
> a guitar?

> **Answer:** When choosing wood for an electric guitar, properties such as
> hardness, density, elasticity, stability, and workability matter, as do the
> resonant properties of the individual piece. However, the tonal descriptions
> associated with different species should be treated cautiously: every board
> is different, and the result depends on the combination of the body, neck,
> fingerboard, hardware, and electronics. Wood selection can therefore support
> certain tendencies, but it does not determine the final sound on its own
> **[koch2001building, pp. 16–18]**. The source also emphasizes the value of
> prioritizing local wood from sustainably managed sources.

### Bibliography

Koch, Martin (2001). *Building Electric Guitars*. `[koch2001building]`

The `citekey` and page numbers shown in the example are those returned by the
MCP server for the local library; a real response should always verify the
passage with `read_passage` and retrieve the final details with
`get_reference`.

## Repository structure

| Path | Description |
|---|---|
| `app/server.py` | MCP server and stdio/HTTP transports |
| `app/ingest.py` | PDF and EPUB ingestion |
| `app/schema.sql` | Schema, roles, indexes, and hybrid search |
| `app/common.py` | Configuration, PostgreSQL, and embeddings |
| `scripts/start.sh` | Automated local startup for the HTTP server |
| `scripts/start.py` | Rich-powered startup console |
| `tests/` | Unit tests |
| `docs/` | Operations, development, and security guides |

## Documentation

- [Operations guide](docs/USAGE.md)
- [Development and testing](docs/DEVELOPMENT.md)
- [Security and privacy](docs/SECURITY.md)
- [Roadmap](ROADMAP.md)

## License

This project is distributed under the [MIT](LICENSE) license.
