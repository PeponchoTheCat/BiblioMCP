"""Shared configuration, PostgreSQL access, and local Ollama embeddings."""
from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

import httpx
import psycopg

DB_DSN = os.environ.get("BIBLIO_DSN", "postgresql://biblio_ingest@localhost:5432/biblio")
EMBED_URL = os.environ.get("BIBLIO_EMBED_URL", "http://localhost:11434").rstrip("/")
EMBED_MODEL = os.environ.get("BIBLIO_EMBED_MODEL", "bge-m3")
EMBED_DIM = int(os.environ.get("BIBLIO_EMBED_DIM", "1024"))
EMBED_TIMEOUT = float(os.environ.get("BIBLIO_EMBED_TIMEOUT", "120"))


def connect(dsn: str | None = None) -> psycopg.Connection:
    """Open a PostgreSQL connection using the configured application DSN."""
    return psycopg.connect(dsn or DB_DSN)


def embed(texts: Sequence[str]) -> list[list[float]]:
    """Return Ollama embeddings, preserving input order and failing explicitly."""
    if not texts:
        return []
    response = httpx.post(
        f"{EMBED_URL}/api/embed",
        json={"model": EMBED_MODEL, "input": list(texts)},
        timeout=EMBED_TIMEOUT,
    )
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    vectors = data.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise RuntimeError("Ollama returned an invalid embedding response")
    if any(not isinstance(vector, list) or len(vector) != EMBED_DIM for vector in vectors):
        raise RuntimeError(f"Embedding dimension mismatch; expected {EMBED_DIM}")
    return vectors


def to_vec(values: Sequence[float]) -> str:
    """Format a vector for psycopg/pgvector."""
    return "[" + ",".join(str(float(value)) for value in values) + "]"
