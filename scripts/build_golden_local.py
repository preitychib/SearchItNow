"""
Filter app/eval/golden.json to queries evaluable on the local 5k index slice.

Keeps a query when at least one relevant_id appears in the same row ordering
used by scripts/load_data.py (first INDEX_LIMIT / local_5k cleaned rows).

Regenerate after changing golden.json or the cleaning pipeline:

    python scripts/build_golden_local.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.eval.corpus_profile import DEFAULT_LOCAL_INDEX_LIMIT, golden_path_for_profile
from app.ingest.corpus_slice import movie_ids_in_index_slice

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FULL_GOLDEN = PROJECT_ROOT / "app" / "eval" / "golden.json"
LOCAL_TAG = "[corpus: local_5k slice]"


def build_local_golden(
    limit: int | None,
    source_path: Path = FULL_GOLDEN,
) -> list[dict[str, object]]:
    with source_path.open(encoding="utf-8") as fh:
        full_queries: list[dict[str, object]] = json.load(fh)

    indexed_ids = movie_ids_in_index_slice(limit)
    local_queries: list[dict[str, object]] = []
    skipped = 0

    for entry in full_queries:
        relevant = [str(rid) for rid in entry["relevant_ids"]]
        if not any(rid in indexed_ids for rid in relevant):
            skipped += 1
            continue
        notes = str(entry.get("notes", "")).strip()
        if LOCAL_TAG not in notes:
            notes = f"{notes} {LOCAL_TAG}".strip() if notes else LOCAL_TAG
        local_queries.append({**entry, "notes": notes})

    print(
        f"Indexed slice size: {len(indexed_ids)} movie ids "
        f"(limit={limit if limit is not None else 'full'})"
    )
    print(f"Golden queries kept: {len(local_queries)} (skipped {skipped} with no in-slice labels)")
    return local_queries


def main() -> None:
    limit = settings.effective_index_limit
    slice_limit = limit if limit is not None else DEFAULT_LOCAL_INDEX_LIMIT
    if limit is None:
        print(
            f"Note: CORPUS_PROFILE=full — using first {DEFAULT_LOCAL_INDEX_LIMIT} "
            "cleaned rows for local golden filtering.",
        )

    output_path = golden_path_for_profile("local_5k")
    queries = build_local_golden(limit=slice_limit)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(queries, fh, indent=2)
        fh.write("\n")

    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()