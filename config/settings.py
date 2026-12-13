"""Application settings loaded safely from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Immutable application configuration."""

    app_name: str = "AI INTERVIEW COACH"
    app_tagline: str = "STRUCTURED INTERVIEW PRACTICE FOR STUDENTS & FRESHERS"
    app_env: str = os.getenv("APP_ENV", "development")
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    log_dir: Path = BASE_DIR / "logs"
    db_path: Path = BASE_DIR / os.getenv("DB_PATH", "data/app.db")
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    max_resume_mb: int = 5
    allowed_resume_extensions: tuple[str, ...] = (".pdf", ".docx")
    demo_email: str = "demo@aicoach.local"
    whisper_model_size: str = os.getenv("WHISPER_MODEL_SIZE", "tiny")
    face_landmarker_path: Path = BASE_DIR / "data/models/face_landmarker.task"
    pose_landmarker_path: Path = BASE_DIR / "data/models/pose_landmarker_lite.task"

    def gemini_key_status(self) -> tuple[bool, str]:
        """Validate server-side GEMINI_API_KEY presence and format without calling the API."""
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            return (
                False,
                "GEMINI_API_KEY is missing. Copy .env.example to .env and add your Google AI Studio key for Gemini features (offline fallback remains available).",
            )
        if key in {"your_gemini_api_key_here", "CHANGEME", "placeholder"}:
            return (
                False,
                "GEMINI_API_KEY is still set to the placeholder value in .env. Replace it with your own key.",
            )
        if any(ch.isspace() for ch in key) or len(key) < 20:
            return (
                False,
                "GEMINI_API_KEY appears malformed (unexpected whitespace or invalid length). Verify your .env entry.",
            )
        return (True, "Server-side GEMINI_API_KEY is configured in .env.")

    @property
    def is_gemini_configured(self) -> bool:
        """Return True when a valid-looking Gemini API key is set server-side."""
        ok, _ = self.gemini_key_status()
        return ok

    def ensure_directories(self) -> None:
        """Create required local runtime directories if absent."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


def _resolve_db_path(raw_path: str) -> Path:
    candidate = Path(raw_path.strip() or "data/app.db")
    return candidate if candidate.is_absolute() else BASE_DIR / candidate


def get_settings() -> Settings:
    """Return a fresh Settings instance reflecting current environment variables."""
    load_dotenv(BASE_DIR / ".env", override=False)
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        db_path=_resolve_db_path(os.getenv("DB_PATH", "data/app.db")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        whisper_model_size=os.getenv("WHISPER_MODEL_SIZE", "tiny"),
    )
