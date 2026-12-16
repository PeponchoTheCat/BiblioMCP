# Sviluppo

## Ambiente

```bash
conda env update -f environment.yml --prune
conda activate biblio-mcp
```

Le dipendenze Python sono elencate in `requirements.txt`; la configurazione
del progetto è in `pyproject.toml`.

## Verifiche locali

Esegui i test e i controlli prima di aprire una pull request:

```bash
pytest
ruff check app tests
docker compose config
```

I test non richiedono un database per i casi unitari. Le verifiche di ingestion,
ricerca e schema richiedono invece PostgreSQL, pgvector e Ollama attivi.

## Convenzioni

- mantieni il server MCP read-only;
- usa `BIBLIO_DSN` solo per l'ingestion e `BIBLIO_MCP_DSN` per il server;
- non aggiungere documenti personali, database, token o file `.env` al commit;
- aggiungi test focalizzati per ogni nuovo comportamento;
- aggiorna la documentazione quando cambiano comandi, variabili o trasporti.

## Modifiche allo schema

`app/schema.sql` viene eseguito automaticamente solo quando il volume
PostgreSQL viene inizializzato. Dopo una modifica allo schema, usa un database
di sviluppo nuovo oppure applica una migrazione esplicita: non cancellare dati
reali senza un backup verificato.
