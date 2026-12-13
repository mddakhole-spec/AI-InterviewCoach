"""Input validation and sanitization helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of a field or payload validation check."""

    is_valid: bool
    message: str = ""


def validate_email(email: str) -> ValidationResult:
    """Validate that an email address is non-empty and properly formatted."""
    cleaned = email.strip()
    if not cleaned:
        return ValidationResult(False, "Email address is required.")
    if len(cleaned) > 254 or not EMAIL_REGEX.match(cleaned):
        return ValidationResult(False, "Enter a valid email address (e.g. student@college.edu).")
    return ValidationResult(True)


def validate_password(password: str) -> ValidationResult:
    """Validate minimum password strength requirements."""
    if not password:
        return ValidationResult(False, "Password is required.")
    if len(password) < 8:
        return ValidationResult(False, "Password must be at least 8 characters long.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return ValidationResult(False, "Password must include at least one letter and one number.")
    return ValidationResult(True)


def validate_full_name(full_name: str) -> ValidationResult:
    """Validate user display name."""
    cleaned = full_name.strip()
    if len(cleaned) < 2:
        return ValidationResult(False, "Full name must be at least 2 characters.")
    if len(cleaned) > 80:
        return ValidationResult(False, "Full name must be 80 characters or fewer.")
    return ValidationResult(True)


def sanitize_text(value: str, max_length: int = 10000) -> str:
    """Normalize whitespace and enforce an upper character bound."""
    cleaned = value.replace("\x00", "").strip()
    return cleaned[:max_length]


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base = Path(filename.strip()).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned[:120] or "resume"


def validate_resume_file(filename: str, file_bytes: bytes, max_mb: int = 5) -> ValidationResult:
    """Validate uploaded resume extension, size bounds, and magic-byte signature."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in {".pdf", ".docx"}:
        return ValidationResult(
            False,
            f"Unsupported file type '{ext or 'unknown'}'. Upload a .pdf or .docx resume.",
        )

    if not file_bytes:
        return ValidationResult(False, "Uploaded file is empty (0 bytes).")

    max_bytes = max_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        return ValidationResult(
            False,
            f"File exceeds the {max_mb} MB limit ({len(file_bytes) / (1024 * 1024):.1f} MB uploaded).",
        )

    if ext == ".pdf" and not file_bytes.lstrip().startswith(b"%PDF-"):
        return ValidationResult(
            False,
            "File does not appear to be a valid PDF (missing %PDF- signature).",
        )

    if ext == ".docx" and not file_bytes.startswith(b"PK\x03\x04"):
        return ValidationResult(
            False,
            "File does not appear to be a valid DOCX document.",
        )

    return ValidationResult(True)
