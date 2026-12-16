import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))

from ingest import Block, Meta, _clean, _make_citekey, _normalize_author, chunk


def test_clean_rejoins_hyphenated_lines():
    assert _clean("auto-\nmazione   dei dati") == "automazione dei dati"
    assert "\x00" not in _clean("test\x00o")


def test_normalize_author_uses_family_given_order():
    assert _normalize_author("Umberto Eco") == "Eco, Umberto"
    assert _normalize_author("Eco, Umberto") == "Eco, Umberto"


def test_make_citekey_is_stable_and_ascii():
    meta = Meta(title="L'Été des idées", authors=["Rossi, Anna"], year=2024)
    assert _make_citekey(meta) == "rossi2024idees"


def test_chunk_keeps_sections_separate():
    blocks = [
        Block("uno due", "Capitolo 1", 1),
        Block("tre quattro", "Capitolo 1", 1),
        Block("cinque sei", "Capitolo 2", 2),
    ]
    groups = chunk(blocks)
    assert [[passage.section for passage in group] for group in groups] == [
        ["Capitolo 1"],
        ["Capitolo 2"],
    ]
