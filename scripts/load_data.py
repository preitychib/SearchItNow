import sys
from pathlib import Path

import pandas as pd
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
from tqdm import tqdm

# Allow running as `python scripts/load_data.py` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.ingest.cleaning import CSV_PATH, is_usable_movie_id, parse_genres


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

        # 4. Bulk index per CORPUS_PROFILE / INDEX_LIMIT (None = full cleaned CSV)
        # 5. Progress bar with tqdm
        limit = settings.effective_index_limit
        if limit is not None:
            documents = df.head(limit).to_dict(orient="records")
            print(f"Indexing dev slice: first {limit} cleaned rows (CORPUS_PROFILE={settings.corpus_profile}).")
        else:
            documents = df.to_dict(orient="records")
            print(f"Indexing full cleaned corpus ({len(documents)} rows).")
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
