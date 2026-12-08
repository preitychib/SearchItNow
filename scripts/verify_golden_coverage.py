"""
Check that golden relevant_ids exist in Elasticsearch for the active corpus profile.

Exit code 0 when every query has at least one relevant document in the index.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from elasticsearch import AsyncElasticsearch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.eval.corpus_profile import CorpusProfile, golden_path_for_profile, resolve_profile


async def _fetch_existing_ids(es: AsyncElasticsearch, movie_ids: list[str]) -> set[str]:
    if not movie_ids:
        return set()
    body = {"docs": [{"_id": mid, "_index": "movies"} for mid in movie_ids]}
    response = await es.mget(body=body)
    docs = response.get("docs", [])
    return {doc["_id"] for doc in docs if doc.get("found")}


async def verify_golden(golden_path: Path) -> int:
    with golden_path.open(encoding="utf-8") as fh:
        queries = json.load(fh)

    all_relevant = sorted({str(rid) for entry in queries for rid in entry["relevant_ids"]})
    es = AsyncElasticsearch(hosts=[settings.es_url])
    try:
        indexed_relevant = await _fetch_existing_ids(es, all_relevant)
    finally:
        await es.close()

    failures: list[str] = []
    for entry in queries:
        rel = [str(rid) for rid in entry["relevant_ids"]]
        if not any(rid in indexed_relevant for rid in rel):
            failures.append(f"{entry['query']!r} -> {rel}")

    print(f"Golden file: {golden_path}")
    print(f"Queries: {len(queries)} | Unique relevant ids: {len(all_relevant)}")
    print(f"Relevant ids found in ES: {len(indexed_relevant)} / {len(all_relevant)}")

    if failures:
        print(f"\n{len(failures)} queries have no relevant id in the index:")
        for line in failures:
            print(f"  - {line}")
        return 1

    print("\nAll golden queries are evaluable against the current index.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify golden-set coverage in Elasticsearch.")
    parser.add_argument(
        "--corpus",
        choices=["local_5k", "full"],
        default=None,
        help="Which golden file to check (default: CORPUS_PROFILE from env).",
    )
    parser.add_argument("--golden", type=Path, default=None, help="Override golden JSON path.")
    args = parser.parse_args()

    profile: CorpusProfile = resolve_profile(args.corpus, settings.corpus_profile)
    golden_path = args.golden or golden_path_for_profile(profile)
    if not golden_path.exists():
        print(f"Golden file missing: {golden_path}", file=sys.stderr)
        print("Run: python scripts/build_golden_local.py  (for local_5k)", file=sys.stderr)
        sys.exit(2)

    raise SystemExit(asyncio.run(verify_golden(golden_path)))


if __name__ == "__main__":
    main()