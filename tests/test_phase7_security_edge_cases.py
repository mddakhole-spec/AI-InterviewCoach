"""Phase 7 comprehensive tests: security isolation, upload hardening, API resilience, WAL/indexes & concurrency."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock

from config.settings import get_settings
from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError
from src.db.connection import get_connection, init_db
from src.db.repositories import (
    ReportRepository,
    ResumeRepository,
    SessionRepository,
    UserRepository,
)
from src.services.analytics_service import AnalyticsService
from src.services.auth_service import AuthService
from src.services.evaluation_service import EvaluationService
from src.services.interviewer_service import InterviewerService
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService
from src.utils.logger import SecretRedactionFilter
from src.utils.validators import sanitize_filename, sanitize_text, validate_resume_file


def test_cross_user_isolation_across_repos_and_services(tmp_path: Path) -> None:
    """Ensure User B cannot read, mutate, evaluate, or delete User A's records."""
    db_path = tmp_path / "isolation.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    report_repo = ReportRepository(db_path)

    auth = AuthService(user_repo)
    user_a = auth.register_user("alice@college.edu", "Alice Student", "PassWord123").user
    user_b = auth.register_user("bob@college.edu", "Bob Student", "PassWord123").user
    assert user_a is not None and user_b is not None

    res_a = resume_repo.save_resume(user_a.id, "alice_cv.pdf", "Alice Python SQL", '{"skills":["Python"]}')
    sess_a = session_repo.create_session(user_a.id, "Backend Intern", "Technical", "Fresher", 15)
    t1 = session_repo.add_turn(sess_a.id, 1, "Explain Python dicts.", "PYTHON")
    session_repo.update_turn_answer(t1.id, "Hash maps with O(1) lookup.", "text", 18.0)
    session_repo.update_session_status(sess_a.id, user_a.id, "completed")

    eval_svc = EvaluationService(session_repo, report_repo, GeminiClient(api_key=""), resume_repo=resume_repo)
    assert eval_svc.evaluate_session(sess_a.id, user_a.id, allow_fallback=True).success is True

    # Cross-user access checks for User B
    assert session_repo.get_session(sess_a.id, user_b.id) is None
    assert session_repo.list_user_sessions(user_b.id) == []
    assert session_repo.list_session_history(user_b.id) == []
    assert report_repo.list_user_reports(user_b.id) == []
    assert resume_repo.get_resume(res_a.id, user_b.id) is None
    assert resume_repo.list_user_resumes(user_b.id) == []

    b_progress = AnalyticsService(session_repo, report_repo).compute_user_progress(user_b.id)
    assert b_progress.total_sessions == 0 and b_progress.evaluated_completed_count == 0

    unauth_eval = eval_svc.evaluate_session(sess_a.id, user_b.id, allow_fallback=True)
    assert unauth_eval.success is False and "not found" in unauth_eval.message.lower()

    interviewer = InterviewerService(session_repo, GeminiClient(api_key=""), resume_repo=resume_repo)
    unauth_adv = interviewer.submit_answer_and_advance(
        session_id=sess_a.id,
        user_id=user_b.id,
        turn_id=t1.id,
        answer_text="Hijacked attempt",
    )
    assert unauth_adv.success is False

    # Wiping User B history must leave User A's resume, session, and report intact
    auth.wipe_user_history(user_b.id)
    assert session_repo.get_session(sess_a.id, user_a.id) is not None
    assert resume_repo.get_resume(res_a.id, user_a.id) is not None
    assert report_repo.get_by_session(sess_a.id) is not None


def test_malformed_oversized_disguised_and_traversal_uploads(tmp_path: Path) -> None:
    """Validate file-upload security checks against traversal, disguised binaries, corruption, and size limits."""
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_text("hello\x00world   ", max_length=8) == "hellowor"

    # Disguised executable renamed to .pdf
    exe_check = validate_resume_file("malware.pdf", b"MZ\x90\x00binarypayload")
    assert not exe_check.is_valid and "%PDF-" in exe_check.message

    # Disguised plain text renamed to .docx
    fake_docx = validate_resume_file("notes.docx", b"Just plain text")
    assert not fake_docx.is_valid and "valid DOCX" in fake_docx.message

    # Oversized (> 5 MB)
    oversized = b"%PDF-1.7\n" + (b"0" * (5 * 1024 * 1024 + 10))
    size_check = validate_resume_file("huge.pdf", oversized, max_mb=5)
    assert not size_check.is_valid and "5 MB" in size_check.message

    # Corrupted PDF bytes fail extraction safely without crashing
    db_path = tmp_path / "upload.db"
    init_db(db_path)
    user = AuthService(UserRepository(db_path)).register_user("up@college.edu", "Up User", "PassWord123").user
    assert user is not None
    resume_svc = ResumeService(ResumeRepository(db_path), GeminiClient(api_key=""))
    res = resume_svc.analyze_resume(user.id, "../bad.pdf", b"%PDF-1.7\nnot-a-valid-xref", allow_fallback=True)
    assert res.success is False


def test_api_failures_auth_rate_limits_and_timeouts(tmp_path: Path, monkeypatch) -> None:
    """Ensure API 401/403, 429 quota, and network timeout failures fail safely across services."""
    monkeypatch.setattr("time.sleep", lambda *_args, **_kwargs: None)

    mock_sdk = MagicMock()
    client = GeminiClient(api_key="AIzaSyFakeValidLookingKeyForUnitTest12345", max_retries=1)
    client._client = mock_sdk

    from pydantic import BaseModel

    class _DummySchema(BaseModel):
        value: str

    # 1. Invalid key (401/403) fails immediately as GeminiConfigurationError without retry
    mock_sdk.models.generate_content.side_effect = RuntimeError("401 API_KEY_INVALID")
    try:
        client.generate_structured("sys", "usr", _DummySchema)
        assert False, "Expected GeminiConfigurationError"
    except GeminiConfigurationError:
        assert mock_sdk.models.generate_content.call_count == 1

    # 2. Rate limit (429) retries then raises user-friendly GeminiAPIError
    mock_sdk.models.generate_content.reset_mock()
    mock_sdk.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED quota")
    try:
        client.generate_structured("sys", "usr", _DummySchema)
        assert False, "Expected GeminiAPIError"
    except GeminiAPIError as exc:
        assert "rate limit" in str(exc).lower()
        assert mock_sdk.models.generate_content.call_count == 2

    # 3. Network timeout surfaces GeminiAPIError in JDService & EvaluationService when fallback=False
    mock_sdk.models.generate_content.side_effect = TimeoutError("timed out")
    jd_res = JDService(client).analyze_job_description(
        "Looking for Python developer with SQL and REST API experience.",
        role_title="Backend Intern",
        allow_fallback=False,
    )
    assert jd_res.success is False and "reach gemini" in jd_res.message.lower()


def test_secret_redaction_and_cascade_deletions(tmp_path: Path, monkeypatch) -> None:
    """Verify URL keys, bearer tokens, env keys, and bcrypt hashes are redacted, and deletions cascade cleanly."""
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyCustomEnvKey9876543210ABCDE")
    filt = SecretRedactionFilter()

    record = logging.LogRecord(
        name="sec",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=(
            "Calling https://host/api?key=secretQuery99&api_key=abc123 "
            "Authorization: Bearer tok_xyz123 key=AIzaSyCustomEnvKey9876543210ABCDE "
            "hash=$2b$12$R9h/cIPz0gi.URNNX3kh2OPST9/PgBkqquzi.Ss7KIUgO2t0jWMUW"
        ),
        args=(),
        exc_info=None,
    )
    assert filt.filter(record) is True
    msg = str(record.msg)
    assert "AIzaSyCustomEnvKey9876543210ABCDE" not in msg
    assert "secretQuery99" not in msg
    assert "tok_xyz123" not in msg
    assert "R9h/cIPz0gi" not in msg

    db_path = tmp_path / "cascade.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    report_repo = ReportRepository(db_path)
    auth = AuthService(user_repo)

    user = auth.register_user("del@college.edu", "Delete User", "PassWord123").user
    assert user is not None
    resume_repo.save_resume(user.id, "cv.pdf", "text", "{}")
    sess = session_repo.create_session(user.id, "QA Intern", "Technical", "Fresher", 15)
    t = session_repo.add_turn(sess.id, 1, "What is regression testing?", "QA")
    session_repo.update_turn_answer(t.id, "Re-running tests after changes.", "text", 12.0)
    session_repo.update_session_status(sess.id, user.id, "completed")
    EvaluationService(session_repo, report_repo, GeminiClient(api_key="")).evaluate_session(
        sess.id, user.id, allow_fallback=True
    )

    # Wipe history keeps account, removes all practice records
    auth.wipe_user_history(user.id)
    assert user_repo.get_by_id(user.id) is not None
    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM interview_sessions").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM interview_turns").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM performance_reports").fetchone()[0] == 0

    # Recreate session & delete account removes user + cascades everything
    sess2 = session_repo.create_session(user.id, "QA Intern", "HR", "Fresher", 10)
    session_repo.add_turn(sess2.id, 1, "Why QA?", "HR")
    auth.delete_account(user.id)
    assert user_repo.get_by_id(user.id) is None
    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM interview_sessions").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM interview_turns").fetchone()[0] == 0


def test_wal_indexes_concurrency_and_existing_db_migration(tmp_path: Path, monkeypatch) -> None:
    """Verify WAL mode, query indexes, thread concurrency, repeatable migrations, and DB_PATH/WHISPER settings."""
    db_path = tmp_path / "wal_conc.db"
    init_db(db_path)
    # Repeatable re-init on already-initialized DB succeeds cleanly
    init_db(db_path)

    with get_connection(db_path) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"
        idx_names = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert {
            "idx_resumes_user_created",
            "idx_sessions_user_started",
            "idx_turns_session_turn",
            "idx_reports_session_id",
        }.issubset(idx_names)

    # Verify real data/app.db copy upgrades safely with zero row loss if present
    repo_db = Path(__file__).resolve().parent.parent / "data" / "app.db"
    if repo_db.is_file():
        copied_db = tmp_path / "copied_app.db"
        shutil.copy2(repo_db, copied_db)
        with sqlite3.connect(str(copied_db)) as before_conn:
            before_users = before_conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        init_db(copied_db)
        with get_connection(copied_db) as after_conn:
            after_users = after_conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            integrity = after_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        assert after_users == before_users and integrity == "ok"

    # Concurrent session creation & reads
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    user = AuthService(user_repo).register_user("conc@college.edu", "Concurrent Student", "PassWord123").user
    assert user is not None

    def _worker(idx: int) -> int:
        sess = session_repo.create_session(user.id, f"Role {idx}", "Technical", "Fresher", 10)
        session_repo.add_turn(sess.id, 1, f"Question {idx}", "TOPIC")
        return len(session_repo.list_session_history(user.id))

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(_worker, range(8)))
    assert len(counts) == 8 and max(counts) == 8

    # Verify get_settings forwards WHISPER_MODEL_SIZE and handles absolute/relative DB_PATH
    abs_db = tmp_path / "abs_settings.db"
    monkeypatch.setenv("DB_PATH", str(abs_db))
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "base")
    s_abs = get_settings()
    assert s_abs.db_path == abs_db and s_abs.whisper_model_size == "base"

    monkeypatch.setenv("DB_PATH", "data/relative_custom.db")
    s_rel = get_settings()
    assert s_rel.db_path == s_rel.base_dir / "data/relative_custom.db"
