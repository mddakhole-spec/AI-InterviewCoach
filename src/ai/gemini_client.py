"""Google Gemini API client wrapper with structured outputs and safe error handling."""

from __future__ import annotations

import os
import time
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing, placeholder, or malformed."""


class GeminiAPIError(RuntimeError):
    """Raised when a Gemini API call fails due to network, quota, or response errors."""


class GeminiClient:
    """Thin, testable wrapper over the google-genai SDK."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str = "gemini-2.5-flash",
        max_retries: int = 2,
    ) -> None:
        raw_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
        self._api_key = raw_key.strip()
        self._model_name = model_name
        self._max_retries = max_retries
        self._client: genai.Client | None = None

    def _validate_key(self) -> str:
        if not self._api_key or self._api_key in {"your_gemini_api_key_here", "CHANGEME", "placeholder"}:
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is not configured. Copy .env.example to .env and add your Google AI Studio key."
            )
        if any(ch.isspace() for ch in self._api_key) or len(self._api_key) < 20:
            raise GeminiConfigurationError(
                "GEMINI_API_KEY in .env appears malformed. Please verify the key without extra spaces."
            )
        return self._api_key

    def _get_client(self) -> genai.Client:
        if self._client is None:
            key = self._validate_key()
            self._client = genai.Client(api_key=key)
        return self._client

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[T],
        temperature: float = 0.5,
    ) -> T:
        """Call Gemini and parse a validated Pydantic object from JSON output."""
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self._model_name,
                    contents=user_prompt,
                    config=config,
                )
                if getattr(response, "parsed", None) is not None and isinstance(response.parsed, response_schema):
                    return response.parsed
                raw_text = getattr(response, "text", None) or ""
                if not raw_text.strip():
                    raise GeminiAPIError("Gemini returned an empty response.")
                return response_schema.model_validate_json(raw_text)
            except GeminiConfigurationError:
                raise
            except Exception as exc:
                last_exc = exc
                err_lower = str(exc).lower()
                # Do not retry authentication/permission errors
                if any(tok in err_lower for tok in ("api_key_invalid", "invalid api key", "permission_denied", "401", "403")):
                    raise GeminiConfigurationError(
                        "Gemini rejected the configured API key. Check GEMINI_API_KEY in your .env file."
                    ) from exc
                if attempt < self._max_retries:
                    time.sleep(0.8 * (attempt + 1))
                    continue

        err_msg = str(last_exc) if last_exc else "Unknown API error"
        if "429" in err_msg or "quota" in err_msg.lower() or "rate" in err_msg.lower():
            raise GeminiAPIError(
                "Gemini API rate limit or free-tier quota reached. Wait briefly or enable local fallback mode."
            ) from last_exc
        raise GeminiAPIError(
            "Unable to reach Gemini API right now. Check your internet connection or use local fallback mode."
        ) from last_exc

    def transcribe_audio(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        """Transcribe spoken interview audio via Gemini multimodal API (opt-in cloud fallback)."""
        if not audio_bytes:
            raise GeminiAPIError("Audio payload is empty.")

        client = self._get_client()
        audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
        prompt = (
            "Transcribe the spoken English interview answer verbatim. Preserve natural filler words "
            "(such as 'um', 'uh', 'er') if spoken. Return ONLY the plain transcript text with no markdown or commentary."
        )
        config = types.GenerateContentConfig(temperature=0.0)

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self._model_name,
                    contents=[prompt, audio_part],
                    config=config,
                )
                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    raise GeminiAPIError("Gemini returned an empty audio transcript.")
                return text
            except GeminiConfigurationError:
                raise
            except Exception as exc:
                last_exc = exc
                err_lower = str(exc).lower()
                if any(tok in err_lower for tok in ("api_key_invalid", "invalid api key", "permission_denied", "401", "403")):
                    raise GeminiConfigurationError(
                        "Gemini rejected the configured API key. Check GEMINI_API_KEY in your .env file."
                    ) from exc
                if attempt < self._max_retries:
                    time.sleep(0.8 * (attempt + 1))
                    continue

        err_msg = str(last_exc) if last_exc else "Unknown audio transcription error"
        if "429" in err_msg or "quota" in err_msg.lower() or "rate" in err_msg.lower():
            raise GeminiAPIError("Gemini API rate limit reached during audio transcription.") from last_exc
        raise GeminiAPIError("Unable to transcribe audio via Gemini API right now.") from last_exc
