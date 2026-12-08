"""Unit tests for corpus profile resolution (no ES required)."""

from app.eval.corpus_profile import (
    golden_path_for_profile,
    index_limit_for_profile,
    resolve_index_limit,
    resolve_profile,
)


def test_index_limit_by_profile() -> None:
    assert index_limit_for_profile("local_5k") == 5000
    assert index_limit_for_profile("full") is None


def test_resolve_index_limit_explicit() -> None:
    assert resolve_index_limit("local_5k", None) == 5000
    assert resolve_index_limit("local_5k", 0) is None
    assert resolve_index_limit("full", 5000) == 5000


def test_golden_paths() -> None:
    assert golden_path_for_profile("full").name == "golden.json"
    assert golden_path_for_profile("local_5k").name == "golden_local_5k.json"


def test_resolve_profile_override() -> None:
    assert resolve_profile(None, "local_5k") == "local_5k"
    assert resolve_profile("full", "local_5k") == "full"