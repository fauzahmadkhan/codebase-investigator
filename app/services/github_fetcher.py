from __future__ import annotations

import base64
import re
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.schemas import RepoFile

GITHUB_API_BASE = "https://api.github.com"
GITHUB_URL_RE = re.compile(r"^https://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$")
SKIP_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    "vendor",
    "target",
}
TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".swift",
    ".kt",
    ".sql",
    ".html",
    ".css",
    ".xml",
    ".sh",
    ".dockerfile",
}
TEXT_FILENAMES = {
    "readme",
    "license",
    "makefile",
    "dockerfile",
    ".gitignore",
    ".env.example",
}


class GitHubFetcher:
    def __init__(self, settings: Settings):
        self.settings = settings

    def parse_repo_url(self, repo_url: str) -> tuple[str, str]:
        parsed = urlparse(repo_url.strip())
        cleaned = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        match = GITHUB_URL_RE.match(cleaned)
        if not match:
            raise ValueError("Invalid GitHub URL. Use format https://github.com/<owner>/<repo>")
        owner, name = match.groups()
        return owner, name

    async def fetch_repo_files(self, repo_url: str) -> tuple[str, str, str, dict[str, RepoFile]]:
        owner, name = self.parse_repo_url(repo_url)
        headers = self._build_headers()

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            default_branch = await self._get_default_branch(client, headers, owner, name)
            files = await self._walk_and_fetch_files(client, headers, owner, name, default_branch)

        return owner, name, default_branch, files

    async def _get_default_branch(
        self, client: httpx.AsyncClient, headers: dict[str, str], owner: str, name: str
    ) -> str:
        repo_endpoint = f"{GITHUB_API_BASE}/repos/{owner}/{name}"
        response = await client.get(repo_endpoint, headers=headers)
        if response.status_code == 404:
            raise ValueError("Repository not found or is private.")
        response.raise_for_status()
        payload = response.json()
        return payload.get("default_branch", "main")

    async def _walk_and_fetch_files(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        name: str,
        branch: str,
    ) -> dict[str, RepoFile]:
        stack = [""]
        files: dict[str, RepoFile] = {}
        total_chars = 0

        while stack:
            current_path = stack.pop()
            items = await self._fetch_contents(client, headers, owner, name, branch, current_path)

            for item in items:
                if self._reached_limits(files_count=len(files), total_chars=total_chars):
                    return files

                item_type = item.get("type")
                item_path = item.get("path", "")
                item_size = item.get("size", 0)

                if item_type == "dir":
                    if self._should_skip_dir(item_path):
                        continue
                    stack.append(item_path)
                    continue

                if item_type != "file":
                    continue

                if item_size <= 0 or item_size > self.settings.max_file_bytes:
                    continue
                if not self._is_text_like(item_path):
                    continue

                repo_file = await self._fetch_repo_file(client, headers, branch, item)
                if repo_file is None:
                    continue
                files[item_path] = repo_file
                total_chars += len(repo_file.content)

        return files

    def _build_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"
        return headers

    def _reached_limits(self, files_count: int, total_chars: int) -> bool:
        return (
            files_count >= self.settings.max_index_files
            or total_chars >= self.settings.max_total_chars
        )

    async def _fetch_contents(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        name: str,
        branch: str,
        path: str,
    ) -> list[dict]:
        contents_endpoint = f"{GITHUB_API_BASE}/repos/{owner}/{name}/contents/{path}"
        response = await client.get(contents_endpoint, headers=headers, params={"ref": branch})
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, list) else [payload]

    async def _fetch_repo_file(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        branch: str,
        item: dict,
    ) -> RepoFile | None:
        file_detail = await client.get(item["url"], headers=headers, params={"ref": branch})
        file_detail.raise_for_status()
        detail_payload = file_detail.json()
        content = self._decode_text_content(detail_payload.get("content"))
        if content is None or not content.strip():
            return None

        return RepoFile(
            path=item.get("path", ""),
            sha=detail_payload.get("sha"),
            content=content,
            line_count=content.count("\n") + 1,
            size_bytes=len(content.encode("utf-8")),
        )

    @staticmethod
    def _decode_text_content(encoded_content: str | None) -> str | None:
        if not encoded_content:
            return None
        return base64.b64decode(encoded_content).decode("utf-8", errors="ignore")

    @staticmethod
    def _should_skip_dir(path: str) -> bool:
        parts = path.split("/")
        return any(part in SKIP_DIRS for part in parts)

    @staticmethod
    def _is_text_like(path: str) -> bool:
        lowered = path.lower()
        file_name = lowered.split("/")[-1]
        if file_name in TEXT_FILENAMES:
            return True
        if lowered.endswith("dockerfile"):
            return True
        extension = "." + lowered.split(".")[-1] if "." in lowered else ""
        return extension in TEXT_EXTENSIONS
