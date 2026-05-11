from __future__ import annotations

from app.schemas import IndexedRepo
from app.services.github_fetcher import GitHubFetcher


class RepoIndexStore:
    def __init__(self, fetcher: GitHubFetcher):
        self.fetcher = fetcher
        self._repos: dict[str, IndexedRepo] = {}

    async def ensure_indexed(self, repo_url: str) -> IndexedRepo:
        key = repo_url.strip()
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
        return self._repos.get(repo_url.strip())
