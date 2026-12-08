from typing import Literal, Optional

from fastapi import APIRouter, Depends

from app.dependencies import get_eval_service
from app.eval.corpus_profile import CorpusProfile
from app.services.eval_service import EvalService

router = APIRouter(tags=["eval"])


@router.get("/eval/run")
async def run_evaluation(
    mode: Literal["auto", "keyword", "vector"] = "auto",
    corpus: Optional[CorpusProfile] = None,
    eval_service: EvalService = Depends(get_eval_service),
):
    """Runs MRR@10 using the golden set that matches the corpus profile.

    ``corpus`` overrides ``CORPUS_PROFILE`` from settings/env for this run only.
    Use ``local_5k`` after a 5k index load; use ``full`` after full re-index + embed.
    """
    return await eval_service.run_evaluation(mode=mode, corpus=corpus)