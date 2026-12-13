"""Structured application logger with secret redaction."""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path


class SecretRedactionFilter(logging.Filter):
    """Redact potential API keys, URL key params, bearer tokens, or password hashes from logs."""

    _KEY_PATTERN = re.compile(
        r"(AIza[0-9A-Za-z\-_]{20,}|Bearer\s+[A-Za-z0-9\-_.]+|\$2[aby]\$\d{2}\$[./A-Za-z0-9]{20,})"
    )
    _PARAM_KEY_PATTERN = re.compile(r"((?:api_key|key)=)([^&\s]+)", re.IGNORECASE)

    def filter(self, record: logging.LogRecord) -> bool:
        message = str(record.getMessage())
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key and gemini_key in message:
            message = message.replace(gemini_key, "[REDACTED_API_KEY]")
        message = self._PARAM_KEY_PATTERN.sub(r"\1[REDACTED_SECRET]", message)
        message = self._KEY_PATTERN.sub("[REDACTED_SECRET]", message)
        record.msg = message
        record.args = ()
        return True


def get_logger(name: str, log_dir: Path | None = None, level: str = "INFO") -> logging.Logger:
    """Configure and return a module logger with console and optional file output."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = SecretRedactionFilter()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redactor)
    logger.addHandler(stream_handler)

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "app.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(redactor)
        logger.addHandler(file_handler)

    return logger
