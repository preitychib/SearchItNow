"""
scripts/embed.py

Loads sentence-transformers model 'all-MiniLM-L6-v2', fetches all movies
from Elasticsearch, embeds their 'title + " " + overview', and upserts them
into Qdrant collection 'movies'.
Supports resume by skipping movie_ids already indexed in Qdrant.
"""

import sys
import time
import uuid
from typing import List, Dict, Any, Set
from pathlib import Path

from elasticsearch import Elasticsearch
from elasticsearch.helpers import scan
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer
from tqdm import tqdm

# Allow running from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings


def get_existing_movie_ids(qdrant_client: QdrantClient) -> Set[str]:
    """Retrieve all movie_ids currently stored in Qdrant to support resume."""
    existing_ids = set()
    try:
        # Check if collection exists first by trying to get it
        qdrant_client.get_collection(collection_name="movies")
    except Exception:
        # If collection does not exist, there are no existing points
        return existing_ids

    # Scroll through all points to collect existing movie_ids
    offset = None
    while True:
        records, offset = qdrant_client.scroll(
            collection_name="movies",
            limit=1000,
            with_payload=["movie_id"],
            with_vectors=False,
            offset=offset
        )
        for record in records:
            if record.payload and "movie_id" in record.payload:
                existing_ids.add(str(record.payload["movie_id"]))
        if offset is None:
            break

    return existing_ids


def init_qdrant_collection(qdrant_client: QdrantClient):
    """Ensure the 'movies' collection exists in Qdrant with appropriate settings."""
    try:
        qdrant_client.get_collection(collection_name="movies")
        print("Qdrant collection 'movies' already exists.")
    except Exception:
        print("Creating Qdrant collection 'movies'...")
        qdrant_client.create_collection(
            collection_name="movies",
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )
        print("Qdrant collection 'movies' created successfully.")


def generate_stable_uuid(movie_id: str) -> str:
    """Generate a stable, valid UUID from a movie_id string for Qdrant."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"movie_{movie_id}"))


def main():
    start_time = time.time()

    # 1. Load sentence-transformers all-MiniLM-L6-v2 once at startup
    print("Loading SentenceTransformer model 'all-MiniLM-L6-v2'...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    print("Model loaded successfully.")

    # Initialize clients
    es_client = Elasticsearch(hosts=[settings.es_url])
    qdrant_client = QdrantClient(url=settings.qdrant_url)

    # Initialize Qdrant collection
    init_qdrant_collection(qdrant_client)

    # 5. Resume support: fetch existing movie_ids in Qdrant
    print("Checking for existing documents in Qdrant...")
    existing_movie_ids = get_existing_movie_ids(qdrant_client)
    print(f"Found {len(existing_movie_ids)} already indexed movies in Qdrant.")

    # 2. Fetch all movies from ES
    print("Fetching movies from Elasticsearch...")
    if not es_client.indices.exists(index="movies"):
        print("Error: 'movies' index does not exist in Elasticsearch. Run load_data.py first.")
        sys.exit(1)

    # Scan ES index to get all movies (fetching in scroll batches of 500)
    es_query = {"query": {"match_all": {}}}
    es_docs = list(scan(es_client, index="movies", query=es_query, size=500))
    total_es_docs = len(es_docs)
    print(f"Total movies found in ES: {total_es_docs}")

    # Filter out movies that have already been indexed in Qdrant
    pending_docs = []
    for doc in es_docs:
        source = doc["_source"]
        movie_id = str(source.get("movie_id"))
        if movie_id not in existing_movie_ids:
            pending_docs.append(source)

    total_pending = len(pending_docs)
    total_skipped = total_es_docs - total_pending
    print(f"Skipping {total_skipped} already embedded movies.")
    print(f"Pending movies to embed: {total_pending}")

    if total_pending == 0:
        print("All movies are already embedded in Qdrant. Exiting.")
        print(f"Total run time: {time.time() - start_time:.2f} seconds.")
        return

    # 4. Upsert in batches of 500
    batch_size = 500
    processed_count = 0

    # 6. tqdm progress bar showing docs/sec
    with tqdm(total=total_pending, desc="Embedding & indexing", unit="docs") as pbar:
        for i in range(0, total_pending, batch_size):
            batch = pending_docs[i:i + batch_size]
            
            texts_to_embed = []
            payloads = []
            point_ids = []

            for doc in batch:
                title = doc.get("title", "")
                overview = doc.get("overview", "")
                movie_id = str(doc.get("movie_id", ""))
                year = doc.get("year")
                genres = doc.get("genres", [])

                # 3. Embed title + " " + overview concatenation
                concat_text = f"{title} {overview}"
                texts_to_embed.append(concat_text)

                payloads.append({
                    "movie_id": movie_id,
                    "title": title,
                    "overview": overview,
                    "year": year,
                    "genres": genres
                })
                # Point ID must be a valid UUID or integer. Generate stable UUID based on movie_id.
                point_ids.append(generate_stable_uuid(movie_id))

            # Generate embeddings
            vectors = model.encode(texts_to_embed, show_progress_bar=False)

            # Build Qdrant points
            points = []
            for j in range(len(batch)):
                points.append(
                    PointStruct(
                        id=point_ids[j],
                        vector=vectors[j].tolist(),
                        payload=payloads[j]
                    )
                )

            # Upsert batch to Qdrant
            qdrant_client.upsert(
                collection_name="movies",
                points=points
            )

            batch_len = len(batch)
            processed_count += batch_len
            pbar.update(batch_len)

    # 7. Print total time at end
    total_time = time.time() - start_time
    print(f"\nEmbedding and Qdrant index population complete.")
    print(f"Processed: {processed_count} docs.")
    print(f"Total time elapsed: {total_time:.2f} seconds.")


if __name__ == "__main__":
    main()
