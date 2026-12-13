"""Unit tests for input validation and sanitization utilities."""

from __future__ import annotations

from src.utils.validators import (
    sanitize_text,
    validate_email,
    validate_full_name,
    validate_password,
)


def test_validate_email_valid_and_invalid() -> None:
    assert validate_email("student@college.edu").is_valid
    assert not validate_email("").is_valid
    assert not validate_email("invalid-email").is_valid
    assert not validate_email("missing@domain").is_valid


def test_validate_password_rules() -> None:
    assert validate_password("Secure123").is_valid
    assert not validate_password("short1").is_valid
    assert not validate_password("onlyletters").is_valid
    assert not validate_password("12345678").is_valid


def test_validate_full_name() -> None:
    assert validate_full_name("Anushka Verma").is_valid
    assert not validate_full_name("A").is_valid
    assert not validate_full_name("A" * 81).is_valid


def test_sanitize_text_strips_null_bytes_and_truncates() -> None:
    raw = "  Hello\x00 World  "
    assert sanitize_text(raw) == "Hello World"
    assert len(sanitize_text("x" * 50, max_length=10)) == 10
