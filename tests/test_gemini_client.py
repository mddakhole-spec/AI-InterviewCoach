"""Unit tests for GeminiClient configuration validation, structured parsing, and error handling."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from config.prompts import GeneratedQuestion
from src.ai.gemini_client import (
    GeminiAPIError,
    GeminiClient,
    GeminiConfigurationError,
)


def test_gemini_client_rejects_missing_or_placeholder_key(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    client_empty = GeminiClient()
    with pytest.raises(GeminiConfigurationError):
        client_empty.generate_structured("sys", "usr", GeneratedQuestion)

    client_placeholder = GeminiClient(api_key="your_gemini_api_key_here")
    with pytest.raises(GeminiConfigurationError):
        client_placeholder.generate_structured("sys", "usr", GeneratedQuestion)


def test_gemini_client_parses_structured_response() -> None:
    expected = GeneratedQuestion(
        topic="PYTHON BASICS",
        question="What is a generator in Python?",
        rationale="Assesses memory-efficient iteration knowledge.",
    )
    mock_sdk_client = MagicMock()
    mock_sdk_client.models.generate_content.return_value = SimpleNamespace(
        parsed=expected,
        text=expected.model_dump_json(),
    )

    with patch("src.ai.gemini_client.genai.Client", return_value=mock_sdk_client):
        client = GeminiClient(api_key="AIzaSyValidMockKey123456789012345")
        result = client.generate_structured("sys", "usr", GeneratedQuestion)

    assert result == expected
    assert mock_sdk_client.models.generate_content.call_count == 1


def test_gemini_client_handles_rate_limit_and_invalid_key_errors() -> None:
    mock_sdk_client = MagicMock()
    mock_sdk_client.models.generate_content.side_effect = RuntimeError("429 quota exceeded")

    with patch("src.ai.gemini_client.genai.Client", return_value=mock_sdk_client), patch(
        "src.ai.gemini_client.time.sleep", return_value=None
    ):
        client = GeminiClient(api_key="AIzaSyValidMockKey123456789012345", max_retries=1)
        with pytest.raises(GeminiAPIError) as exc_info:
            client.generate_structured("sys", "usr", GeneratedQuestion)
    assert "rate limit" in str(exc_info.value).lower()

    mock_sdk_client.models.generate_content.side_effect = RuntimeError("401 API_KEY_INVALID")
    with patch("src.ai.gemini_client.genai.Client", return_value=mock_sdk_client):
        client_bad = GeminiClient(api_key="AIzaSyInvalidMockKey1234567890123", max_retries=1)
        with pytest.raises(GeminiConfigurationError):
            client_bad.generate_structured("sys", "usr", GeneratedQuestion)
