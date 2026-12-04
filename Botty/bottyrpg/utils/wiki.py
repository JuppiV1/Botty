"""Minimal async MediaWiki client (replaces the unavailable ``aiowiki`` dependency)."""
from __future__ import annotations

import aiohttp


class PageNotFound(Exception):
    pass


class Page:
    def __init__(self, wiki: Wiki, title: str) -> None:
        self.wiki = wiki
        self.title = title

    async def summary(self) -> str:
        data = await self.wiki._get(
            action="query", prop="extracts", exintro=1, explaintext=1, redirects=1, titles=self.title
        )
        pages = data.get("query", {}).get("pages", {})
        if not pages:
            raise PageNotFound(self.title)
        return next(iter(pages.values())).get("extract", "") or ""


class Wiki:
    def __init__(self, api_url: str, session: aiohttp.ClientSession) -> None:
        self.api_url = api_url
        self.session = session

    @classmethod
    def wikipedia(cls, lang: str, session: aiohttp.ClientSession) -> Wiki:
        return cls(f"https://{lang}.wikipedia.org/w/api.php", session)

    async def _get(self, **params) -> dict:
        params["format"] = "json"
        async with self.session.get(self.api_url, params=params) as resp:
            return await resp.json(content_type=None)

    async def opensearch(self, query: str, limit: int = 1) -> list[Page]:
        data = await self._get(action="opensearch", search=query, limit=limit)
        return [Page(self, title) for title in data[1]] if len(data) > 1 else []
