"""Corpus profile config: local 5k dev slice vs full dataset."""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal, Optional

CorpusProfile = Literal["local_5k", "full"]

DEFAULT_LOCAL_INDEX_LIMIT: Final[int] = 5000

GOLDEN_PATHS: Final[dict[CorpusProfile, str]] = {
    "local_5k": "app/eval/golden_local_5k.json",
    "full": "app/eval/golden.json",
}


def golden_path_for_profile(profile: CorpusProfile) -> Path:
    """Return the golden eval file path for a corpus profile."""
    return Path(GOLDEN_PATHS[profile])


def index_limit_for_profile(profile: CorpusProfile) -> Optional[int]:
    """Row cap for load_data cleaning order; None means index entire cleaned CSV."""
    if profile == "local_5k":
        return DEFAULT_LOCAL_INDEX_LIMIT
    return None


def resolve_index_limit(
    profile: CorpusProfile,
    explicit_limit: Optional[int],
) -> Optional[int]:
    """Apply INDEX_LIMIT env override (0 or negative sentinel = full corpus)."""
    if explicit_limit is None:
        return index_limit_for_profile(profile)
    if explicit_limit <= 0:
        return None
    return explicit_limit


def resolve_profile(
    profile: Optional[CorpusProfile],
    default: CorpusProfile,
) -> CorpusProfile:
    """Use explicit eval/API override when set, otherwise settings default."""
    return profile if profile is not None else default