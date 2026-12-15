"""Abstracted LLM provider supporting OpenAI-compatible, Gemini, Ollama, and offline Mock."""

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator, Dict, List, Optional

import httpx

from app.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_RE = re.compile(r"[a-z0-9]{3,}")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "what", "when", "where",
    "which", "who", "whom", "whose", "why", "how", "are", "was", "were", "can",
    "could", "should", "would", "have", "has", "had", "does", "did", "about",
    "into", "your", "their", "there", "here", "then", "than", "also", "been",
}


@dataclass
class LLMResponse:
    """Standardized LLM completion output."""

    text: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class BaseLLMProvider(ABC):
    """Provider-agnostic interface for grounded text generation."""

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResponse:
        """Generate a complete response."""

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        """Stream response text deltas; defaults to yielding full response."""
        res = await self.generate(system_prompt, user_prompt, history=history)
        yield res.text


class MockGroundedProvider(BaseLLMProvider):
    """Offline extractive responder for testing and local dev without an API key."""

    def __init__(self, model: str = "mock-grounded-v1") -> None:
        self.model = model

    @staticmethod
    def _extract_question_and_evidence(user_prompt: str) -> tuple[str, list[tuple[str, str]]]:
        evidence_blocks: list[tuple[str, str]] = []
        question = ""

        if "QUESTION:" in user_prompt:
            q_part = user_prompt.split("QUESTION:", 1)[1]
            if "RESPONSE:" in q_part:
                q_part = q_part.split("RESPONSE:", 1)[0]
            question = q_part.strip()

        if "EVIDENCE:" in user_prompt:
            ev_section = user_prompt.split("EVIDENCE:", 1)[1]
            if "QUESTION:" in ev_section:
                ev_section = ev_section.split("QUESTION:", 1)[0]

            current_id: Optional[str] = None
            buf: list[str] = []
            for line in ev_section.splitlines():
                m = re.match(r"^\[Source\s+(S\d+)\s*\|", line.strip())
                if m:
                    if current_id and buf:
                        evidence_blocks.append((current_id, "\n".join(buf).strip()))
                    current_id = m.group(1)
                    buf = []
                elif current_id:
                    buf.append(line)
            if current_id and buf:
                evidence_blocks.append((current_id, "\n".join(buf).strip()))

        return question, evidence_blocks

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResponse:
        # Handle query-rewriting calls directly
        if "standalone search query" in system_prompt.lower():
            return LLMResponse(text=user_prompt.strip().splitlines()[-1], model=self.model, provider="mock")

        question, blocks = self._extract_question_and_evidence(user_prompt)
        if not blocks:
            return LLMResponse(
                text="INSUFFICIENT_EVIDENCE: The provided documents do not contain enough evidence to answer this question.",
                model=self.model,
                provider="mock",
            )

        q_terms = {t for t in WORD_RE.findall(question.lower()) if t not in STOPWORDS}
        scored_sentences: list[tuple[int, str, str]] = []

        for source_id, content in blocks:
            for sent in SENTENCE_SPLIT_RE.split(content):
                clean = sent.strip()
                if len(clean) < 12:
                    continue
                s_terms = set(WORD_RE.findall(clean.lower()))
                overlap = len(q_terms & s_terms) if q_terms else 1
                if overlap > 0:
                    scored_sentences.append((overlap, source_id, clean))

        if not scored_sentences:
            return LLMResponse(
                text="INSUFFICIENT_EVIDENCE: None of the retrieved passages directly answer this question.",
                model=self.model,
                provider="mock",
            )

        scored_sentences.sort(key=lambda item: item[0], reverse=True)
        selected: list[str] = []
        seen: set[str] = set()
        for _, sid, sent in scored_sentences[:3]:
            if sent in seen:
                continue
            seen.add(sent)
            selected.append(f"{sent} [{sid}]")

        answer = " ".join(selected)
        return LLMResponse(
            text=answer,
            model=self.model,
            provider="mock",
            prompt_tokens=max(len(user_prompt) // 4, 1),
            completion_tokens=max(len(answer) // 4, 1),
        )


class OpenAICompatibleProvider(BaseLLMProvider):
    """OpenAI Chat Completions API (also supports OpenRouter, Groq, vLLM, etc.)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY must be set when LLM_PROVIDER=openai")
        self.api_key = settings.openai_api_key
        self.base_url = settings.openai_base_url.rstrip("/")
        self.model = settings.llm_model
        self.temperature = settings.llm_temperature
        self.max_tokens = settings.llm_max_tokens
        self.timeout = settings.llm_timeout_seconds

    def _build_messages(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]],
    ) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history[-6:])
        messages.append({"role": "user", "content": user_prompt})
        return messages

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResponse:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": self._build_messages(system_prompt, user_prompt, history),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if "gpt-oss" in self.model.lower() and "groq.com" in self.base_url.lower():
            payload["reasoning_effort"] = "low"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = (data["choices"][0]["message"].get("content") or "").strip()
        usage = data.get("usage") or {}
        return LLMResponse(
            text=content,
            model=self.model,
            provider="openai",
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": self._build_messages(system_prompt, user_prompt, history),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        if "gpt-oss" in self.model.lower() and "groq.com" in self.base_url.lower():
            payload["reasoning_effort"] = "low"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST", f"{self.base_url}/chat/completions", headers=headers, json=payload
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    chunk = json.loads(data_str)
                    delta = chunk["choices"][0].get("delta", {}).get("content")
                    if delta:
                        yield delta


class GeminiProvider(BaseLLMProvider):
    """Google Gemini Generative Language REST API provider."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, settings: Settings) -> None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY must be set when LLM_PROVIDER=gemini")
        self.api_key = settings.gemini_api_key
        self.model = settings.llm_model or "gemini-2.0-flash"
        self.temperature = settings.llm_temperature
        self.max_tokens = settings.llm_max_tokens
        self.timeout = settings.llm_timeout_seconds

    def _build_payload(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]],
    ) -> dict:
        contents: list[dict] = []
        if history:
            for item in history[-6:]:
                role = "model" if item["role"] == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": item["content"]}]})
        contents.append({"role": "user", "parts": [{"text": user_prompt}]})
        return {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
            },
        }

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResponse:
        url = f"{self.BASE_URL}/models/{self.model}:generateContent"
        payload = self._build_payload(system_prompt, user_prompt, history)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        text = "".join(p.get("text", "") for p in parts).strip()
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            text=text,
            model=self.model,
            provider="gemini",
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            completion_tokens=int(usage.get("candidatesTokenCount", 0)),
        )


class OllamaProvider(BaseLLMProvider):
    """Local Ollama REST provider (/api/chat)."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.llm_model or "llama3.2"
        self.temperature = settings.llm_temperature
        self.timeout = settings.llm_timeout_seconds

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResponse:
        messages = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history[-6:])
        messages.append({"role": "user", "content": user_prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = (data.get("message") or {}).get("content", "").strip()
        return LLMResponse(
            text=text,
            model=self.model,
            provider="ollama",
            prompt_tokens=int(data.get("prompt_eval_count", 0)),
            completion_tokens=int(data.get("eval_count", 0)),
        )

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        messages = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history[-6:])
        messages.append({"role": "user", "content": user_prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": self.temperature},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    delta = (data.get("message") or {}).get("content")
                    if delta:
                        yield delta


def get_llm_provider(settings: Settings) -> BaseLLMProvider:
    """Instantiate the configured LLM provider with safe fallback logging."""
    provider = settings.llm_provider.lower()
    if provider == "openai":
        return OpenAICompatibleProvider(settings)
    if provider == "gemini":
        return GeminiProvider(settings)
    if provider == "ollama":
        return OllamaProvider(settings)
    if provider == "mock":
        return MockGroundedProvider()
    logger.warning("Unknown LLM provider '%s'; falling back to mock", provider)
    return MockGroundedProvider()
