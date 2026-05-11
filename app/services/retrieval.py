from __future__ import annotations
from collections import Counter
from app.schemas import IndexedRepo, RepoFile
from app.utils.constants import (
    DEFAULT_CONTEXT_CHARS,
    DEFAULT_TOP_K,
    FILE_CONTENT_SCORE_WINDOW,
    PATH_TOKEN_SCORE_BONUS,
    QUERY_STOPWORDS,
    TOKEN_RE,
)


def rank_files(repo: IndexedRepo, question: str, top_k: int = DEFAULT_TOP_K) -> list[RepoFile]:
    question_terms = _extract_query_terms(question)
    if not question_terms:
        return _default_file_order(repo, top_k)

    query_counts = Counter(question_terms)
    scored: list[tuple[int, RepoFile]] = []
    for file in repo.files.values():
        haystack = _build_search_haystack(file)
        path_lower = file.path.lower()
        score = 0
        for token, weight in query_counts.items():
            score += haystack.count(token) * weight
            if token in path_lower:
                score += PATH_TOKEN_SCORE_BONUS * weight
        if score > 0:
            scored.append((score, file))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return _default_file_order(repo, top_k)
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


def _extract_query_terms(question: str) -> list[str]:
    tokens = TOKEN_RE.findall(question.lower())
    filtered = [token for token in tokens if token not in QUERY_STOPWORDS]
    return filtered or tokens


def _default_file_order(repo: IndexedRepo, top_k: int) -> list[RepoFile]:
    files = sorted(repo.files.values(), key=lambda file: (len(file.path), file.path.lower()))
    return files[:top_k]
