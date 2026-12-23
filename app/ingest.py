"""Ingestion incrementale di cartelle con PDF ed EPUB nello schema di schema.sql.

Uso:
    python ingest.py /percorso/biblioteca [/altra/cartella ...] [--prune] [--force]

- Un file gia' indicizzato con lo stesso hash viene saltato; se l'hash cambia viene re-indicizzato.
- --prune elimina dal DB le opere i cui file non esistono piu'.
- Metadati: se accanto al file c'e' <nome>.meta.json (vedi README) ha la precedenza
  sui metadati interni del PDF/EPUB, che spesso sono incompleti o sbagliati.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from common import EMBED_MODEL, connect, embed, to_vec
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeRemainingColumn

PASSAGE_WORDS = 350       # unita' di retrieval
PARENT_PASSAGES = 4       # un parent = ~4 passaggi consecutivi della stessa sezione (~1400 parole)
MIN_CHARS_PER_PAGE = 40   # sotto questa soglia la pagina e' considerata senza testo (scansione)
EMBED_BATCH = 32
console = Console()
progress_console = Console(stderr=True)


# ---------------------------------------------------------------------------- modello interno

@dataclass
class Block:
    text: str
    section: str          # "Cap. 3 > 3.2 Metodo"
    page: int | None      # pagina fisica 1-based (None per EPUB)


@dataclass
class Meta:
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    item_type: str | None = None
    publisher: str | None = None
    doi: str | None = None
    isbn: str | None = None
    lang: str | None = None
    citekey: str | None = None
    collections: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------- PDF

def parse_pdf(path: Path) -> tuple[Meta, list[Block], list[str]]:
    import pymupdf

    warnings: list[str] = []
    doc = pymupdf.open(path)
    md = doc.metadata or {}
    meta = Meta(
        title=(md.get("title") or "").strip() or path.stem,
        authors=_split_authors(md.get("author") or ""),
        year=_year(md.get("creationDate") or ""),
        item_type="document",
    )

    # Sezioni dalla TOC: per ogni pagina, il percorso della voce piu' recente (livelli 1-2).
    toc = [(lvl, title.strip(), page) for lvl, title, page, *_ in doc.get_toc() if lvl <= 2 and page > 0]
    section_at: dict[int, str] = {}
    current: dict[int, str] = {}
    toc_idx = 0
    for pno in range(1, doc.page_count + 1):
        while toc_idx < len(toc) and toc[toc_idx][2] <= pno:
            lvl, title, _ = toc[toc_idx]
            current[lvl] = title
            for deeper in [k for k in current if k > lvl]:
                del current[deeper]
            toc_idx += 1
        section_at[pno] = " > ".join(current[k] for k in sorted(current))

    # Testo per blocchi (approssimano i paragrafi), con rimozione di header/footer ripetuti.
    pages: list[list[str]] = []
    empty_pages = 0
    for page in doc:
        blocks = [b[4].strip() for b in page.get_text("blocks", sort=True) if b[6] == 0 and b[4].strip()]
        if sum(len(b) for b in blocks) < MIN_CHARS_PER_PAGE:
            empty_pages += 1
        pages.append(blocks)
    if doc.page_count and empty_pages / doc.page_count > 0.5:
        warnings.append(
            f"{empty_pages}/{doc.page_count} pagine senza testo: probabile scansione. "
            "Passa il file a OCR (es. ocrmypdf) e re-indicizza."
        )

    repeated = _repeated_lines(pages)
    out: list[Block] = []
    for pno, blocks in enumerate(pages, start=1):
        for b in blocks:
            norm = _norm_line(b)
            if norm in repeated or re.fullmatch(r"\d{1,4}", b):
                continue
            out.append(Block(text=_clean(b), section=section_at.get(pno, ""), page=pno))
    return meta, out, warnings


def _repeated_lines(pages: list[list[str]]) -> set[str]:
    """Blocchi brevi che compaiono identici (a meno dei numeri) su >=30% delle pagine: testatine e pie' di pagina."""
    if len(pages) < 5:
        return set()
    counts = Counter()
    for blocks in pages:
        counts.update({_norm_line(b) for b in blocks if len(b) < 120})
    return {line for line, n in counts.items() if n >= 0.3 * len(pages)}


def _norm_line(s: str) -> str:
    return re.sub(r"\d+", "#", s.strip().lower())


# ---------------------------------------------------------------------------- EPUB

def parse_epub(path: Path) -> tuple[Meta, list[Block], list[str]]:
    import ebooklib
    from bs4 import BeautifulSoup
    from ebooklib import epub

    book = epub.read_epub(str(path))

    def dc(name: str) -> list[str]:
        return [v for v, _ in book.get_metadata("DC", name)]

    ids = dc("identifier")
    meta = Meta(
        title=(dc("title") or [path.stem])[0],
        authors=[_normalize_author(a) for a in dc("creator")],
        year=_year((dc("date") or [""])[0]),
        item_type="book",
        publisher=(dc("publisher") or [None])[0],
        lang=((dc("language") or [None])[0] or None),
        isbn=next((re.sub(r"[^0-9Xx]", "", i) for i in ids if re.search(r"97[89][\d-]{10,}", i)), None),
    )

    out: list[Block] = []
    for idref, _ in book.spine:
        item = book.get_item_with_id(idref)
        if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        soup = BeautifulSoup(item.get_content(), "html.parser")
        section = ""
        for el in soup.find_all(["h1", "h2", "h3", "p", "li", "blockquote"]):
            text = _clean(el.get_text(" "))
            if not text:
                continue
            if el.name in ("h1", "h2"):
                section = text[:200]
                continue
            if el.name == "h3":
                section = (section.split(" > ")[0] + " > " + text[:200]) if section else text[:200]
                continue
            out.append(Block(text=text, section=section, page=None))
    return meta, out, []


# ---------------------------------------------------------------------------- chunking

@dataclass
class Passage:
    text: str
    section: str
    page_start: int | None
    page_end: int | None


def chunk(blocks: list[Block]) -> list[list[Passage]]:
    """Passaggi di ~PASSAGE_WORDS parole che non attraversano i confini di sezione,
    raggruppati in parent di PARENT_PASSAGES passaggi consecutivi della stessa sezione."""
    passages: list[Passage] = []
    buf: list[Block] = []
    words = 0

    def flush():
        nonlocal buf, words
        if buf:
            pages = [b.page for b in buf if b.page is not None]
            passages.append(Passage(
                text="\n".join(b.text for b in buf),
                section=buf[0].section,
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
            ))
        buf, words = [], 0

    for b in blocks:
        if buf and b.section != buf[0].section:
            flush()
        n = len(b.text.split())
        if buf and words + n > PASSAGE_WORDS * 1.3:
            flush()
        buf.append(b)
        words += n
        if words >= PASSAGE_WORDS:
            flush()
    flush()

    groups: list[list[Passage]] = []
    for p in passages:
        if groups and groups[-1][0].section == p.section and len(groups[-1]) < PARENT_PASSAGES:
            groups[-1].append(p)
        else:
            groups.append([p])
    return groups


def header(meta: Meta, section: str, ps: int | None, pe: int | None) -> str:
    authors = "; ".join(meta.authors[:3]) + (" et al." if len(meta.authors) > 3 else "")
    parts = [f"{authors or 'Autore sconosciuto'} ({meta.year or 's.d.'}). {meta.title}."]
    if section:
        parts.append(f"{section}.")
    if ps:
        parts.append(f"p. {ps}" + (f"-{pe}" if pe and pe != ps else "") + ".")
    return " ".join(parts)


# ---------------------------------------------------------------------------- DB

def ingest_file(conn, path: Path, force: bool) -> str:
    side = _sidecar(path)
    # L'hash include il sidecar: correggere i metadati fa re-indicizzare l'opera.
    file_hash = _sha256(path) + (":" + _md5(side.read_text(encoding="utf-8")) if side else "")
    row = conn.execute("SELECT id, file_hash FROM works WHERE source_path = %s", (str(path),)).fetchone()
    if row and row[1] == file_hash and not force:
        return "invariato"

    parser = parse_pdf if path.suffix.lower() == ".pdf" else parse_epub
    meta, blocks, warnings = parser(path)
    _apply_sidecar(meta, path)
    for w in warnings:
        progress_console.print(f"  ! {path.name}: {w}", style="yellow")
    groups = chunk(blocks)
    if not groups:
        return "nessun testo estraibile"

    with conn.transaction():
        if row:
            conn.execute("DELETE FROM works WHERE id = %s", (row[0],))  # ON DELETE CASCADE sui chunk
        citekey = _unique_citekey(conn, meta.citekey or _make_citekey(meta))
        work_id = conn.execute(
            """INSERT INTO works (citekey, title, authors, year, item_type, publisher, doi, isbn, lang,
                                  collections, tags, csl_json, source_path, file_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (citekey, meta.title, meta.authors, meta.year, meta.item_type, meta.publisher, meta.doi,
             meta.isbn, meta.lang, meta.collections, meta.tags, json.dumps(_csl(meta, citekey)),
             str(path), file_hash),
        ).fetchone()[0]

        pending: list[tuple[int, str]] = []  # (chunk_id, testo da embeddare)
        for group in groups:
            ps = min((p.page_start for p in group if p.page_start), default=None)
            pe = max((p.page_end for p in group if p.page_end), default=None)
            parent_text = "\n\n".join(p.text for p in group)
            parent_id = conn.execute(
                """INSERT INTO chunks (work_id, level, section_path, page_start, page_end, context_header,
                                       content, content_hash)
                   VALUES (%s,'section',%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (work_id, content_hash) DO NOTHING RETURNING id""",
                (work_id, group[0].section, ps, pe, header(meta, group[0].section, ps, pe),
                 parent_text, _md5("S" + parent_text)),
            ).fetchone()
            if parent_id is None:
                continue  # sezione duplicata nello stesso file
            for p in group:
                h = header(meta, p.section, p.page_start, p.page_end)
                cid = conn.execute(
                    """INSERT INTO chunks (work_id, parent_id, level, section_path, page_start, page_end,
                                           context_header, content, content_hash, embed_model)
                       VALUES (%s,%s,'passage',%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (work_id, content_hash) DO NOTHING RETURNING id""",
                    (work_id, parent_id[0], p.section, p.page_start, p.page_end, h, p.text,
                     _md5("P" + p.text), EMBED_MODEL),
                ).fetchone()
                if cid:
                    pending.append((cid[0], f"{h}\n{p.text}"))

        for i in range(0, len(pending), EMBED_BATCH):
            batch = pending[i:i + EMBED_BATCH]
            vecs = embed([t for _, t in batch])
            with conn.cursor() as cur:
                cur.executemany("UPDATE chunks SET embedding = %s WHERE id = %s",
                                [(to_vec(v), cid) for (cid, _), v in zip(batch, vecs)])
    return f"indicizzato come [{citekey}], {len(pending)} passaggi"


def prune(conn, roots: list[Path]) -> int:
    rows = conn.execute("SELECT id, source_path FROM works").fetchall()
    gone = [wid for wid, p in rows
            if any(str(p).startswith(str(r)) for r in roots) and not Path(p).exists()]
    if gone:
        conn.execute("DELETE FROM works WHERE id = ANY(%s)", (gone,))
        conn.commit()
    return len(gone)


# ---------------------------------------------------------------------------- utilita'

def _sidecar(path: Path) -> Path | None:
    for side in (path.with_name(path.name + ".meta.json"), path.with_suffix(".meta.json")):
        if side.exists():
            return side
    return None


def _apply_sidecar(meta: Meta, path: Path) -> None:
    side = _sidecar(path)
    if side is None:
        return
    data = json.loads(side.read_text(encoding="utf-8"))
    for k, v in data.items():
        if hasattr(meta, k):
            setattr(meta, k, v)


def _split_authors(s: str) -> list[str]:
    parts = [p.strip() for p in re.split(r";|\band\b|&|\be\b", s) if p.strip()]
    return [_normalize_author(p) for p in parts]


def _normalize_author(a: str) -> str:
    a = a.strip()
    if "," in a or " " not in a:
        return a
    *first, last = a.split()
    return f"{last}, {' '.join(first)}"


def _year(s: str) -> int | None:
    m = re.search(r"(1[5-9]\d\d|20\d\d)", s)
    return int(m.group(1)) if m else None


def _make_citekey(meta: Meta) -> str:
    last = meta.authors[0].split(",")[0] if meta.authors else "anon"
    word = next((w for w in re.findall(r"\w+", meta.title) if len(w) > 3), "opera")
    raw = f"{last}{meta.year or 'sd'}{word}"
    raw = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]", "", raw).lower()


def _unique_citekey(conn, key: str) -> str:
    candidate, n = key, 0
    while conn.execute("SELECT 1 FROM works WHERE citekey = %s", (candidate,)).fetchone():
        n += 1
        candidate = f"{key}{chr(ord('a') + n - 1)}" if n <= 26 else f"{key}{n}"
    return candidate


def _csl(meta: Meta, citekey: str) -> dict:
    def name(a: str) -> dict:
        fam, _, giv = a.partition(",")
        return {"family": fam.strip(), "given": giv.strip()} if giv else {"literal": a}
    csl = {"id": citekey, "type": "book" if meta.item_type == "book" else "document", "title": meta.title,
           "author": [name(a) for a in meta.authors]}
    if meta.year:
        csl["issued"] = {"date-parts": [[meta.year]]}
    for k, ck in (("publisher", "publisher"), ("doi", "DOI"), ("isbn", "ISBN")):
        if getattr(meta, k):
            csl[ck] = getattr(meta, k)
    return csl


def _clean(s: str) -> str:
    s = s.replace("\x00", "").replace("­", "")   # NUL and soft hyphen
    s = re.sub(r"(\w)-\n(\w)", r"\1\2", s)            # parole spezzate a fine riga
    return re.sub(r"\s+", " ", s).strip()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk_ in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk_)
    return h.hexdigest()


def _md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()



def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="+", type=Path)
    ap.add_argument("--prune", action="store_true", help="rimuove dal DB i file non piu' presenti")
    ap.add_argument("--force", action="store_true", help="re-indicizza anche i file invariati")
    args = ap.parse_args()
    roots = [r.resolve() for r in args.roots]
    files = [
        (root, path)
        for root in roots
        for path in sorted(p for p in root.rglob("*") if p.suffix.lower() in (".pdf", ".epub"))
    ]

    with connect() as conn:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeRemainingColumn(),
            console=progress_console,
            transient=True,
        ) as progress:
            task = progress.add_task("Scanning library", total=len(files))
            for root, path in files:
                progress.update(task, description=f"Indexing {path.name}")
                try:
                    result = ingest_file(conn, path, args.force)
                    conn.commit()
                    console.print(f"[green]OK[/green] {path.relative_to(root)}: {result}")
                except (ImportError, OSError, RuntimeError, ValueError, psycopg.Error) as e:
                    conn.rollback()
                    progress_console.print(
                        f"[red]ERROR[/red] {path.relative_to(root)}: {type(e).__name__}: {e}",
                        style="red",
                    )
                finally:
                    progress.advance(task)
        if args.prune:
            removed = prune(conn, roots)
            console.print(f"[cyan]Pruned[/cyan] {removed} missing works")


if __name__ == "__main__":
    main()
