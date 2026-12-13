"""Tests for configuration, secret redaction logger, and Phase 1 sample data."""

from __future__ import annotations

import logging
from pathlib import Path

from config.settings import Settings
from src.services.sample_data import SAMPLE_REPORT, SAMPLE_SESSIONS, SAMPLE_WORKSPACE_QUESTIONS
from src.utils.logger import SecretRedactionFilter
from src.utils.icons import lucide_icon


def test_settings_gemini_configuration_detection(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    ok_empty, msg_empty = Settings().gemini_key_status()
    assert not ok_empty and "missing" in msg_empty.lower()

    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    ok_placeholder, msg_placeholder = Settings().gemini_key_status()
    assert not ok_placeholder and "placeholder" in msg_placeholder.lower()

    monkeypatch.setenv("GEMINI_API_KEY", "short_key")
    ok_bad, msg_bad = Settings().gemini_key_status()
    assert not ok_bad and "malformed" in msg_bad.lower()

    fake_valid = "AIzaSyTestFakeKey123456789012345"
    monkeypatch.setenv("GEMINI_API_KEY", fake_valid)
    ok_valid, msg_valid = Settings().gemini_key_status()
    assert ok_valid and fake_valid not in msg_valid
    assert Settings().is_gemini_configured


def test_secret_redaction_filter(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySecretDemoKey9876543210123")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed with key AIzaSySecretDemoKey9876543210123",
        args=(),
        exc_info=None,
    )
    filt = SecretRedactionFilter()
    assert filt.filter(record) is True
    assert "AIzaSySecretDemoKey" not in str(record.msg)
    assert "[REDACTED_API_KEY]" in str(record.msg)


def test_sample_data_and_icons_well_formed() -> None:
    assert len(SAMPLE_SESSIONS) >= 3
    assert all(s.is_sample for s in SAMPLE_SESSIONS)
    assert len(SAMPLE_WORKSPACE_QUESTIONS) >= 3
    assert 0.0 <= SAMPLE_REPORT.overall_score <= 5.0
    svg = lucide_icon("mic")
    assert svg.startswith("<svg") and "</svg>" in svg
