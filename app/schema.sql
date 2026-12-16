-- Biblioteca personale: schema RAG su PostgreSQL + pgvector
-- Requisiti: PostgreSQL >= 16, pgvector >= 0.8 (per hnsw.iterative_scan; lo schema gira anche su 0.6).
-- Assunzione: embedding multilingue locale a 1024 dimensioni (es. bge-m3). Se cambi modello, cambia la dimensione.

CREATE EXTENSION IF NOT EXISTS vector;

-- Un'opera della biblioteca. citekey e' l'identificatore che il modello deve citare.
CREATE TABLE works (
    id           bigserial PRIMARY KEY,
    citekey      text UNIQUE NOT NULL,          -- es. da Better BibTeX / Zotero
    zotero_key   text UNIQUE,                   -- null se la fonte non e' Zotero
    title        text NOT NULL,
    authors      text[] NOT NULL DEFAULT '{}',  -- "Cognome, Nome"
    year         int,
    item_type    text,                          -- book, article, chapter, ...
    publisher    text,
    doi          text,
    isbn         text,
    lang         text,                          -- 'it', 'en', ...
    collections  text[] NOT NULL DEFAULT '{}',
    tags         text[] NOT NULL DEFAULT '{}',
    csl_json     jsonb,                         -- record CSL per formattare la bibliografia
    source_path  text,                          -- file originale
    file_hash    text,                          -- per ingestion incrementale
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX works_year_idx    ON works (year);
CREATE INDEX works_authors_idx ON works USING gin (authors);
CREATE INDEX works_tags_idx    ON works USING gin (tags);
CREATE INDEX works_coll_idx    ON works USING gin (collections);

-- Chunk gerarchici: 'section' = parent (contesto da restituire), 'passage' = child (unita' di retrieval).
CREATE TABLE chunks (
    id            bigserial PRIMARY KEY,
    work_id       bigint NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    parent_id     bigint REFERENCES chunks(id) ON DELETE CASCADE,
    level         text NOT NULL CHECK (level IN ('section', 'passage')),
    section_path  text,                         -- "Cap. 3 > 3.2 Metodo"
    page_start    int,
    page_end      int,
    context_header text NOT NULL DEFAULT '',    -- "Autore (anno), Titolo, cap., p." anteposto in fase di embedding
    content       text NOT NULL,
    content_hash  text NOT NULL,
    -- Lessicale con config 'simple' (niente stemming): serve per nomi propri, termini tecnici e
    -- citazioni letterali, ed e' indipendente dalla lingua. La semantica cross-lingua la fa il denso.
    tsv           tsvector GENERATED ALWAYS AS
                  (to_tsvector('simple', coalesce(context_header, '') || ' ' || content)) STORED,
    embedding     vector(1024),                 -- solo per level = 'passage'
    embed_model   text,                         -- per re-embedding / migrazione modello
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (work_id, content_hash)
);
CREATE INDEX chunks_work_idx ON chunks (work_id);
CREATE INDEX chunks_tsv_idx  ON chunks USING gin (tsv);
CREATE INDEX chunks_emb_idx  ON chunks USING hnsw (embedding vector_cosine_ops)
    WHERE level = 'passage';

-- Ricerca ibrida: top-k denso + top-k lessicale, fusi con Reciprocal Rank Fusion (k=60).
-- Il reranking (cross-encoder locale) avviene nel server MCP sui candidati restituiti.
-- Su pgvector >= 0.8, prima della chiamata: SET LOCAL hnsw.iterative_scan = relaxed_order;
-- cosi' i filtri su anno/autore/collezione non riducono i risultati dell'indice HNSW.
CREATE OR REPLACE FUNCTION search_hybrid(
    q_text      text,
    q_emb       vector(1024),
    k           int     DEFAULT 40,
    year_from   int     DEFAULT NULL,
    year_to     int     DEFAULT NULL,
    p_author    text    DEFAULT NULL,   -- match parziale case-insensitive sul cognome
    p_collection text   DEFAULT NULL
)
RETURNS TABLE (chunk_id bigint, rrf_score float8, dense_rank_pos bigint, lex_rank_pos bigint)
LANGUAGE sql STABLE AS $$
WITH allowed AS (
    SELECT w.id FROM works w
    WHERE (year_from   IS NULL OR w.year >= year_from)
      AND (year_to     IS NULL OR w.year <= year_to)
      AND (p_author    IS NULL OR EXISTS (SELECT 1 FROM unnest(w.authors) a WHERE a ILIKE '%' || p_author || '%'))
      AND (p_collection IS NULL OR p_collection = ANY (w.collections))
),
dense AS (
    SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> q_emb) AS r
    FROM chunks c
    WHERE c.level = 'passage' AND c.work_id IN (SELECT id FROM allowed)
    ORDER BY c.embedding <=> q_emb
    LIMIT k
),
lex AS (
    SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q) DESC) AS r
    FROM chunks c, websearch_to_tsquery('simple', q_text) q
    WHERE c.level = 'passage' AND c.tsv @@ q AND c.work_id IN (SELECT id FROM allowed)
    ORDER BY ts_rank_cd(c.tsv, q) DESC
    LIMIT k
)
SELECT coalesce(d.id, l.id),
       coalesce(1.0 / (60 + d.r), 0) + coalesce(1.0 / (60 + l.r), 0),
       d.r, l.r
FROM dense d FULL OUTER JOIN lex l ON d.id = l.id
ORDER BY 2 DESC
LIMIT k;
$$;

-- Ruoli: chi scrive (ingestion) e chi legge (server MCP) sono separati.
-- Il server MCP non deve poter modificare nulla, anche se un PDF contiene prompt injection.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'biblio_ingest') THEN
        CREATE ROLE biblio_ingest LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'biblio_mcp') THEN
        CREATE ROLE biblio_mcp LOGIN;
    END IF;
END $$;
GRANT SELECT, INSERT, UPDATE, DELETE ON works, chunks TO biblio_ingest;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO biblio_ingest;
GRANT SELECT ON works, chunks TO biblio_mcp;
GRANT EXECUTE ON FUNCTION search_hybrid TO biblio_mcp;
ALTER ROLE biblio_mcp SET default_transaction_read_only = on;
ALTER ROLE biblio_mcp SET statement_timeout = '5s';
