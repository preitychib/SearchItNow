"""Shared cleaning + corpus slice helpers for load_data and golden filtering."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from app.ingest.cleaning import CSV_PATH, is_usable_movie_id, parse_genres


def load_cleaned_dataframe(csv_path: Path | None = None) -> pd.DataFrame:
    """Apply the same filters as scripts/load_data.py before indexing."""
    path = csv_path or CSV_PATH
    df = pd.read_csv(path, low_memory=False)
    df = df[df["id"].map(is_usable_movie_id)].copy()
    df.dropna(subset=["title", "overview", "genres", "release_date"], inplace=True)
    df["genres"] = df["genres"].apply(parse_genres)
    df = df[df["genres"].apply(len) > 0]
    df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce")
    df.dropna(subset=["release_date"], inplace=True)
    df["year"] = df["release_date"].dt.year.astype(int)
    df = df.rename(columns={"id": "movie_id"})
    df = df[["movie_id", "title", "overview", "genres", "year"]]
    df["movie_id"] = df["movie_id"].astype(str)
    return df


def movie_ids_in_index_slice(limit: Optional[int]) -> set[str]:
    """Movie IDs that load_data would index for the given row cap (None = full)."""
    df = load_cleaned_dataframe()
    if limit is not None:
        df = df.head(limit)
    return set(df["movie_id"].tolist())