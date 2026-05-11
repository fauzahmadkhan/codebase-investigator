from __future__ import annotations

from dataclasses import dataclass

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import IndexedRepo, RepoFile
from app.services.memory import MemoryStore
import app.controllers.api_controller as api_controller


@dataclass
class _AuditTracker:
    calls: int = 0


class _StubRepoStore:
    async def ensure_indexed(self, _repo_url: str) -> IndexedRepo:
        file = RepoFile(
            path="README.md",
            sha="abc123",
            content="# Demo\nAuth uses bearer tokens.\nSession refresh in middleware.\n",
            line_count=3,
            size_bytes=64,
        )
        return IndexedRepo(
            repo_url="https://github.com/example/repo",
            owner="example",
            name="repo",
            branch="main",
            files={"README.md": file},
        )


class _StubLLMClient:
    def __init__(self, tracker: _AuditTracker):
        self._tracker = tracker

    async def generate_answer(self, question: str, context: str, prior_claims_summary: str):
        _ = (question, context, prior_claims_summary)
        return (
            "- Auth uses bearer tokens [README.md:2-2]\n"
            "- Session refresh happens in middleware [README.md:3-3]\n",
            "xai",
        )

    async def audit_answer(
        self,
        question: str,
        answer: str,
        citation_checks_json: str,
        cited_snippets: str,
        prior_claims_summary: str,
    ):
        _ = (question, answer, citation_checks_json, cited_snippets, prior_claims_summary)
        self._tracker.calls += 1
        return (
            {
                "trust_level": "high",
                "summary": "Citations support claims.",
                "warnings": [],
                "contradiction_flags": [],
            },
            "xai",
        )


def test_chat_runs_audit_and_preserves_session(monkeypatch) -> None:
    tracker = _AuditTracker()
    monkeypatch.setattr(api_controller, "repo_store", _StubRepoStore())
    monkeypatch.setattr(api_controller, "llm_client", _StubLLMClient(tracker))
    monkeypatch.setattr(api_controller, "memory_store", MemoryStore())

    client = TestClient(app)

    first = client.post(
        "/api/chat",
        json={"repo_url": "https://github.com/example/repo", "question": "How does auth work?"},
    )
    assert first.status_code == 200
    first_payload = first.json()
    assert first_payload["success"] is True
    assert first_payload["statusCode"] == 200
    first_session_id = first_payload["data"]["session_id"]

    second = client.post(
        "/api/chat",
        json={
            "repo_url": "https://github.com/example/repo",
            "question": "And session refresh?",
            "session_id": first_session_id,
        },
    )
    assert second.status_code == 200
    second_payload = second.json()
    assert second_payload["success"] is True
    assert second_payload["statusCode"] == 200
    assert second_payload["data"]["session_id"] == first_session_id
    assert tracker.calls == 2
