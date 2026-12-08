"""MRR evaluation harness orchestration."""

import dataclasses
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal, Optional

from app.config import settings
from app.eval.corpus_profile import (
    CorpusProfile,
    index_limit_for_profile,
    resolve_profile,
    golden_path_for_profile,
)
from app.eval.mrr import run_eval
from app.repositories.interfaces import ISearchRepository


class EvalService:
    def __init__(self, search_repo: ISearchRepository) -> None:
        self._search_repo = search_repo

    async def run_evaluation(
        self,
        mode: Literal["auto", "keyword", "vector"],
        corpus: Optional[CorpusProfile] = None,
    ):
        async def internal_search(query: str) -> List[str]:
            if mode == "auto":
                results, _, _ = await self._search_repo.hybrid_search(
                    query=query, size=10, page=1
                )
                return [r.id for r in results]
            if mode == "keyword":
                raw = await self._search_repo.keyword_search(
                    query=query, page=1, size=10, filters={}
                )
                return [r.id for r in raw["results"]]
            raw = await self._search_repo.vector_search(query=query, page=1, size=10)
            return [r.id for r in raw["results"]]

        profile = resolve_profile(corpus, settings.corpus_profile)
        golden_path = str(golden_path_for_profile(profile))
        eval_result = await run_eval(
            search_fn=internal_search,
            golden_path=golden_path,
            mode=mode,
            k=10,
            corpus_profile=profile,
            index_limit=index_limit_for_profile(profile),
        )

        try:
            commit_hash = (
                subprocess.check_output(["git", "rev-parse", "--short", "HEAD"])
                .decode("ascii")
                .strip()
            )
        except Exception:
            commit_hash = "unknown"

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        results_dir = Path("app/eval/results")
        results_dir.mkdir(parents=True, exist_ok=True)
        filepath = results_dir / f"{timestamp}_{commit_hash}.json"

        with filepath.open("w", encoding="utf-8") as file:
            json.dump(dataclasses.asdict(eval_result), file, indent=2)

        return eval_result