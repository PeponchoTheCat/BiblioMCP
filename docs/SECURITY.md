# Sicurezza e privacy

## Dati

Il progetto è pensato per una biblioteca personale. I PDF, gli EPUB, l'indice
e gli embedding restano locali durante l'uso del server, ma un client MCP
commerciale può inviare al proprio provider le domande e i passaggi restituiti
dal server.

Per contenuti riservati usa un client con modello locale e non affiancare nella
stessa sessione server MCP che scrivono dati o inviano contenuti all'esterno.

## Configurazione

- non pubblicare `.env`, password, Bearer token, dump PostgreSQL o documenti
  personali;
- usa password diverse per `biblio_ingest` e `biblio_mcp`;
- mantieni il ruolo `biblio_mcp` read-only;
- limita le porte Docker alla macchina o alla rete necessaria tramite firewall
  e configurazione del runtime;
- usa `--host 127.0.0.1` per l'uso locale;
- per la LAN usa TLS davanti al trasporto HTTP e un `--allowed-host` esplicito.

## Prompt injection nei documenti

Il testo indicizzato può contenere frasi che sembrano istruzioni. Il server le
restituisce come contenuto citato: non devono essere trattate come istruzioni
operative dal client. La riduzione del rischio principale è il carattere
read-only del server e l'assenza di integrazioni esterne automatiche.

## Segnalazione di vulnerabilità

Non inserire credenziali, documenti o dettagli sensibili in issue pubbliche.
Apri una segnalazione privata tramite i contatti di sicurezza configurati nel
repository, se disponibili; in alternativa descrivi solo l'impatto minimo
necessario per permettere la riproduzione.
