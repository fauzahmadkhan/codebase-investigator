from __future__ import annotations
import asyncio

from app.schemas import IndexedRepo
from app.services.github_fetcher import GitHubFetcher


class RepoIndexStore:
    def __init__(self, fetcher: GitHubFetcher):
        self.fetcher = fetcher
        self._repos: dict[str, IndexedRepo] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def ensure_indexed(self, repo_url: str) -> IndexedRepo:
        key = self._normalize_key(repo_url)
        existing = self._repos.get(key)
        if existing:
            return existing

        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            existing = self._repos.get(key)
            if existing:
                return existing

            owner, name, branch, files = await self.fetcher.fetch_repo_files(key)
            if not files:
                raise ValueError("No eligible text files found for indexing.")

            indexed = IndexedRepo(repo_url=key, owner=owner, name=name, branch=branch, files=files)
            self._repos[key] = indexed
            return indexed

    def get(self, repo_url: str) -> IndexedRepo | None:
        return self._repos.get(self._normalize_key(repo_url))

    def invalidate(self, repo_url: str) -> None:
        key = self._normalize_key(repo_url)
        self._repos.pop(key, None)

    @staticmethod
    def _normalize_key(repo_url: str) -> str:
        return repo_url.strip().rstrip("/")
