"""Autocomplete suggestions."""

from app.repositories.interfaces import ISearchRepository


class AutocompleteService:
    def __init__(self, search_repo: ISearchRepository) -> None:
        self._search_repo = search_repo

    async def suggest(self, q: str, size: int) -> list[str]:
        return await self._search_repo.autocomplete(prefix=q, size=size)