from __future__ import annotations

import re
from collections import Counter

from app.schemas import IndexedRepo, RepoFile

TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")
DEFAULT_TOP_K = 8
FILE_CONTENT_SCORE_WINDOW = 6000
DEFAULT_CONTEXT_CHARS = 18_000


def rank_files(repo: IndexedRepo, question: str, top_k: int = DEFAULT_TOP_K) -> list[RepoFile]:
    question_terms = TOKEN_RE.findall(question.lower())
    if not question_terms:
        return list(repo.files.values())[:top_k]

    query_counts = Counter(question_terms)
    scored: list[tuple[int, RepoFile]] = []
    for file in repo.files.values():
        haystack = _build_search_haystack(file)
        score = sum(haystack.count(token) * weight for token, weight in query_counts.items())
        if score > 0:
            scored.append((score, file))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return list(repo.files.values())[:top_k]
    return [scored_file for _, scored_file in scored[:top_k]]


def build_context_chunks(files: list[RepoFile], max_chars: int = DEFAULT_CONTEXT_CHARS) -> str:
    chunks: list[str] = []
    used_chars = 0
    for file in files:
        if used_chars >= max_chars:
            break
        remaining = max_chars - used_chars
        content_slice = file.content[:remaining]
        chunk = f"FILE: {file.path}\n---\n{content_slice}\n"
        chunks.append(chunk)
        used_chars += len(chunk)
    return "\n".join(chunks)


def _build_search_haystack(file: RepoFile) -> str:
    return f"{file.path}\n{file.content[:FILE_CONTENT_SCORE_WINDOW]}".lower()
