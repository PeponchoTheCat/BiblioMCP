# Roadmap

## v0.1

- [x] ingestion incrementale di PDF ed EPUB;
- [x] ricerca ibrida con PostgreSQL e pgvector;
- [x] server MCP read-only via stdio e HTTP;
- [x] citazioni verificabili e metadati sidecar;
- [x] test unitari e golden set iniziale.

## Prossimi passi

- [ ] valutare un reranker se i risultati del golden set lo richiedono;
- [ ] migliorare l'estrazione da tabelle, formule e layout multi-colonna;
- [ ] aggiungere documentazione e configurazione per deployment riproducibili;
- [ ] definire una strategia di migrazione dello schema.
