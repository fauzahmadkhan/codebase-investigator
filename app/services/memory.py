from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from app.utils.constants import (
    FALLBACK_CLAIM_CHARS,
    MAX_CITATIONS_PER_CLAIM,
    MAX_CONTRADICTION_SCAN_CLAIMS,
    MAX_STORED_CLAIMS_PER_TURN,
    MAX_SUMMARY_CLAIMS,
)


@dataclass
class ClaimEntry:
    claim: str
    citations: list[str]
    turn: int
    created_at: str


@dataclass
class TurnEntry:
    question: str
    answer: str
    citations: list[str]
    audit_summary: str
    created_at: str


@dataclass
class SessionMemory:
    session_id: str
    turns: list[TurnEntry] = field(default_factory=list)
    claims: list[ClaimEntry] = field(default_factory=list)


class MemoryStore:
    def __init__(self):
        self._sessions: dict[str, SessionMemory] = {}

    def get_or_create(self, session_id: str | None) -> SessionMemory:
        if session_id and session_id in self._sessions:
            return self._sessions[session_id]
        resolved = session_id or str(uuid4())
        session = self._sessions.get(resolved)
        if session:
            return session
        session = SessionMemory(session_id=resolved)
        self._sessions[resolved] = session
        return session

    def claims_summary(self, session: SessionMemory, max_items: int = MAX_SUMMARY_CLAIMS) -> str:
        if not session.claims:
            return ""
        latest = session.claims[-max_items:]
        lines = [
            f"- Turn {entry.turn}: {entry.claim} | citations={self._format_citations(entry.citations)}"
            for entry in latest
        ]
        return "\n".join(lines)

    def add_turn(
        self,
        session: SessionMemory,
        question: str,
        answer: str,
        citations: list[str],
        audit_summary: str,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        session.turns.append(
            TurnEntry(
                question=question,
                answer=answer,
                citations=citations,
                audit_summary=audit_summary,
                created_at=now,
            )
        )
        sentence_claims = self._extract_claims(answer)
        turn_number = len(session.turns)
        for claim in sentence_claims[:MAX_STORED_CLAIMS_PER_TURN]:
            session.claims.append(
                ClaimEntry(
                    claim=claim,
                    citations=citations[:MAX_CITATIONS_PER_CLAIM],
                    turn=turn_number,
                    created_at=now,
                )
            )

    def detect_contradictions(self, session: SessionMemory, answer: str, limit: int = 3) -> list[str]:
        flags: list[str] = []
        normalized_answer = answer.lower()
        recent_claims = session.claims[-MAX_CONTRADICTION_SCAN_CLAIMS:]

        for entry in recent_claims:
            claim_text = entry.claim.lower()
            if " not " in claim_text:
                positive_variant = claim_text.replace(" not ", " ")
                if positive_variant in normalized_answer:
                    flags.append(
                        f"Potential contradiction with turn {entry.turn}: previous claim had negation: '{entry.claim[:120]}'"
                    )
            else:
                negative_variant = claim_text.replace(" is ", " is not ")
                if negative_variant != claim_text and negative_variant in normalized_answer:
                    flags.append(
                        f"Potential contradiction with turn {entry.turn}: current answer negates prior claim: '{entry.claim[:120]}'"
                    )

            if len(flags) >= limit:
                break

        return flags

    @staticmethod
    def _extract_claims(answer: str) -> list[str]:
        bullet_claims = [line.strip("- ").strip() for line in answer.splitlines() if line.strip().startswith("- ")]
        if bullet_claims:
            return bullet_claims
        first_line = answer.split("\n", 1)[0].strip()
        return [first_line[:FALLBACK_CLAIM_CHARS]] if first_line else []

    @staticmethod
    def _format_citations(citations: list[str]) -> str:
        return ", ".join(citations) if citations else "none"
