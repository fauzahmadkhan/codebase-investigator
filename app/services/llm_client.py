from __future__ import annotations

import asyncio
import json

from app.config import Settings
from xai_sdk import Client
from xai_sdk.chat import system, user


ANSWER_SYSTEM_PROMPT = """You are a codebase investigation assistant.
Answer the user's question using ONLY the provided code context.
Rules:
1) Every non-trivial claim must include at least one citation in format [path:start-end].
2) Do not invent files or line ranges.
3) If evidence is insufficient, explicitly say so.
4) Keep answer concise and technical.
"""

AUDIT_SYSTEM_PROMPT = """You are an independent auditor for code investigation responses.
You are NOT the answering model. Audit the answer for trustworthiness.
Given the answer, citation validation results, snippets from cited lines, and prior-claim summary:
- Flag unsupported or weakly supported claims.
- Flag contradictions with prior claims.
- Flag risky suggestions that may break behavior.
Return strict JSON:
{
  "trust_level": "high|medium|low",
  "summary": "short assessment",
  "warnings": ["..."],
  "contradiction_flags": ["..."]
}
"""


class LLMClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = Client(api_key=settings.xai_api_key) if settings.xai_api_key else None

    async def generate_answer(
        self,
        question: str,
        context: str,
        prior_claims_summary: str,
    ) -> tuple[str, str]:
        user_prompt = self._build_answer_prompt(question, context, prior_claims_summary)
        return await self._call_with_fallback(system_prompt=ANSWER_SYSTEM_PROMPT, user_prompt=user_prompt)

    async def audit_answer(
        self,
        question: str,
        answer: str,
        citation_checks_json: str,
        cited_snippets: str,
        prior_claims_summary: str,
    ) -> tuple[dict[str, object], str]:
        user_prompt = self._build_audit_prompt(
            question=question,
            answer=answer,
            citation_checks_json=citation_checks_json,
            cited_snippets=cited_snippets,
            prior_claims_summary=prior_claims_summary,
        )
        raw_text, provider = await self._call_with_fallback(
            system_prompt=AUDIT_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            force_json=True,
        )
        parsed = self._safe_json(raw_text)
        return parsed, provider

    async def _call_with_fallback(
        self, system_prompt: str, user_prompt: str, force_json: bool = False
    ) -> tuple[str, str]:
        # Kept method name for compatibility with existing call sites,
        # but this app now uses only xAI Grok.
        if not self._client:
            raise ValueError("No configured xAI API key found. Set XAI_API_KEY.")
        try:
            text = await self._call_xai(system_prompt=system_prompt, user_prompt=user_prompt, force_json=force_json)
            return text, "xai"
        except Exception as exc:  # noqa: BLE001
            raise ValueError(self._friendly_xai_error(exc)) from exc

    @staticmethod
    def _build_answer_prompt(question: str, context: str, prior_claims_summary: str) -> str:
        return (
            f"Question:\n{question}\n\n"
            f"Prior claims summary:\n{prior_claims_summary or 'None'}\n\n"
            f"Code context:\n{context}\n"
        )

    @staticmethod
    def _build_audit_prompt(
        question: str,
        answer: str,
        citation_checks_json: str,
        cited_snippets: str,
        prior_claims_summary: str,
    ) -> str:
        return (
            f"Question:\n{question}\n\n"
            f"Answer under audit:\n{answer}\n\n"
            f"Citation checks:\n{citation_checks_json}\n\n"
            f"Cited snippets:\n{cited_snippets}\n\n"
            f"Prior claims summary:\n{prior_claims_summary or 'None'}\n"
        )

    async def _call_xai(self, system_prompt: str, user_prompt: str, force_json: bool) -> str:
        effective_system_prompt = (
            f"{system_prompt}\n\nReturn only valid JSON."
            if force_json
            else system_prompt
        )
        return await asyncio.to_thread(
            self._sample_chat_sync,
            effective_system_prompt,
            user_prompt,
        )

    def _sample_chat_sync(self, system_prompt: str, user_prompt: str) -> str:
        assert self._client is not None  # guarded in _call_with_fallback
        chat = self._client.chat.create(model=self.settings.xai_model)
        chat.append(system(system_prompt))
        chat.append(user(user_prompt))
        response = chat.sample()
        return response.content

    @staticmethod
    def _friendly_xai_error(error: Exception) -> str:
        raw = str(error)
        lowered = raw.lower()

        if "permission_denied" in lowered and ("doesn't have any credits" in lowered or "does not have any credits" in lowered):
            return (
                "xAI team billing is not active for this API key. "
                "Add credits/licenses in xAI console, then retry."
            )
        if "permission_denied" in lowered:
            return "xAI API permission denied for this key/team. Verify key and team access in xAI console."
        if "unauthenticated" in lowered or "invalid api key" in lowered:
            return "Invalid xAI API key. Check XAI_API_KEY in your .env."
        if "deadline exceeded" in lowered or "timed out" in lowered:
            return "xAI request timed out. Retry in a moment."
        return f"xAI request failed: {raw}"

    @staticmethod
    def _safe_json(text: str) -> dict[str, object]:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        return {
            "trust_level": "low",
            "summary": "Auditor output was not valid JSON.",
            "warnings": ["Could not parse auditor response."],
            "contradiction_flags": [],
        }
