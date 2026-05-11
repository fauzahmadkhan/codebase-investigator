from __future__ import annotations
import asyncio
import json
import re
from app.config import Settings
from app.utils.constants import AUDIT_SYSTEM_PROMPT, ANSWER_SYSTEM_PROMPT
from xai_sdk import Client
from xai_sdk.chat import system, user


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
        if self.settings.mock_llm_mode:
            return self._mock_answer(question=question, context=context, prior_claims_summary=prior_claims_summary)
        user_prompt = self._build_answer_prompt(question, context, prior_claims_summary)
        return await self._call_provider(system_prompt=ANSWER_SYSTEM_PROMPT, user_prompt=user_prompt)

    async def audit_answer(
        self,
        question: str,
        answer: str,
        citation_checks_json: str,
        cited_snippets: str,
        prior_claims_summary: str,
    ) -> tuple[dict[str, object], str]:
        if self.settings.mock_llm_mode:
            return self._mock_audit(
                question=question,
                answer=answer,
                citation_checks_json=citation_checks_json,
                cited_snippets=cited_snippets,
                prior_claims_summary=prior_claims_summary,
            )
        user_prompt = self._build_audit_prompt(
            question=question,
            answer=answer,
            citation_checks_json=citation_checks_json,
            cited_snippets=cited_snippets,
            prior_claims_summary=prior_claims_summary,
        )
        raw_text, provider = await self._call_provider(
            system_prompt=AUDIT_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            force_json=True,
        )
        parsed = self._safe_json(raw_text)
        return parsed, provider

    async def _call_provider(
        self, system_prompt: str, user_prompt: str, force_json: bool = False
    ) -> tuple[str, str]:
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
        assert self._client is not None  # guarded in _call_provider
        chat = self._client.chat.create(model=self.settings.xai_model)
        chat.append(system(system_prompt))
        chat.append(user(user_prompt))
        response = chat.sample()
        content = getattr(response, "content", None)
        if not content:
            raise ValueError("xAI returned an empty response.")
        return str(content)

    @staticmethod
    def _mock_answer(question: str, context: str, prior_claims_summary: str) -> tuple[str, str]:
        _ = prior_claims_summary
        citation = LLMClient._mock_citation(context)
        answer = (
            f"- Mock mode is enabled; this answer is deterministic for offline/demo use {citation}\n"
            f"- Question interpreted as: \"{question.strip()}\" {citation}\n"
            f"- Replace MOCK_LLM_MODE with a funded XAI_API_KEY to use real model outputs {citation}"
        )
        return answer, "mock"

    @staticmethod
    def _mock_audit(
        question: str,
        answer: str,
        citation_checks_json: str,
        cited_snippets: str,
        prior_claims_summary: str,
    ) -> tuple[dict[str, object], str]:
        _ = (question, answer, citation_checks_json, cited_snippets, prior_claims_summary)
        return (
            {
                "trust_level": "medium",
                "summary": "Mock auditor mode enabled; this is a deterministic audit output.",
                "warnings": ["LLM mock mode active: no real model inference was performed."],
                "contradiction_flags": [],
            },
            "mock",
        )

    @staticmethod
    def _mock_citation(context: str) -> str:
        preferred = re.search(r"FILE:\s+(README\.md)", context, flags=re.IGNORECASE)
        if preferred:
            path = preferred.group(1).strip()
        else:
            match = re.search(r"FILE:\s+([^\n]+)", context)
            path = match.group(1).strip() if match else "README.md"
        return f"[{path}:1-1]"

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
