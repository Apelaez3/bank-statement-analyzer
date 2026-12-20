"""Provider abstraction for AI calls.

Business logic depends on the small ``AiProvider`` protocol instead of
provider-specific APIs. Each concrete provider lives in this module and is
instantiated via ``create_ai_provider`` based on the ``AI_PROVIDER`` setting.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Protocol

from bank_analyzer_backend.config import Settings


class AiProviderError(RuntimeError):
    """Raised when the configured AI provider cannot return a usable response."""


class AiProvider(Protocol):
    provider_name: str
    model: str

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate a JSON object matching the requested schema."""


# ---------------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------------


class OpenAiProvider:
    provider_name = "openai"

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.openai_api_key
        self._base_url = settings.openai_base_url.rstrip("/")
        self.model = settings.openai_model
        self._max_output_tokens = settings.ai_max_output_tokens

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        if not self._api_key:
            raise AiProviderError(
                "OpenAI API key is not configured. Set BANK_ANALYZER_OPENAI_API_KEY."
            )

        body = {
            "model": self.model,
            "instructions": system_prompt,
            "input": json.dumps(user_payload, ensure_ascii=True, separators=(",", ":")),
            "max_output_tokens": self._max_output_tokens,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema.get("title", "bank_analyzer_response"),
                    "schema": schema,
                    "strict": True,
                }
            },
        }
        request = urllib.request.Request(
            f"{self._base_url}/responses",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise AiProviderError(f"AI provider request failed: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AiProviderError(f"AI provider request failed: {exc}") from exc

        return _extract_json_object(payload)


# ---------------------------------------------------------------------------
# Gemini (Google Generative AI)
# ---------------------------------------------------------------------------


class GeminiProvider:
    provider_name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.gemini_api_key
        self.model = settings.gemini_model
        self._max_output_tokens = settings.ai_max_output_tokens

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        if not self._api_key:
            raise AiProviderError(
                "Gemini API key is not configured. Set BANK_ANALYZER_GEMINI_API_KEY."
            )

        body = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": json.dumps(
                                user_payload, ensure_ascii=True, separators=(",", ":")
                            )
                        },
                    ],
                }
            ],
            "systemInstruction": {
                "parts": [{"text": system_prompt}],
            },
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": _gemini_schema(schema),
                "maxOutputTokens": self._max_output_tokens,
            },
        }

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}"
            f":generateContent?key={self._api_key}"
        )
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise AiProviderError(f"AI provider request failed: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AiProviderError(f"AI provider request failed: {exc}") from exc

        return _extract_gemini_json(payload)


# ---------------------------------------------------------------------------
# Ollama (local models)
# ---------------------------------------------------------------------------


class OllamaProvider:
    provider_name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self._max_output_tokens = settings.ai_max_output_tokens

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        local = urllib.parse.urlsplit(self._base_url).hostname in {"localhost", "127.0.0.1", "::1"}
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, ensure_ascii=True, separators=(",", ":")),
                },
            ],
            "format": schema if local else "json",
            "stream": False,
            "options": {
                "num_predict": self._max_output_tokens,
            },
        }
        request = urllib.request.Request(
            f"{self._base_url}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise AiProviderError(f"AI provider request failed: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AiProviderError(f"AI provider request failed: {exc}") from exc

        return _extract_ollama_json(payload)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_json_object(payload: dict[str, Any]) -> dict[str, Any]:
    output_text = payload.get("output_text")
    if isinstance(output_text, str):
        parsed = json.loads(output_text)
        if isinstance(parsed, dict):
            return parsed

    output = payload.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                text = part.get("text")
                if isinstance(text, str):
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed

    raise AiProviderError("AI provider response did not contain a JSON object.")


def _extract_gemini_json(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract the JSON object from a Gemini generateContent response."""
    candidates = payload.get("candidates")
    if isinstance(candidates, list) and candidates:
        content = candidates[0].get("content", {})
        parts = content.get("parts", [])
        for part in parts:
            text = part.get("text")
            if isinstance(text, str):
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
    raise AiProviderError("AI provider response did not contain a JSON object.")


def _extract_ollama_json(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract the JSON object from an Ollama chat response."""
    message = payload.get("message", {})
    content = message.get("content", "")
    if isinstance(content, str) and content.strip():
        # Ollama may wrap JSON in markdown fences
        cleaned = re.sub(r"^```(?:json)?\s*", "", content.strip())
        cleaned = re.sub(r"\s*```$", "", cleaned)
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    raise AiProviderError("AI provider response did not contain a JSON object.")


def _gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert a JSON Schema to Gemini's responseSchema format.

    Gemini does not support ``additionalProperties``, ``$defs``, or ``$ref``
    at the top level, so strip those out recursively.
    """
    cleaned = _strip_unsupported_keywords(schema)
    return cleaned


def _strip_unsupported_keywords(node: Any) -> Any:
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in ("additionalProperties", "$defs", "$ref", "$schema"):
                continue
            out[key] = _strip_unsupported_keywords(value)
        return out
    if isinstance(node, list):
        return [_strip_unsupported_keywords(item) for item in node]
    return node


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, type] = {
    "openai": OpenAiProvider,
    "gemini": GeminiProvider,
    "ollama": OllamaProvider,
}


def create_ai_provider(settings: Settings) -> AiProvider:
    provider_cls = _PROVIDERS.get(settings.ai_provider)
    if provider_cls is None:
        supported = ", ".join(sorted(_PROVIDERS))
        raise AiProviderError(
            f"Unsupported AI provider: '{settings.ai_provider}'. Supported providers: {supported}"
        )
    return provider_cls(settings)
