from typing import List

from elasticsearch import AsyncElasticsearch

from app.config import settings


async def get_autocomplete_suggestions(prefix: str, size: int = 5) -> List[str]:
    es = AsyncElasticsearch(hosts=[settings.es_url])
    
    search_body = {
        "suggest": {
            "title-suggester": {
                "prefix": prefix,
                "completion": {
                    "field": "title_suggest",
                    "size": size,
                    "skip_duplicates": True
                }
            }
        }
    }

    response = await es.search(index="movies", body=search_body)
    
    suggestions = []
    if "suggest" in response and "title-suggester" in response["suggest"]:
        for option in response["suggest"]["title-suggester"][0]["options"]:
            suggestions.append(option["_source"]["title"])

    await es.close()
    return suggestions
