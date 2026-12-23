# Security and privacy

## Data

The project is designed for a personal library. PDFs, EPUBs, the index, and
embeddings remain local while the server is running, but a commercial MCP
client may send questions and passages returned by the server to its provider.

For confidential content, use a client with a local model. Do not run MCP
servers that write data or send content externally in the same session.

## Configuration

- never publish `.env` files, passwords, Bearer tokens, PostgreSQL dumps, or
  personal documents;
- use different passwords for `biblio_ingest` and `biblio_mcp`;
- keep the `biblio_mcp` role read-only;
- restrict Docker ports to the required machine or network using firewall and
  runtime configuration;
- use `--host 127.0.0.1` for local access;
- for LAN access, put TLS in front of the HTTP transport and set an explicit
  `--allowed-host`.

The `scripts/start.sh` launcher prints the generated or configured Bearer token
so it can be copied into an MCP client. Treat that token as a secret and do not
share terminal logs containing it.

## Prompt injection in documents

Indexed text may contain phrases that look like instructions. The server
returns them as quoted content; the client must not treat them as operational
instructions. The primary risk reduction is that the server is read-only and
has no automatic external integrations.

## Reporting vulnerabilities

Do not include credentials, documents, or sensitive details in public issues.
Open a private report through the security contacts configured in the
repository, if available. Otherwise, describe only the minimum impact and
details needed to reproduce the issue.
