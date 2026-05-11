import json
from typing import Any
from fastapi import APIRouter, HTTPException
from app.config import get_settings
from app.schemas import ApiEnvelope, AuditResult, ChatRequest, ChatResponse, Citation, CitationCheck
from app.services.audit import (
    build_snippet_payload,
    extract_citations,
    find_uncited_claims,
    verify_citations,
)
from app.services.github_fetcher import GitHubFetcher
from app.services.llm_client import LLMClient
from app.services.memory import MemoryStore
from app.services.repo_index import RepoIndexStore
from app.services.retrieval import build_context_chunks, rank_files
from app.utils.constants import NON_TRIVIAL_ANSWER_CHAR_THRESHOLD
from app.utils.responses import success_response

settings = get_settings()
router = APIRouter(prefix="/api")

github_fetcher = GitHubFetcher(settings=settings)
repo_store = RepoIndexStore(fetcher=github_fetcher)
llm_client = LLMClient(settings=settings)
memory_store = MemoryStore()


async def _ensure_repo_or_raise(repo_url: str):
    try:
        return await repo_store.ensure_indexed(repo_url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Repository indexing failed: {exc}") from exc


async def _generate_answer_or_raise(question: str, context: str, prior_claims: str) -> str:
    try:
        answer, _provider = await llm_client.generate_answer(
            question=question,
            context=context,
            prior_claims_summary=prior_claims,
        )
        return answer
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Answer model call failed: {exc}") from exc


async def _run_independent_audit(
    question: str,
    answer: str,
    citation_checks: list[CitationCheck],
    snippet_payload: str,
    prior_claims: str,
) -> tuple[dict[str, Any], str | None]:
    base_payload: dict[str, Any] = {
        "trust_level": "medium",
        "summary": "Programmatic citation checks completed.",
        "warnings": [],
        "contradiction_flags": [],
    }
    auditor_model: str | None = None

    try:
        audit_payload, auditor_model = await llm_client.audit_answer(
            question=question,
            answer=answer,
            citation_checks_json=json.dumps([check.model_dump() for check in citation_checks]),
            cited_snippets=snippet_payload or "No valid cited snippets.",
            prior_claims_summary=prior_claims,
        )
        base_payload.update(audit_payload)
    except Exception as exc:  # noqa: BLE001
        base_payload["trust_level"] = "low"
        base_payload["warnings"] = [f"Independent auditor unavailable: {exc}"]
        base_payload["summary"] = "Fell back to programmatic citation checks only."

    return base_payload, auditor_model


def _apply_local_audit_adjustments(
    audit_payload: dict[str, Any],
    answer: str,
    citations: list[Citation],
    citation_checks: list[CitationCheck],
    local_contradictions: list[str],
) -> dict[str, Any]:
    adjusted = dict(audit_payload)
    warnings = [str(item) for item in adjusted.get("warnings", [])]
    contradiction_flags = [str(item) for item in adjusted.get("contradiction_flags", [])]

    invalid_checks = [check for check in citation_checks if not (check.exists and check.valid_range)]
    if invalid_checks:
        warnings.append(f"{len(invalid_checks)} citation(s) failed validation.")
        if adjusted.get("trust_level") == "high":
            adjusted["trust_level"] = "medium"

    if len(answer.strip()) > NON_TRIVIAL_ANSWER_CHAR_THRESHOLD and not citations:
        warnings.append("Non-trivial answer has no citations.")
        adjusted["trust_level"] = "low"

    uncited_claims = find_uncited_claims(answer)
    if uncited_claims:
        warnings.append(f"{len(uncited_claims)} claim line(s) are missing inline citations.")
        adjusted["trust_level"] = "low"

    if local_contradictions:
        contradiction_flags.extend(local_contradictions)
        if adjusted.get("trust_level") == "high":
            adjusted["trust_level"] = "medium"

    adjusted["warnings"] = warnings
    adjusted["contradiction_flags"] = contradiction_flags
    return adjusted


def _build_audit_result(
    audit_payload: dict[str, Any],
    citation_checks: list[CitationCheck],
    model_used: str | None,
) -> AuditResult:
    return AuditResult(
        trust_level=str(audit_payload.get("trust_level", "medium")),
        summary=str(audit_payload.get("summary", "")),
        warnings=[str(item) for item in audit_payload.get("warnings", [])],
        contradiction_flags=[str(item) for item in audit_payload.get("contradiction_flags", [])],
        citation_checks=citation_checks,
        model_used=model_used,
    )


@router.get("/health", response_model=ApiEnvelope)
async def healthcheck() -> ApiEnvelope:
    return success_response(
        {"status": "ok", "environment": settings.environment},
        message="Health check successful.",
    )


@router.get("/bootstrap", response_model=ApiEnvelope)
async def bootstrap_status() -> ApiEnvelope:
    return success_response(
        {
            "app_name": settings.app_name,
            "environment": settings.environment,
            "provider": "xai",
            "xai_model": settings.xai_model,
            "mock_llm_mode": settings.mock_llm_mode,
            "has_xai_key": bool(settings.xai_api_key),
            "has_github_token": bool(settings.github_token),
        },
        message="Bootstrap configuration loaded.",
    )


@router.post("/chat", response_model=ApiEnvelope)
async def chat(request: ChatRequest) -> ApiEnvelope:
    repo = await _ensure_repo_or_raise(request.repo_url)
    session = memory_store.get_or_create(request.session_id)
    prior_claims = memory_store.claims_summary(session)
    ranked_files = rank_files(repo, request.question)
    context = build_context_chunks(ranked_files)
    answer = await _generate_answer_or_raise(request.question, context, prior_claims)

    citations = extract_citations(answer)
    citation_checks = verify_citations(repo, citations)
    snippet_payload = build_snippet_payload(citation_checks)
    local_contradictions = memory_store.detect_contradictions(session, answer)

    audit_payload, auditor_model = await _run_independent_audit(
        question=request.question,
        answer=answer,
        citation_checks=citation_checks,
        snippet_payload=snippet_payload,
        prior_claims=prior_claims,
    )
    adjusted_audit_payload = _apply_local_audit_adjustments(
        audit_payload=audit_payload,
        answer=answer,
        citations=citations,
        citation_checks=citation_checks,
        local_contradictions=local_contradictions,
    )
    audit = _build_audit_result(adjusted_audit_payload, citation_checks, auditor_model)

    memory_store.add_turn(
        session=session,
        question=request.question,
        answer=answer,
        citations=[f"{c.path}:{c.start_line}-{c.end_line}" for c in citations],
        audit_summary=audit.summary,
    )
    payload = ChatResponse(
        session_id=session.session_id,
        answer=answer,
        citations=citations,
        audit=audit,
        indexed_files=len(repo.files),
    )
    return success_response(payload.model_dump(), message="Chat response generated successfully.")
