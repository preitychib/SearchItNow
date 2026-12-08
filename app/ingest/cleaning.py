"""Shared pandas cleaning helpers for indexing scripts (no ES client)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CSV_PATH = PROJECT_ROOT / "data" / "movies_metadata.csv"


def is_usable_movie_id(value: object) -> bool:
    """True when the metadata id can be stored as a movie id."""
    if value is None:
        return False
    text = str(value).strip()
    if text == "" or text.lower() == "nan":
        return False
    try:
        number = float(text)
    except ValueError:
        return False
    return number.is_integer() and number >= 0


def parse_genres(genres_str: object) -> list[str]:
    """Parse a genres cell into name strings."""
    if not isinstance(genres_str, str):
        return []
    try:
        parsed: object = ast.literal_eval(genres_str)
    except (ValueError, SyntaxError):
        try:
            parsed = json.loads(genres_str)
        except (json.JSONDecodeError, TypeError):
            return []
    if not isinstance(parsed, list):
        return []
    names: list[str] = []
    for item in parsed:
        if isinstance(item, dict):
            name = item.get("name")
            if isinstance(name, str) and name:
                names.append(name)
    return names