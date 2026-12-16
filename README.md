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

Esempio ottenuto interrogando la biblioteca reale con
`search_library`, `read_passage` e `get_reference`:

> **Utente:** Quali proprietà del legno sono importanti nella scelta del
> materiale per una chitarra?

> **Risposta:** Nella scelta del legno per una chitarra elettrica contano
> proprietà come durezza, densità, elasticità, stabilità e facilità di
> lavorazione, oltre alle proprietà risonanti del singolo pezzo. Le descrizioni
> sonore associate alle diverse essenze vanno però considerate con cautela:
> ogni tavola è diversa e il risultato dipende dall'insieme di corpo, manico,
> tastiera, hardware ed elettronica. La scelta del legno può quindi sostenere
> alcune tendenze, ma non determina da sola il suono finale
> **[koch2001building, pp. 16–18]**. La fonte sottolinea inoltre l'opportunità
> di privilegiare legni locali e provenienti da gestione sostenibile.

### Bibliografia

Koch, Martin (2001). *Building Electric Guitars*. `[koch2001building]`

Il `citekey` e le pagine riportati nell'esempio sono quelli restituiti dal
server MCP della biblioteca locale; una risposta reale deve sempre verificare
il passaggio con `read_passage` e ottenere i dati finali con `get_reference`.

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
