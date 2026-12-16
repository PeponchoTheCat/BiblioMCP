# Guida operativa

Questa guida descrive l'uso del server MCP dalla root del repository.

## Prerequisiti

- Docker Compose;
- Conda;
- Ollama con il modello `bge-m3`;
- una directory contenente PDF ed EPUB;
- un database inizializzato con `docker compose up -d`.

L'ambiente Python si crea o aggiorna così:

```bash
conda env update -f environment.yml --prune
conda activate biblio-mcp
```

Il file `.env` è locale e non va committato:

```bash
cp .env.example .env
# sostituisci POSTGRES_PASSWORD con una password casuale
docker compose up -d
docker compose exec ollama ollama pull bge-m3
```

Imposta le password applicative:

```bash
docker compose exec db psql -U postgres -d biblio \
  -c "ALTER ROLE biblio_ingest PASSWORD '<pwd-ingest>'" \
  -c "ALTER ROLE biblio_mcp PASSWORD '<pwd-mcp>'"
```

Le porte predefinite sono PostgreSQL `55432` e Ollama `11434`; possono essere
cambiate in `.env`.

## Indicizzare la biblioteca

```bash
export BIBLIO_DSN='postgresql://biblio_ingest:<pwd-ingest>@localhost:55432/biblio'
python app/ingest.py /percorso/alla/biblioteca --prune
```

Si possono passare più directory. L'ingestion:

- salta i file invariati;
- re-indicizza i file modificati;
- con `--prune` rimuove dal database i file non più presenti;
- legge i metadati da `<nome-file>.meta.json` quando il sidecar esiste;
- segnala i PDF probabilmente scansionati.

Esempio di sidecar:

```json
{
  "citekey": "eco1977tesi",
  "title": "Come si fa una tesi di laurea",
  "authors": ["Eco, Umberto"],
  "year": 1977,
  "publisher": "Bompiani",
  "item_type": "book",
  "tags": ["metodo"],
  "collections": ["metodologia"]
}
```

## Collegare un client MCP via stdio

Il trasporto stdio è consigliato quando il client gira sulla stessa macchina.
Ottieni il percorso dell'interprete:

```bash
conda run -n biblio-mcp which python
```

Esempio di configurazione:

```json
{
  "mcpServers": {
    "biblioteca": {
      "command": "/percorso/del/python-dell-env-biblio-mcp",
      "args": ["/percorso/assoluto/biblio_mcp/app/server.py"],
      "env": {
        "BIBLIO_MCP_DSN": "postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio",
        "BIBLIO_EMBED_URL": "http://localhost:11434"
      }
    }
  }
}
```

La stessa struttura può essere adattata a Claude Desktop, Claude Code, Codex
CLI, Gemini CLI e Cursor secondo il formato previsto dal client.

## Avviare il server HTTP

Usa HTTP solo quando il client non può avviare il processo stdio localmente.
Il token deve avere almeno 32 caratteri:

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

Il client usa `http://127.0.0.1:8765/mcp` e l'header:

```text
Authorization: Bearer <BIBLIO_TOKEN>
```

Per una condivisione in LAN, usa `--host 0.0.0.0` e il nome host LAN corretto
con `--allowed-host`. Il token viaggia in chiaro su HTTP: per ambienti non
fidati usa un reverse proxy TLS e non esporre direttamente la porta su Internet.

## Tool MCP

- `search_library`: ricerca ibrida con filtri autore, anno e collezione;
- `read_passage`: legge il passaggio completo e, opzionalmente, il contesto;
- `get_reference`: restituisce riferimento autore-data, BibTeX e CSL-JSON;
- `list_works`: elenca le opere per metadati, senza cercare nel contenuto.

Il prompt `scrivi_con_fonti` guida il client a cercare, verificare e citare i
passaggi prima di comporre una bibliografia.

## Valutare la ricerca

Con il database popolato:

```bash
export BIBLIO_MCP_DSN='postgresql://biblio_mcp:<pwd-mcp>@localhost:55432/biblio'
python scripts/evaluate_golden_set.py
```

## Problemi comuni

### `connection refused`

Controlla i servizi e la porta:

```bash
docker compose ps
```

### PDF senza testo

Esegui OCR, quindi re-indicizza:

```bash
ocrmypdf input.pdf output.pdf
python app/ingest.py /percorso/alla/biblioteca --prune
```

### Nessun risultato

Riformula la query, rimuovi temporaneamente i filtri e verifica che Ollama
risponda:

```bash
curl http://localhost:11434/api/tags
```
