from __future__ import annotations
from app.schemas import Citation, CitationCheck, IndexedRepo
from app.utils.constants import (
    CITATION_RE,
    DEFAULT_SNIPPET_PAYLOAD_CHARS,
    SNIPPET_SEPARATOR,
)


def extract_citations(answer: str) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[tuple[str, int, int]] = set()
    for match in CITATION_RE.finditer(answer):
        path = match.group(1).strip()
        start = int(match.group(2))
        end = int(match.group(3))
        key = (path, start, end)
        if key in seen:
            continue
        seen.add(key)
        citations.append(Citation(path=path, start_line=start, end_line=end))
    return citations


def verify_citations(repo: IndexedRepo, citations: list[Citation]) -> list[CitationCheck]:
    checks: list[CitationCheck] = []
    for citation in citations:
        file_entry = repo.files.get(citation.path)
        if not file_entry:
            checks.append(_missing_file_check(citation))
            continue

        if not _is_valid_range(citation, file_entry.line_count):
            checks.append(_invalid_range_check(citation, file_entry.line_count))
            continue

        checks.append(_valid_check(citation, file_entry.content))
    return checks


def build_snippet_payload(
    citation_checks: list[CitationCheck],
    max_chars: int = DEFAULT_SNIPPET_PAYLOAD_CHARS,
) -> str:
    entries: list[str] = []
    used_chars = 0
    for check in citation_checks:
        if not check.valid_range or not check.snippet:
            continue
        entry = _render_snippet_entry(check)
        if used_chars + len(entry) > max_chars:
            break
        entries.append(entry)
        used_chars += len(entry)
    return SNIPPET_SEPARATOR.join(entries)


def find_uncited_claims(answer: str) -> list[str]:
    claim_lines = _extract_claim_lines(answer)
    if not claim_lines:
        return []
    return [line for line in claim_lines if not CITATION_RE.search(line)]


def _is_valid_range(citation: Citation, line_count: int) -> bool:
    return 1 <= citation.start_line <= citation.end_line <= line_count


def _missing_file_check(citation: Citation) -> CitationCheck:
    return CitationCheck(
        citation=citation,
        exists=False,
        valid_range=False,
        note="Cited file not found in indexed repository.",
    )


def _invalid_range_check(citation: Citation, line_count: int) -> CitationCheck:
    return CitationCheck(
        citation=citation,
        exists=True,
        valid_range=False,
        note=f"Line range outside file bounds (1-{line_count}).",
    )


def _valid_check(citation: Citation, content: str) -> CitationCheck:
    lines = content.splitlines()
    snippet = "\n".join(lines[citation.start_line - 1 : citation.end_line])
    return CitationCheck(
        citation=citation,
        exists=True,
        valid_range=True,
        snippet=snippet,
        note=None,
    )


def _render_snippet_entry(check: CitationCheck) -> str:
    return (
        f"FILE: {check.citation.path}\n"
        f"RANGE: {check.citation.start_line}-{check.citation.end_line}\n"
        f"{check.snippet}\n"
    )


def _extract_claim_lines(answer: str) -> list[str]:
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    bullet_like = [line for line in lines if line.startswith("- ") or line.startswith("* ")]
    if bullet_like:
        return bullet_like
    # Fallback: treat substantial non-heading lines as claim lines.
    return [line for line in lines if len(line) >= 40 and not line.startswith("#")]
