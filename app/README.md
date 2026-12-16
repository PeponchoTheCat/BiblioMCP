# BiblioMCP — biblioteca personale via MCP

Questo progetto è un server MCP read-only sopra una biblioteca di PDF ed EPUB. Si appoggia a PostgreSQL + pgvector e usa embedding calcolati in locale con Ollama. La biblioteca, l'indice e gli embedding non escono dalla tua macchina o dalla LAN.

I comandi qui sotto vanno eseguiti dalla root del progetto, non dalla directory `app/`.
Questa copia del README viene servita sulla route `/` del server HTTP; la
documentazione pubblica completa è in `README.md` e `docs/`.

Fai attenzione a un punto: quando usi un LLM commerciale (Claude, ChatGPT, Gemini), i passaggi restituiti dai tool e le tue domande vengono inviati al provider. Se hai contenuti che non devono uscire, usa un client con modello locale (LM Studio, Ollama + un client MCP) con lo stesso server.

## Componenti

| File | Ruolo |
|---|---|
| `app/schema.sql` | Tabelle `works` e `chunks`, indici HNSW e full-text, funzione `search_hybrid` (RRF), ruoli `biblio_ingest` (scrittura) e `biblio_mcp` (sola lettura) |
| `app/ingest.py` | Indicizza cartelle di PDF ed EPUB in modo incrementale: salta i file invariati, re-indicizza quelli modificati e con `--prune` rimuove quelli cancellati |
| `app/server.py` | Server MCP con 4 tool read-only (`search_library`, `read_passage`, `get_reference`, `list_works`) e il prompt `scrivi_con_fonti` |
| `app/common.py` | Configurazione, connessione al DB, embedding |
| `docker-compose.yml` | Postgres + pgvector ≥ 0.8 e Ollama, esposti sulle porte host configurabili |

## Installazione

```bash
# 1. Database ed embedding
cp .env.example .env
sed -i "s/replace-with-a-random-password/$(openssl rand -hex 16)/" .env
set -a && . ./.env && set +a
docker compose up -d
docker compose exec ollama ollama pull bge-m3          # embedding multilingue, 1024 dimensioni

# 2. Password dei due ruoli applicativi
docker compose exec db psql -U postgres -d biblio \
  -c "ALTER ROLE biblio_ingest PASSWORD '<pwd-ingest>'" \
  -c "ALTER ROLE biblio_mcp    PASSWORD '<pwd-mcp>'"

# 3. Ambiente Python Conda (>= 3.10)
conda env update -f environment.yml --prune
conda activate biblio-mcp
```

Con il Compose incluso, il database è pubblicato di default sulla porta `55432` per
non interferire con altri PostgreSQL locali. Imposta quindi, ad esempio:

```bash
export BIBLIO_DSN=postgresql://biblio_ingest:<pwd-ingest>@localhost:55432/biblio
export BIBLIO_MCP_DSN=postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio
```

Se scegli un modello di embedding diverso da `bge-m3`, imposta `BIBLIO_EMBED_MODEL` e `BIBLIO_EMBED_DIM`, e cambia `vector(1024)` in `app/schema.sql` **prima** del primo avvio.

## Ingestion

```bash
export BIBLIO_DSN=postgresql://biblio_ingest:<pwd-ingest>@localhost:55432/biblio
python app/ingest.py ~/Biblioteca ~/Articoli --prune
```

Puoi rilanciarlo quando vuoi, ad esempio da cron: vengono rielaborati solo i file nuovi o modificati.

Per misurare la qualità della ricerca dopo l'ingestion:

```bash
export BIBLIO_MCP_DSN=postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio
python scripts/evaluate_golden_set.py
```

Il golden set iniziale è in `tests/golden_set.json`; aggiornarlo con query e fonti
rappresentative quando la biblioteca cresce.

- **Metadati.** I metadati interni di PDF ed EPUB sono spesso incompleti. Per correggerli, crea accanto al file un `<nome>.pdf.meta.json`:
  ```json
  {"citekey": "eco1977tesi", "title": "Come si fa una tesi di laurea", "authors": ["Eco, Umberto"],
   "year": 1977, "publisher": "Bompiani", "item_type": "book", "tags": ["metodo"], "collections": ["metodologia"]}
  ```
  Se modifichi il sidecar, l'opera viene re-indicizzata. Il `citekey` è l'identificatore che il modello usa nelle citazioni: se usi BibTeX, conviene allinearlo ai tuoi citekey.
- **Scansioni.** I PDF senza testo vengono segnalati con un avviso. Passali a OCR (es. `ocrmypdf input.pdf output.pdf`) e rilancia l'ingestion.
- **EPUB.** Non hanno pagine fisse, quindi la citazione usa capitolo e sezione.

## Collegare i client

**Stessa macchina (stdio).** È la soluzione più semplice. Funziona anche con Postgres su un server della LAN: basta puntare `BIBLIO_MCP_DSN` all'host LAN.

Claude Desktop (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "biblioteca": {
      "command": "/percorso/del/python-dell-env-biblio-mcp",
      "args": ["/percorso/biblioteca-mcp/app/server.py"],
      "env": {
        "BIBLIO_MCP_DSN": "postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio",
        "BIBLIO_EMBED_URL": "http://localhost:11434"
      }
    }
  }
}
```
Per ottenere il percorso dell'interprete Conda:

```bash
conda run -n biblio-mcp which python
```

La struttura con `command`/`args`/`env` è la stessa per Claude Code, Codex CLI, Gemini CLI e Cursor. Cambiano solo il file di configurazione e il comando di registrazione: verifica sulla documentazione del client.

**Server MCP condiviso in LAN (Streamable HTTP).**
```bash
export BIBLIO_TOKEN=$(openssl rand -hex 32)
python app/server.py --http --host 0.0.0.0 --port 8765 --allowed-host biblio.lan:8765
```
I client si collegano a `http://biblio.lan:8765/mcp` con l'header `Authorization: Bearer $BIBLIO_TOKEN`. Le richieste senza token ricevono 401. Quelle con un `Host` non previsto ricevono 421 (protezione dal DNS rebinding). Il token viaggia in chiaro su HTTP, quindi in LAN metti davanti un reverse proxy con TLS (es. Caddy con certificato interno).

ChatGPT (web/app) non può raggiungere un server che sta solo in LAN, perché i suoi connettori partono dal cloud di OpenAI. Esporre il server su internet per ChatGPT va contro il requisito: è sconsigliato.

## Sicurezza

- Il server MCP si collega con il ruolo `biblio_mcp`, che ha solo `SELECT`, transazioni read-only e `statement_timeout` di 5 s.
- Tutti i tool sono marcati `readOnlyHint`. Gli output hanno dimensioni limitate: snippet di 900 caratteri, passaggio completo al massimo 6.000.
- I testi dei libri possono contenere frasi che sembrano istruzioni (prompt injection). Le istruzioni del server dicono al modello di trattarli come materiale citato. La difesa vera è che il server non può fare nulla oltre a leggere. Evita di affiancargli, nella stessa sessione, server MCP che scrivono o inviano dati all'esterno.

## Limiti noti della v1

- Non c'è ancora un reranker: l'ordinamento è quello della fusione RRF. Lo aggiungiamo se il golden set mostra che serve.
- Il parsing dei PDF lavora per blocchi di testo (PyMuPDF). Tabelle, formule e layout a più colonne complessi possono degradare.
- Il full-text usa la config `simple`, senza stemming. È voluto: la parte lessicale serve per nomi, termini tecnici e citazioni letterali, la semantica è affidata all'embedding.
