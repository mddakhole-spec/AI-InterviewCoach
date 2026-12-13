"""Tests for Phase 3 Resume extraction (PDF/DOCX), JD gap analysis, and personalised prompts."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock

from docx import Document

from config.prompts import (
    AdaptiveTurnDecision,
    GeneratedQuestion,
    JobRequirementsProfile,
    ResumeJDGapAnalysis,
    ResumeProfile,
)
from src.ai.gemini_client import GeminiConfigurationError
from src.db.connection import init_db
from src.db.repositories import ResumeRepository, SessionRepository, UserRepository
from src.services.auth_service import AuthService
from src.services.interviewer_service import InterviewerService
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService


def _build_sample_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Anushka Verma", level=1)
    doc.add_paragraph("Education: B.Tech Computer Science, Delhi University (2022-2026), CGPA 8.7")
    doc.add_paragraph("Skills: Python, SQL, SQLite, Streamlit, Git, Pytest")
    doc.add_paragraph("Projects: Built AI Study Planner using Python and SQLite for exam revision.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Experience: Python Intern at CampusTech (Summer 2025)"
    table.cell(0, 1).text = "Qualifications: CBSE Class 12 AI Topper Certificate"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_sample_pdf_bytes(text: str) -> bytes:
    """Build a minimal valid single-page text PDF in pure Python for pypdf extraction tests."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_data = f"BT\n/F1 11 Tf\n50 750 Td\n({escaped}) Tj\nET\n".encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"endstream\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def _setup(tmp_path: Path):
    db_path = tmp_path / "p3_test.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    session_repo = SessionRepository(db_path)
    user = AuthService(user_repo).register_user("p3@college.edu", "P3 Student", "PassWord123").user
    assert user is not None
    return user, resume_repo, session_repo


def test_docx_and_pdf_extraction_and_validation_errors(tmp_path: Path) -> None:
    _, resume_repo, _ = _setup(tmp_path)
    service = ResumeService(resume_repo=resume_repo, gemini_client=MagicMock())

    # Valid DOCX (including table cells)
    docx_res = service.extract_text_from_bytes("student_resume.docx", _build_sample_docx_bytes())
    assert docx_res.success is True
    assert "Anushka Verma" in docx_res.extracted_text
    assert "Python Intern at CampusTech" in docx_res.extracted_text

    # Valid PDF
    pdf_bytes = _build_sample_pdf_bytes(
        "Education: BSc Computer Science. Skills: Python, SQL, Git. Project: Student Tracker."
    )
    pdf_res = service.extract_text_from_bytes("student_resume.pdf", pdf_bytes)
    assert pdf_res.success is True
    assert "Python" in pdf_res.extracted_text

    # Unsupported, empty, oversized, spoofed, and corrupted files
    assert not service.extract_text_from_bytes("notes.txt", b"hello world" * 10).success
    assert not service.extract_text_from_bytes("empty.pdf", b"").success
    assert not service.extract_text_from_bytes("huge.pdf", b"%PDF-" + b"x" * (6 * 1024 * 1024)).success
    assert not service.extract_text_from_bytes("spoof.pdf", b"Not actually a PDF document" * 5).success
    assert not service.extract_text_from_bytes("corrupt.pdf", b"%PDF-1.4\ncorrupted_stream").success
    assert not service.extract_text_from_bytes("corrupt.docx", b"PK\x03\x04corrupted_zip").success

    # Empty/too-short PDF text (simulating scanned image-only PDF)
    short_pdf = _build_sample_pdf_bytes("Hi")
    short_res = service.extract_text_from_bytes("scanned.pdf", short_pdf)
    assert short_res.success is False
    assert "too little readable text" in short_res.message.lower()


def test_resume_jd_analysis_and_personalised_interview_with_mocked_gemini(tmp_path: Path) -> None:
    user, resume_repo, session_repo = _setup(tmp_path)

    sample_resume_profile = ResumeProfile(
        education=["B.Tech Computer Science, Delhi University (CGPA 8.7)"],
        skills=["Python", "SQL", "SQLite", "Streamlit", "Git", "Pytest"],
        projects=["AI Study Planner using Python and SQLite"],
        experience=["Python Intern at CampusTech (Summer 2025)"],
        qualifications=["CBSE Class 12 AI Topper Certificate"],
        preparation_notes=["Explain SQLite schema design and test mocking in your Study Planner."],
    )
    sample_jd_profile = JobRequirementsProfile(
        role_summary="Entry-level Backend Python Developer working on APIs and databases.",
        required_skills=["Python", "SQL", "FastAPI", "Docker"],
        preferred_skills=["Pytest"],
        key_responsibilities=["Build REST endpoints", "Write automated unit tests"],
        qualifications=["B.Tech / B.Sc in CS or equivalent projects"],
    )
    sample_gap = ResumeJDGapAnalysis(
        matched_skills=["Python", "SQL", "Pytest"],
        missing_or_gap_skills=["FastAPI", "Docker"],
        transferable_evidence=["Built Python + SQLite web app with Streamlit"],
        honest_gap_summary="Strong Python and SQL foundation; FastAPI and Docker are key areas to study.",
        recommended_focus_topics=["REST API fundamentals with FastAPI", "Container basics in Docker"],
    )

    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = [
        sample_resume_profile,
        sample_jd_profile,
        sample_gap,
        GeneratedQuestion(
            topic="RESUME PROJECT — AI STUDY PLANNER",
            question="Walk me through your AI Study Planner project and how you designed its SQLite schema.",
            rationale="Grounded in candidate's listed project.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="JD GAP — FASTAPI",
            question="Although your resume uses Streamlit, how would you structure a REST endpoint in FastAPI?",
            decision_reason="Probing identified JD gap constructively.",
        ),
    ]

    resume_svc = ResumeService(resume_repo=resume_repo, gemini_client=mock_gemini)
    jd_svc = JDService(gemini_client=mock_gemini)
    interviewer_svc = InterviewerService(
        session_repo=session_repo,
        gemini_client=mock_gemini,
        resume_repo=resume_repo,
    )

    r_res = resume_svc.analyze_resume(user.id, "anushka.docx", _build_sample_docx_bytes())
    assert r_res.success is True and r_res.record is not None and r_res.profile == sample_resume_profile

    jd_text = (
        "Looking for a Junior Backend Python Developer with Python, SQL, FastAPI, Docker, and Pytest. "
        "Responsibilities include building REST APIs and writing automated tests."
    )
    jd_res = jd_svc.analyze_job_description(jd_text, role_title="Junior Backend Python Developer")
    assert jd_res.success is True and jd_res.profile == sample_jd_profile

    gap_res = jd_svc.compare_resume_and_jd(r_res.profile, jd_res.profile)
    assert gap_res.success is True and gap_res.analysis == sample_gap

    resume_ctx, jd_ctx = JDService.format_personalisation_context(
        resume_profile=r_res.profile,
        jd_profile=jd_res.profile,
        gap_analysis=gap_res.analysis,
    )
    assert "AI Study Planner" in resume_ctx
    assert "FastAPI" in jd_ctx

    start_res = interviewer_svc.start_interview(
        user_id=user.id,
        role_title="Junior Backend Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
        jd_text=jd_text,
        resume_id=r_res.record.id,
        resume_context=resume_ctx,
        jd_context=jd_ctx,
        jd_gap_json=gap_res.analysis.model_dump_json(),
    )
    assert start_res.success is True and start_res.first_turn is not None
    assert "AI Study Planner" in start_res.first_turn.question_text

    # Confirm initial prompt received resume_context and jd_context
    first_prompt = mock_gemini.generate_structured.call_args_list[3].kwargs["user_prompt"]
    assert "<resume_context>" in first_prompt and "<jd_context>" in first_prompt

    adv = interviewer_svc.submit_answer_and_advance(
        session_id=start_res.session.id,
        user_id=user.id,
        turn_id=start_res.first_turn.id,
        answer_text="I normalized tables for users and study tasks with foreign keys in SQLite.",
    )
    assert adv.success is True and adv.next_turn is not None
    second_prompt = mock_gemini.generate_structured.call_args_list[4].kwargs["user_prompt"]
    assert "AI Study Planner" in second_prompt and "FastAPI" in second_prompt


def test_offline_fallback_resume_and_jd_comparison(tmp_path: Path) -> None:
    user, resume_repo, _ = _setup(tmp_path)
    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = GeminiConfigurationError("No API key")

    resume_svc = ResumeService(resume_repo=resume_repo, gemini_client=mock_gemini)
    jd_svc = JDService(gemini_client=mock_gemini)

    # Fallback disabled -> clean error
    fail = resume_svc.analyze_resume(user.id, "r.docx", _build_sample_docx_bytes(), allow_fallback=False)
    assert fail.success is False

    # Fallback enabled -> deterministic grounded extraction & comparison
    ok = resume_svc.analyze_resume(user.id, "r.docx", _build_sample_docx_bytes(), allow_fallback=True)
    assert ok.success is True and ok.engine_mode == "fallback" and ok.profile is not None
    assert "Python" in ok.profile.skills and "SQL" in ok.profile.skills

    # Short JD rejected
    assert not jd_svc.analyze_job_description("Too short", allow_fallback=True).success

    jd_ok = jd_svc.analyze_job_description(
        "Required skills: Python, SQL, Docker, FastAPI. Responsibilities: Build backend APIs and tests.",
        role_title="Python Developer",
        allow_fallback=True,
    )
    assert jd_ok.success is True and jd_ok.profile is not None
    gap = jd_svc.compare_resume_and_jd(ok.profile, jd_ok.profile, allow_fallback=True)
    assert gap.success is True and gap.analysis is not None
    assert "Python" in gap.analysis.matched_skills
    assert "Docker" in gap.analysis.missing_or_gap_skills
