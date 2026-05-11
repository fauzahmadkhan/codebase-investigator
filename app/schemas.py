from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    repo_url: str = Field(..., description="Public GitHub repository URL.")
    question: str = Field(..., min_length=2)
    session_id: str | None = None


class Citation(BaseModel):
    path: str
    start_line: int
    end_line: int


class CitationCheck(BaseModel):
    citation: Citation
    exists: bool
    valid_range: bool
    snippet: str | None = None
    note: str | None = None


class AuditResult(BaseModel):
    trust_level: str
    summary: str
    warnings: list[str]
    citation_checks: list[CitationCheck]
    contradiction_flags: list[str]
    model_used: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    citations: list[Citation]
    audit: AuditResult
    indexed_files: int


class RepoFile(BaseModel):
    path: str
    sha: str | None = None
    content: str
    line_count: int
    size_bytes: int


class IndexedRepo(BaseModel):
    repo_url: str
    owner: str
    name: str
    branch: str
    files: dict[str, RepoFile]


class ApiError(BaseModel):
    code: str
    message: str


class ApiEnvelope(BaseModel):
    success: bool
    statusCode: int
    message: str
    data: Any | None = None
    error: ApiError | None = None
