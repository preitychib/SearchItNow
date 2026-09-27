import ast
import json
import sys
from pathlib import Path

import pandas as pd
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
from tqdm import tqdm

# Allow running as `python scripts/load_data.py` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "movies_metadata.csv"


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
    """Parse a genres cell into name strings.

    The Kaggle file stores Python literals with single quotes. Fall back to
    JSON for rows that are already double-quoted JSON.
    """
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


def load_data() -> None:
    # 1. Reads ./data/movies_metadata.csv with pandas
    try:
        df = pd.read_csv(CSV_PATH, low_memory=False)
    except FileNotFoundError:
        print(f"Error: movies_metadata.csv not found at {CSV_PATH}.")
        sys.exit(1)

    print("Initial data rows:", len(df))

    # A few metadata rows are shifted and store a date in the id column.
    df = df[df["id"].map(is_usable_movie_id)].copy()
    df["id"] = df["id"].map(lambda value: str(int(float(str(value).strip()))))
    print("Rows after dropping invalid movie ids:", len(df))

    # 2. Cleans: drop rows missing title or overview, parse genres, extract year from release_date
    df.dropna(subset=["title", "overview", "genres", "release_date"], inplace=True)
    print("Rows after dropping NaNs:", len(df))

    df["genres"] = df["genres"].apply(parse_genres)
    # Filter out rows where genres parsing failed (resulted in empty list)
    df = df[df["genres"].apply(len) > 0]
    print("Rows after parsing genres:", len(df))

    # Extract year from release_date
    df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce")
    df.dropna(subset=["release_date"], inplace=True)
    df["year"] = df["release_date"].dt.year.astype(int)
    print("Rows after extracting year:", len(df))

    # Select and rename columns for Elasticsearch
    df = df.rename(columns={"id": "movie_id"})
    df = df[["movie_id", "title", "overview", "genres", "year"]]

    # Ensure movie_id is string
    df["movie_id"] = df["movie_id"].astype(str)

    if df.empty:
        print("Error: cleaning produced zero rows. Not contacting Elasticsearch.")
        sys.exit(1)

    print("Data cleaning complete. Sample data:")
    print(df.head())

    # 3. Creates ES index "movies" with mappings
    es = Elasticsearch(hosts=[settings.es_url])
    try:
        index_name = "movies"
        if es.indices.exists(index=index_name):
            es.indices.delete(index=index_name)
            print(f"Existing index '{index_name}' deleted.")

        # Field-level boost is rejected by Elasticsearch 8 mappings.
        mappings = {
            "properties": {
                "title": {"type": "text", "analyzer": "english"},
                "overview": {"type": "text", "analyzer": "english"},
                "genres": {"type": "keyword"},
                "year": {"type": "integer"},
                "movie_id": {"type": "keyword", "index": True},
                "title_suggest": {"type": "completion"},
            }
        }
        es.indices.create(index=index_name, mappings=mappings)
        print(f"Index '{index_name}' created with mappings.")

        # 4. Bulk indexes first 5000 rows, batch size 200
        # 5. Progress bar with tqdm
        documents = df.head(5000).to_dict(orient="records")
        batch_size = 200
        indexed_count = 0

        for i in tqdm(range(0, len(documents), batch_size), desc="Indexing documents"):
            batch = documents[i : i + batch_size]
            actions = [
                {
                    "_index": index_name,
                    "_id": str(doc["movie_id"]),
                    "_source": {
                        **doc,
                        "movie_id": str(doc["movie_id"]),
                        "year": int(doc["year"]),
                        "title_suggest": doc["title"],
                    },
                }
                for doc in batch
            ]
            success_count, _errors = bulk(es, actions, raise_on_error=True)
            indexed_count += success_count

        es.indices.refresh(index=index_name)
        print(f"\nBulk indexing complete. Indexed {indexed_count} documents.")
        if indexed_count == 0:
            print("Error: indexed 0 documents.")
            sys.exit(1)
    finally:
        es.close()


if __name__ == "__main__":
    load_data()
