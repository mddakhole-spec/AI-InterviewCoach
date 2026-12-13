"""Comprehensive Phase 6 tests: Reports, Session History, Analytics, Comparison, and PDF Export."""

from __future__ import annotations

import io
import json
from pathlib import Path

from pypdf import PdfReader

from config.prompts import RUBRIC_CRITERIA
from src.ai.gemini_client import GeminiClient
from src.db.connection import get_connection, init_db
from src.db.repositories import ReportRepository, SessionRepository, UserRepository
from src.services.analytics_service import AnalyticsService
from src.services.auth_service import AuthService
from src.services.evaluation_service import EvaluationService
from src.services.pdf_export_service import PdfExportService
from src.services.speech_service import SpeechMetrics


def _setup_repos(tmp_path: Path):
    db_path = tmp_path / "phase6_test.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    report_repo = ReportRepository(db_path)
    user = AuthService(user_repo).register_user(
        "p6student@college.edu", "Phase Six Student", "PassWord123"
    ).user
    assert user is not None
    eval_svc = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=GeminiClient(api_key=""),
    )
    return db_path, user, session_repo, report_repo, eval_svc


def _create_session_with_turns(
    session_repo: SessionRepository,
    user_id: int,
    role_title: str,
    category: str,
    turns_data: list[tuple[str, str, str, str]],
    status: str = "completed",
    jd_text: str = "",
):
    sess = session_repo.create_session(
        user_id=user_id,
        role_title=role_title,
        category=category,
        difficulty="Fresher / Entry Level",
        duration_minutes=15,
        jd_text=jd_text,
    )
    for idx, (topic, q_text, ans_text, mode) in enumerate(turns_data, start=1):
        t = session_repo.add_turn(
            session_id=sess.id,
            turn_number=idx,
            question_text=q_text,
            question_topic=topic,
            is_followup=False,
        )
        if ans_text:
            session_repo.update_turn_answer(
                turn_id=t.id,
                answer_text=ans_text,
                answer_mode=mode,
                duration_seconds=22.0,
            )
    if status != "in_progress":
        session_repo.update_session_status(sess.id, user_id, status)
    return session_repo.get_session(sess.id, user_id)


def test_report_completeness_and_no_duplicate_reports(tmp_path: Path) -> None:
    """Verify report includes 6 criteria + weak-answer topics and never duplicates rows per session."""
    db_path, user, session_repo, report_repo, eval_svc = _setup_repos(tmp_path)
    sess = _create_session_with_turns(
        session_repo,
        user.id,
        role_title="Backend Python Intern",
        category="Technical",
        turns_data=[
            (
                "DATA STRUCTURES",
                "Explain list vs tuple in Python.",
                "Lists are mutable sequences while tuples are immutable.",
                "text",
            ),
            (
                "SQL JOINS",
                "Describe how INNER JOIN differs from LEFT JOIN.",
                "I don't know.",
                "text",
            ),
        ],
        jd_text="Seeking Backend Python Intern with SQL and FastAPI experience.",
    )
    assert sess is not None

    first_res = eval_svc.evaluate_session(sess.id, user.id, allow_fallback=True)
    second_res = eval_svc.evaluate_session(sess.id, user.id, allow_fallback=True)
    assert first_res.success and second_res.success
    assert second_res.reused_count == 2 and second_res.newly_evaluated_count == 0

    with get_connection(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM performance_reports WHERE session_id = ?", (sess.id,)
        ).fetchone()[0]
    assert count == 1

    rep = report_repo.get_by_session(sess.id)
    assert rep is not None
    crit = json.loads(rep.criteria_averages_json)
    assert set(crit.keys()) == set(RUBRIC_CRITERIA)
    topics = json.loads(rep.recommended_topics_json)
    improvements = json.loads(rep.improvements_json)
    assert any("SQL JOINS" in item for item in improvements)
    assert any("SQL JOINS" in t or "Strengthen" in t for t in topics)


def test_progress_excludes_incomplete_and_unevaluated_sessions(tmp_path: Path) -> None:
    """Ensure incomplete and unevaluated sessions appear in history but never pollute averages."""
    _, user, session_repo, report_repo, eval_svc = _setup_repos(tmp_path)

    # Session 1: Completed & Evaluated (strong answer)
    s1 = _create_session_with_turns(
        session_repo,
        user.id,
        "Python Developer",
        "Technical",
        [
            (
                "TESTING",
                "Why do we write unit tests in Python?",
                "Unit tests verify individual functions with assertions and fixtures, because early regression checks reduce bugs in production.",
                "text",
            )
        ],
    )
    assert s1 is not None
    assert eval_svc.evaluate_session(s1.id, user.id, allow_fallback=True).success

    # Session 2: Completed & Awaiting Evaluation (NOT evaluated)
    s2 = _create_session_with_turns(
        session_repo,
        user.id,
        "Data Analyst Intern",
        "Technical",
        [("SQL", "Explain GROUP BY.", "It groups rows by key columns.", "text")],
        status="completed",
    )
    assert s2 is not None

    # Session 3: Incomplete (in_progress) even with partial evaluation on turn
    s3 = _create_session_with_turns(
        session_repo,
        user.id,
        "Frontend Intern",
        "HR",
        [("MOTIVATION", "Why this role?", "I don't know.", "text")],
        status="in_progress",
    )
    assert s3 is not None
    assert eval_svc.evaluate_session(s3.id, user.id, allow_fallback=True).success

    analytics = AnalyticsService(session_repo, report_repo)
    progress = analytics.compute_user_progress(user.id)

    assert progress.total_sessions == 3
    assert progress.completed_sessions == 2
    assert progress.evaluated_completed_count == 1
    assert progress.awaiting_evaluation_count == 1
    assert progress.incomplete_count == 1

    # Single evaluated completed session -> trend length is 1 and improvement delta is None (not fabricated!)
    assert len(progress.trend_points) == 1
    assert progress.trend_points[0].session_id == s1.id
    assert progress.overall_improvement_delta is None
    assert progress.mean_overall_score == progress.trend_points[0].overall_score

    # Session history exposes all 3 sessions with distinct accurate labels
    by_id = {row.id: row for row in progress.history_rows}
    assert by_id[s1.id].evaluation_status_label == "EVALUATED"
    assert by_id[s2.id].evaluation_status_label == "AWAITING EVALUATION"
    assert by_id[s2.id].overall_score is None
    assert by_id[s3.id].evaluation_status_label == "IN PROGRESS · PARTIAL REPORT"


def test_multi_session_comparison_speech_trends_and_recommendations(tmp_path: Path) -> None:
    """Verify multi-session progress deltas, session comparison, speech trends, and recommendations."""
    _, user, session_repo, report_repo, eval_svc = _setup_repos(tmp_path)

    # Weak baseline session
    s1 = _create_session_with_turns(
        session_repo,
        user.id,
        "Junior Developer",
        "Technical",
        [("OOP", "Explain inheritance in Python.", "I have no idea.", "text")],
        jd_text="Junior Developer requiring Python, OOP, REST APIs",
    )
    assert s1 is not None
    assert eval_svc.evaluate_session(s1.id, user.id, allow_fallback=True).success

    # Stronger second session with speech metrics attached on voice turn
    s2 = _create_session_with_turns(
        session_repo,
        user.id,
        "Junior Developer",
        "Technical",
        [
            (
                "REST APIS",
                "How do HTTP status codes classify responses?",
                "HTTP status codes group responses cleanly: for example, 200 indicates success, 400 signals a client error, and 500 indicates a server failure.",
                "voice",
            )
        ],
        jd_text="Junior Developer requiring Python, OOP, REST APIs",
    )
    assert s2 is not None
    turns_s2 = session_repo.list_session_turns(s2.id)
    session_repo.update_turn_media_metrics(
        turn_id=turns_s2[0].id,
        speech_metrics_json=SpeechMetrics(
            stt_engine="faster-whisper",
            word_count=23,
            total_duration_seconds=12.0,
            active_speaking_seconds=10.0,
            total_pause_seconds=1.2,
            significant_pause_count=1,
            longest_pause_seconds=1.2,
            overall_wpm=115.0,
            active_speaking_wpm=138.0,
            filler_count=1,
            filler_breakdown={"like": 1},
            observations=["Steady active speaking pace."],
        ).model_dump_json(),
    )
    assert eval_svc.evaluate_session(s2.id, user.id, allow_fallback=True).success

    analytics = AnalyticsService(session_repo, report_repo)
    progress = analytics.compute_user_progress(user.id)

    assert progress.evaluated_completed_count == 2
    assert progress.overall_improvement_delta is not None
    assert progress.overall_improvement_delta > 0
    assert len(progress.speech_trends) == 1
    assert progress.speech_trends[0].session_id == s2.id
    assert progress.speech_trends[0].avg_active_wpm == 138.0

    cmp_res = analytics.compare_sessions(
        progress.evaluated_reports[0], progress.evaluated_reports[1]
    )
    assert cmp_res.overall_delta > 0
    assert len(cmp_res.improved_criteria) > 0

    recs = analytics.derive_dashboard_recommendations(progress)
    assert len(recs) >= 2
    assert any("Target Criterion" in r.title for r in recs)


def test_pdf_export_contains_sections_and_redacts_secrets(tmp_path: Path) -> None:
    """Verify Swiss PDF export renders cleanly, handles Unicode, and redacts keys/paths."""
    db_path, user, session_repo, report_repo, eval_svc = _setup_repos(tmp_path)
    sess = _create_session_with_turns(
        session_repo,
        user.id,
        "Cloud Support Associate — Tier 1",
        "Mixed (Technical + HR)",
        [
            (
                "DEBUGGING",
                "How do you troubleshoot a failing endpoint?",
                "First I reproduce with curl — check logs at C:\\Users\\secret\\app.log — avoid leaking AIzaSyDummyLeakedSecretKey12345.",
                "voice",
            )
        ],
    )
    assert sess is not None
    turns = session_repo.list_session_turns(sess.id)
    session_repo.update_turn_media_metrics(
        turn_id=turns[0].id,
        speech_metrics_json=SpeechMetrics(
            stt_engine="faster-whisper",
            word_count=18,
            total_duration_seconds=10.0,
            active_speaking_seconds=8.5,
            total_pause_seconds=0.0,
            significant_pause_count=0,
            longest_pause_seconds=0.0,
            overall_wpm=108.0,
            active_speaking_wpm=127.0,
            filler_count=0,
            filler_breakdown={},
            observations=["Clear pacing."],
        ).model_dump_json(),
        vision_metrics_json=json.dumps(
            {
                "face_visible": True,
                "horizontal_position": "centered",
                "vertical_position": "eye-level",
                "distance_framing": "well-framed",
                "camera_facing": "facing camera",
                "posture_observation": "upright framing",
                "detector_used": "opencv_haar",
                "recommendations": ["Maintain lighting."],
                "limitation_notice": "Snapshot framing check only.",
            }
        ),
    )
    assert eval_svc.evaluate_session(sess.id, user.id, allow_fallback=True).success
    rep = report_repo.get_by_session(sess.id)
    turns = session_repo.list_session_turns(sess.id)
    assert rep is not None

    pdf_bytes = PdfExportService.generate_session_report_pdf(
        session=sess,
        report=rep,
        turns=turns,
        candidate_display_name=user.full_name,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500

    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "INTERVIEW PERFORMANCE REPORT" in extracted
    assert "SIX-CRITERIA RUBRIC EVALUATION" in extracted
    assert "QUESTION-WISE FEEDBACK" in extracted
    assert "Relevance" in extracted
    assert "faster-whisper" in extracted
    assert "opencv_haar" in extracted
    assert "AIzaSyDummyLeakedSecretKey12345" not in extracted
    assert str(db_path) not in extracted
    assert "p6student@college.edu" not in extracted


def test_archived_report_view_does_not_mutate_completed_session(tmp_path: Path) -> None:
    """Opening Analytics and Report pages must not alter completed sessions or saved evaluations."""
    from unittest.mock import patch

    from config.settings import Settings
    from src.ui import components
    from src.ui.pages import analytics, report
    from tests.test_ui_smoke import _MockStreamlit

    db_path, user, session_repo, report_repo, eval_svc = _setup_repos(tmp_path)
    sess = _create_session_with_turns(
        session_repo,
        user.id,
        "Software Engineer Intern",
        "Technical",
        [("PYTHON", "Explain dictionaries.", "Hash maps store key-value pairs with O(1) average lookup.", "text")],
    )
    assert sess is not None
    assert eval_svc.evaluate_session(sess.id, user.id, allow_fallback=True).success

    before_rep = report_repo.get_by_session(sess.id)
    before_turns = session_repo.list_session_turns(sess.id)
    assert before_rep is not None

    mock_st = _MockStreamlit()
    mock_st.session_state["report_session_id"] = sess.id
    cfg = Settings(db_path=db_path)

    with patch.multiple(components, st=mock_st), patch.multiple(report, st=mock_st), patch.multiple(analytics, st=mock_st):
        analytics.render_analytics_page(user=user, session_repo=session_repo, report_repo=report_repo)
        report.render_report_page(
            user=user,
            settings=cfg,
            session_repo=session_repo,
            report_repo=report_repo,
            evaluation_service=eval_svc,
        )

    after_sess = session_repo.get_session(sess.id, user.id)
    after_rep = report_repo.get_by_session(sess.id)
    after_turns = session_repo.list_session_turns(sess.id)
    assert after_sess is not None and after_sess.status == "completed"
    assert after_rep == before_rep
    assert after_turns == before_turns
