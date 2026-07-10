import pandas as pd
import json
from elasticsearch import Elasticsearch
from tqdm import tqdm
from app.config import settings


def load_data():
    # 1. Reads ./data/movies_metadata.csv with pandas
    try:
        df = pd.read_csv('./data/movies_metadata.csv')
    except FileNotFoundError:
        print("Error: movies_metadata.csv not found in the data/ directory.")
        return

    print("Initial data rows:", len(df))

    # 2. Cleans: drop rows missing title or overview, parse genres from JSON string, extract year from release_date
    df.dropna(subset=['title', 'overview', 'genres', 'release_date'], inplace=True)
    print("Rows after dropping NaNs:", len(df))

    # Parse genres
    def parse_genres(genres_str):
        try:
            genres_list = json.loads(genres_str)
            return [g['name'] for g in genres_list]
        except (json.JSONDecodeError, TypeError):
            return []

    df['genres'] = df['genres'].apply(parse_genres)
    # Filter out rows where genres parsing failed (resulted in empty list)
    df = df[df['genres'].apply(len) > 0]
    print("Rows after parsing genres:", len(df))

    # Extract year from release_date
    df['release_date'] = pd.to_datetime(df['release_date'], errors='coerce')
    df.dropna(subset=['release_date'], inplace=True)
    df['year'] = df['release_date'].dt.year.astype(int)
    print("Rows after extracting year:", len(df))

    # Select and rename columns for Elasticsearch
    df = df.rename(columns={'id': 'movie_id'})
    df = df[['movie_id', 'title', 'overview', 'genres', 'year']]

    # Ensure movie_id is string
    df['movie_id'] = df['movie_id'].astype(str)

    print("Data cleaning complete. Sample data:")
    print(df.head())

    # 3. Creates ES index "movies" with mappings
    es = Elasticsearch(hosts=[settings.es_url])

    index_name = "movies"
    if es.indices.exists(index=index_name):
        es.indices.delete(index=index_name)
        print(f"Existing index '{index_name}' deleted.")

    mappings = {
        "mappings": {
            "properties": {
                "title": {"type": "text", "analyzer": "english", "boost": 2.0},
                "overview": {"type": "text", "analyzer": "english"},
                "genres": {"type": "keyword"},
                "year": {"type": "integer"},
                "movie_id": {"type": "keyword", "index": True},
                "title_suggest": {"type": "completion"}
            }
        }
    }
    es.indices.create(index=index_name, body=mappings)
    print(f"Index '{index_name}' created with mappings.")

    # 4. Bulk indexes first 5000 rows, batch size 200
    # 5. Progress bar with tqdm
    documents = df.head(5000).to_dict(orient='records')
    batch_size = 200

    for i in tqdm(range(0, len(documents), batch_size), desc="Indexing documents"):
        batch = documents[i:i + batch_size]
        actions = [
            {
                "_index": index_name,
                "_id": doc["movie_id"],
                "_source": {
                    **doc,
                    "title_suggest": doc["title"]
                }
            }
            for doc in batch
        ]
        es.bulk(operations=actions)

    print("\nBulk indexing complete.")

    es.close()


if __name__ == "__main__":
    load_data()
