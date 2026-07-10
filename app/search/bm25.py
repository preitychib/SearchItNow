import time
from typing import List, Dict, Any, Optional

from elasticsearch import AsyncElasticsearch

from app.config import settings
from app.models.schemas import SearchResult


async def keyword_search(
    query: str,
    page: int = 1,
    size: int = 10,
    filters: Optional[Dict[str, Any]] = None,
    debug: bool = False,
    fuzziness: str = "AUTO"
) -> dict: # Changed return type to dict to include total_hits and query_time_ms
    es = AsyncElasticsearch(hosts=[settings.es_url])
    start_time = time.time()

    search_body = {
        "query": {
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^2", "overview"],
                            "analyzer": "english",
                            "fuzziness": fuzziness
                        }
                    }
                ],
                "filter": []
            }
        }
    }

    # Add filters
    if filters:
        if "genre" in filters:
            search_body["query"]["bool"]["filter"].append({"term": {"genres.keyword": filters["genre"]}})
        if "year_from" in filters:
            search_body["query"]["bool"]["filter"].append({"range": {"year": {"gte": filters["year_from"]}}})
        if "year_to" in filters:
            search_body["query"]["bool"]["filter"].append({"range": {"year": {"lte": filters["year_to"]}}})

    # Pagination
    from_ = (page - 1) * size

    # Debugging: include explanation
    if debug:
        search_body["explain"] = True

    response = await es.search(
        index="movies",
        body=search_body,
        from_=from_,
        size=size
    )

    end_time = time.time()
    query_time_ms = (end_time - start_time) * 1000

    hits = response['hits']['hits']
    total_hits = response['hits']['total']['value']

    results = []
    for hit in hits:
        source = hit['_source']
        explain_data = hit['_explanation'] if debug else None
        results.append(
            SearchResult(
                id=hit['_id'],
                title=source['title'],
                score=hit['_score'],
                overview=source['overview'],
                genres=source['genres'],
                year=source['year'],
                explain_data=explain_data
            )
        )
    
    await es.close()
    
    return {
        "results": results,
        "total_hits": total_hits,
        "query_time_ms": query_time_ms
    }
