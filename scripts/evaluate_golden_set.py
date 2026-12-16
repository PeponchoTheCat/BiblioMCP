"""Evaluate retrieval against tests/golden_set.json.

The script uses the read-only MCP search function through the database-facing
server module, so it measures the same hybrid ranking used by clients.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "app"))

import server


def main() -> None:
    golden = json.loads((ROOT / "tests/golden_set.json").read_text(encoding="utf-8"))
    hits = 0
    reciprocal_rank_sum = 0.0
    for case in golden:
        result = server.search_library(case["query"], top_k=10)
        ids = [hit["chunk_id"] for hit in result["hits"]]
        with server._db() as conn:
            rows = conn.execute(
                "SELECT c.id, w.source_path FROM chunks c JOIN works w ON w.id = c.work_id WHERE c.id = ANY(%s)",
                (ids,),
            ).fetchall()
        sources = {chunk_id: Path(source_path).name for chunk_id, source_path in rows}
        matched = next(
            (index + 1 for index, chunk_id in enumerate(ids)
             if any(expected == sources.get(chunk_id) for expected in case["expected_files"])),
            None,
        )
        if matched:
            hits += 1
            reciprocal_rank_sum += 1 / matched
        print(f'{case["id"]}: rank={matched or "-"}')
    total = len(golden)
    print(f"hit_rate={hits / total:.3f}")
    print(f"mrr={reciprocal_rank_sum / total:.3f}")


if __name__ == "__main__":
    main()
