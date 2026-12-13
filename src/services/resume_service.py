"""Secure resume upload validation, text extraction (PDF/DOCX), and structured analysis."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from config.prompts import (
    RESUME_EXTRACTION_SYSTEM_PROMPT,
    ResumeProfile,
    build_resume_extraction_prompt,
)
from src.ai.fallbacks import fallback_extract_resume_profile
from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError
from src.db.models import ResumeRecord
from src.db.repositories import ResumeRepository
from src.utils.validators import sanitize_filename, sanitize_text, validate_resume_file

MIN_READABLE_CHARS = 30


@dataclass(frozen=True)
class TextExtractionResult:
    """Result of validating and extracting plain text from an uploaded resume."""

    success: bool
    message: str
    filename: str = ""
    extracted_text: str = ""


@dataclass(frozen=True)
class ResumeAnalysisResult:
    """Outcome of parsing and persisting an uploaded resume."""

    success: bool
    message: str
    record: ResumeRecord | None = None
    profile: ResumeProfile | None = None
    engine_mode: str = "gemini"  # "gemini" | "fallback"


class ResumeService:
    """Handles PDF/DOCX extraction, grounded profile parsing, and resume persistence."""

    def __init__(self, resume_repo: ResumeRepository, gemini_client: GeminiClient) -> None:
        self._resume_repo = resume_repo
        self._gemini = gemini_client

    def extract_text_from_bytes(
        self,
        filename: str,
        file_bytes: bytes,
        max_mb: int = 5,
    ) -> TextExtractionResult:
        """Validate file type/size/signature and extract plain text from PDF or DOCX."""
        validation = validate_resume_file(filename=filename, file_bytes=file_bytes, max_mb=max_mb)
        safe_name = sanitize_filename(filename)
        if not validation.is_valid:
            return TextExtractionResult(False, validation.message, filename=safe_name)

        ext = Path(safe_name).suffix.lower()
        try:
            if ext == ".pdf":
                raw_text = self._extract_pdf_text(file_bytes)
            else:
                raw_text = self._extract_docx_text(file_bytes)
        except ValueError as exc:
            return TextExtractionResult(False, str(exc), filename=safe_name)

        cleaned = sanitize_text(raw_text, max_length=15000)
        if len(cleaned) < MIN_READABLE_CHARS:
            return TextExtractionResult(
                False,
                "The uploaded file contains too little readable text. If this is a scanned/image-only PDF, "
                "please upload a text-selectable PDF or DOCX file.",
                filename=safe_name,
            )

        return TextExtractionResult(
            success=True,
            message=f"Extracted {len(cleaned)} characters from {safe_name}.",
            filename=safe_name,
            extracted_text=cleaned,
        )

    def analyze_resume(
        self,
        user_id: int,
        filename: str,
        file_bytes: bytes,
        max_mb: int = 5,
        allow_fallback: bool = False,
    ) -> ResumeAnalysisResult:
        """Extract resume text, parse structured sections, and save to SQLite."""
        extraction = self.extract_text_from_bytes(
            filename=filename,
            file_bytes=file_bytes,
            max_mb=max_mb,
        )
        if not extraction.success:
            return ResumeAnalysisResult(False, extraction.message)

        prompt = build_resume_extraction_prompt(extraction.extracted_text)
        engine_mode = "gemini"
        notice = "Resume analysed using Gemini AI."

        try:
            profile = self._gemini.generate_structured(
                system_prompt=RESUME_EXTRACTION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=ResumeProfile,
                temperature=0.1,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return ResumeAnalysisResult(False, str(exc))
            profile = fallback_extract_resume_profile(extraction.extracted_text)
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Extracted sections using Local Keyword Fallback."

        record = self._resume_repo.save_resume(
            user_id=user_id,
            filename=extraction.filename,
            extracted_text=extraction.extracted_text,
            parsed_profile_json=profile.model_dump_json(),
        )
        return ResumeAnalysisResult(
            success=True,
            message=notice,
            record=record,
            profile=profile,
            engine_mode=engine_mode,
        )

    @staticmethod
    def parse_profile_json(parsed_profile_json: str) -> ResumeProfile | None:
        """Safely deserialize a saved ResumeProfile JSON string."""
        if not parsed_profile_json or not parsed_profile_json.strip():
            return None
        try:
            return ResumeProfile.model_validate_json(parsed_profile_json)
        except Exception:
            return None

    @staticmethod
    def _extract_pdf_text(file_bytes: bytes) -> str:
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if reader.is_encrypted:
                try:
                    decrypt_status = reader.decrypt("")
                    if decrypt_status == 0:
                        raise ValueError(
                            "Encrypted or password-protected PDF files cannot be read. Upload an unlocked PDF."
                        )
                except ValueError:
                    raise
                except Exception as exc:
                    raise ValueError(
                        "Encrypted or password-protected PDF files cannot be read. Upload an unlocked PDF."
                    ) from exc

            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            return "\n\n".join(p for p in pages if p)
        except ValueError:
            raise
        except (PdfReadError, OSError, KeyError, TypeError) as exc:
            raise ValueError("Unable to read PDF file. The file may be corrupted or unsupported.") from exc

    @staticmethod
    def _extract_docx_text(file_bytes: bytes) -> str:
        try:
            doc = Document(io.BytesIO(file_bytes))
            chunks: list[str] = []
            for para in doc.paragraphs:
                txt = para.text.strip()
                if txt:
                    chunks.append(txt)
            for table in doc.tables:
                for row in table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        chunks.append(" | ".join(row_cells))
            return "\n".join(chunks)
        except (BadZipFile, PackageNotFoundError, OSError, ValueError, KeyError) as exc:
            raise ValueError("Unable to read DOCX file. The file may be corrupted or invalid.") from exc
