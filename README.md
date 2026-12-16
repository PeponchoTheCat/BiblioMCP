# BiblioMCP

Server [MCP](https://modelcontextprotocol.io/) read-only per cercare e citare
una biblioteca personale di PDF ed EPUB. La ricerca combina embedding locali
con full-text search PostgreSQL; i documenti non vengono caricati su servizi
esterni dal progetto.

> **Stato:** v0.1, progetto personale in evoluzione. Prima di usarlo in
> produzione, verifica configurazione, backup e policy privacy del tuo ambiente.

## Funzionalità

- ingestion incrementale di PDF ed EPUB;
- ricerca ibrida semantica + lessicale con PostgreSQL e `pgvector`;
- quattro tool MCP read-only: `search_library`, `read_passage`, `get_reference`
  e `list_works`;
- citazioni in formato autore-data, BibTeX e CSL-JSON;
- embedding eseguiti localmente tramite Ollama;
- trasporto stdio oppure Streamable HTTP protetto da Bearer token;
- OCR segnalato per i PDF privi di testo.

## Architettura

```text
client MCP
    │ stdio oppure HTTP
    ▼
app/server.py ── Ollama (embedding)
    │
    ▼
PostgreSQL + pgvector
```

Il ruolo PostgreSQL usato dal server è read-only. L'ingestion usa un ruolo
separato con permessi di scrittura.

## Avvio rapido

Prerequisiti: Docker Compose, Conda e Ollama locale. I comandi vanno eseguiti
dalla root del repository.

```bash
cp .env.example .env
# Imposta POSTGRES_PASSWORD in .env con una password casuale

conda env update -f environment.yml --prune
conda activate biblio-mcp

docker compose up -d
docker compose exec ollama ollama pull bge-m3
```

Imposta le password dei due ruoli applicativi creati dallo schema:

```bash
docker compose exec db psql -U postgres -d biblio \
  -c "ALTER ROLE biblio_ingest PASSWORD '<pwd-ingest>'" \
  -c "ALTER ROLE biblio_mcp PASSWORD '<pwd-mcp>'"
```

Indicizza una o più cartelle:

```bash
export BIBLIO_DSN='postgresql://biblio_ingest:<pwd-ingest>@localhost:55432/biblio'
python app/ingest.py ~/Biblioteca --prune
```

Per la configurazione dei client MCP, l'avvio HTTP, i metadati sidecar e il
troubleshooting, consulta [`docs/USAGE.md`](docs/USAGE.md).

## Esempio di risposta con fonti

Una richiesta al client può chiedere una risposta breve e verificabile:

> **Utente:** Qual è un buon metodo per organizzare una ricerca bibliografica?

> **Risposta:** Parti da una domanda circoscritta, raccogli le fonti in modo
> sistematico e annota per ogni passaggio il riferimento da cui proviene
> l'informazione. La distinzione tra appunti, citazioni testuali e parafrasi
> riduce il rischio di perdere la provenienza delle idee
> **[eco1977tesi, p. 42]**. Prima della stesura finale, controlla i passaggi
> originali con `read_passage` e usa `get_reference` per ottenere una
> bibliografia coerente.

### Bibliografia

Eco, Umberto (1977). *Come si fa una tesi di laurea*. Bompiani.
`[eco1977tesi]`

Questo è un esempio illustrativo: il `citekey`, la pagina e i dati
bibliografici devono essere quelli realmente restituiti da
`search_library`, `read_passage` e `get_reference` nella biblioteca configurata.

## Struttura del repository

| Percorso | Descrizione |
|---|---|
| `app/server.py` | Server MCP e trasporti stdio/HTTP |
| `app/ingest.py` | Ingestion di PDF ed EPUB |
| `app/schema.sql` | Schema, ruoli, indici e ricerca ibrida |
| `app/common.py` | Configurazione, PostgreSQL ed embedding |
| `scripts/start.sh` | Avvio locale automatizzato del server HTTP |
| `tests/` | Test unitari |
| `docs/` | Guide operative, sviluppo e sicurezza |

## Documentazione

- [Guida operativa](docs/USAGE.md)
- [Sviluppo e test](docs/DEVELOPMENT.md)
- [Sicurezza e privacy](docs/SECURITY.md)
- [Roadmap](ROADMAP.md)

## Licenza

Questo progetto è distribuito con licenza [MIT](LICENSE).
