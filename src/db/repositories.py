"""Data access repositories for users and interview sessions."""

from __future__ import annotations

from pathlib import Path

from src.db.connection import get_connection
from src.db.models import (
    EvaluatedReportRow,
    InterviewSession,
    InterviewTurn,
    PerformanceReportRecord,
    ResumeRecord,
    SessionHistoryRow,
    SessionSummary,
    User,
)


class UserRepository:
    """SQLite persistence operations for user accounts."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def create_user(self, email: str, full_name: str, password_hash: str) -> User:
        """Insert a new user record and return the created User."""
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO users (email, full_name, password_hash)
                VALUES (?, ?, ?)
                """,
                (email.lower().strip(), full_name.strip(), password_hash),
            )
            user_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._to_user(row)

    def get_by_email(self, email: str) -> tuple[User, str] | None:
        """Fetch a user and password hash by email, or None if not found."""
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email.lower().strip(),),
            ).fetchone()
        if row is None:
            return None
        return self._to_user(row), str(row["password_hash"])

    def get_by_id(self, user_id: int) -> User | None:
        """Fetch a User by primary key."""
        with get_connection(self._db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._to_user(row) if row is not None else None

    def update_preferences(
        self,
        user_id: int,
        full_name: str,
        speech_consent_default: bool,
        camera_consent_default: bool,
        auto_delete_audio: bool,
    ) -> User | None:
        """Update user display name and recording/privacy defaults."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                UPDATE users
                SET full_name = ?,
                    speech_consent_default = ?,
                    camera_consent_default = ?,
                    auto_delete_audio = ?
                WHERE id = ?
                """,
                (
                    full_name.strip(),
                    int(speech_consent_default),
                    int(camera_consent_default),
                    int(auto_delete_audio),
                    user_id,
                ),
            )
        return self.get_by_id(user_id)

    def update_password_hash(self, user_id: int, password_hash: str) -> None:
        """Update the user's hashed password."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )

    def delete_user_data(self, user_id: int) -> None:
        """Delete all resumes, sessions, turns, and reports owned by user_id."""
        with get_connection(self._db_path) as conn:
            conn.execute("DELETE FROM interview_sessions WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM resumes WHERE user_id = ?", (user_id,))

    def delete_user_account(self, user_id: int) -> None:
        """Permanently delete user account and cascade all associated records."""
        with get_connection(self._db_path) as conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))

    @staticmethod
    def _to_user(row: object) -> User:
        return User(
            id=int(row["id"]),
            email=str(row["email"]),
            full_name=str(row["full_name"]),
            speech_consent_default=bool(row["speech_consent_default"]),
            camera_consent_default=bool(row["camera_consent_default"]),
            auto_delete_audio=bool(row["auto_delete_audio"]),
            created_at=str(row["created_at"]),
        )


class SessionRepository:
    """SQLite persistence operations for interview session summaries."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def list_user_sessions(self, user_id: int) -> list[SessionSummary]:
        """List saved interview sessions for a user ordered newest first."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    s.id,
                    s.role_title,
                    s.category,
                    s.difficulty,
                    s.duration_minutes,
                    s.status,
                    s.started_at,
                    r.overall_score
                FROM interview_sessions s
                LEFT JOIN performance_reports r ON r.session_id = s.id
                WHERE s.user_id = ?
                ORDER BY s.started_at DESC, s.id DESC
                """,
                (user_id,),
            ).fetchall()

        return [
            SessionSummary(
                id=int(row["id"]),
                role_title=str(row["role_title"]),
                category=str(row["category"]),
                difficulty=str(row["difficulty"]),
                duration_minutes=int(row["duration_minutes"]),
                status=str(row["status"]),
                started_at=str(row["started_at"]),
                overall_score=float(row["overall_score"]) if row["overall_score"] is not None else None,
                is_sample=False,
            )
            for row in rows
        ]

    def list_session_history(self, user_id: int) -> list[SessionHistoryRow]:
        """List detailed session history including JD target summary, turn counts, and report state."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    s.id,
                    s.role_title,
                    s.category,
                    s.difficulty,
                    s.duration_minutes,
                    s.status,
                    s.started_at,
                    s.completed_at,
                    s.jd_text,
                    r.overall_score,
                    r.created_at AS report_created_at,
                    COALESCE(SUM(CASE WHEN TRIM(COALESCE(t.answer_text, '')) != '' THEN 1 ELSE 0 END), 0) AS answered_count,
                    COALESCE(SUM(CASE WHEN TRIM(COALESCE(t.evaluation_json, '{}')) NOT IN ('', '{}') THEN 1 ELSE 0 END), 0) AS evaluated_count
                FROM interview_sessions s
                LEFT JOIN performance_reports r ON r.session_id = s.id
                LEFT JOIN interview_turns t ON t.session_id = s.id
                WHERE s.user_id = ?
                GROUP BY s.id
                ORDER BY s.started_at DESC, s.id DESC
                """,
                (user_id,),
            ).fetchall()

        history: list[SessionHistoryRow] = []
        for row in rows:
            jd_raw = str(row["jd_text"] or "").strip()
            has_jd = bool(jd_raw)
            if has_jd:
                first_line = next((ln.strip() for ln in jd_raw.splitlines() if ln.strip()), jd_raw)
                jd_summary = (first_line[:77] + "...") if len(first_line) > 80 else first_line
            else:
                jd_summary = "General role profile (No JD provided)"
            history.append(
                SessionHistoryRow(
                    id=int(row["id"]),
                    role_title=str(row["role_title"]),
                    category=str(row["category"]),
                    difficulty=str(row["difficulty"]),
                    duration_minutes=int(row["duration_minutes"]),
                    status=str(row["status"]),
                    started_at=str(row["started_at"]),
                    completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
                    jd_summary=jd_summary,
                    has_jd=has_jd,
                    answered_turn_count=int(row["answered_count"] or 0),
                    evaluated_turn_count=int(row["evaluated_count"] or 0),
                    overall_score=float(row["overall_score"]) if row["overall_score"] is not None else None,
                    report_created_at=str(row["report_created_at"]) if row["report_created_at"] is not None else None,
                )
            )
        return history

    def create_session(
        self,
        user_id: int,
        role_title: str,
        category: str,
        difficulty: str,
        duration_minutes: int,
        jd_text: str = "",
        jd_gap_json: str = "{}",
        resume_id: int | None = None,
        speech_enabled: bool = False,
        camera_enabled: bool = False,
    ) -> InterviewSession:
        """Create and return a new in-progress interview session."""
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO interview_sessions (
                    user_id, resume_id, role_title, category, difficulty,
                    duration_minutes, jd_text, jd_gap_json, speech_enabled, camera_enabled, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'in_progress')
                """,
                (
                    user_id,
                    resume_id,
                    role_title.strip(),
                    category,
                    difficulty,
                    int(duration_minutes),
                    jd_text.strip(),
                    jd_gap_json or "{}",
                    int(speech_enabled),
                    int(camera_enabled),
                ),
            )
            session_id = int(cursor.lastrowid)
            row = conn.execute("SELECT * FROM interview_sessions WHERE id = ?", (session_id,)).fetchone()
        return self._to_session(row)

    def get_session(self, session_id: int, user_id: int) -> InterviewSession | None:
        """Fetch an interview session owned by user_id."""
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM interview_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            ).fetchone()
        return self._to_session(row) if row is not None else None

    def update_session_status(self, session_id: int, user_id: int, status: str) -> None:
        """Update session status and set completed_at when finished."""
        with get_connection(self._db_path) as conn:
            if status in {"completed", "abandoned"}:
                conn.execute(
                    """
                    UPDATE interview_sessions
                    SET status = ?, completed_at = datetime('now')
                    WHERE id = ? AND user_id = ?
                    """,
                    (status, session_id, user_id),
                )
            else:
                conn.execute(
                    "UPDATE interview_sessions SET status = ? WHERE id = ? AND user_id = ?",
                    (status, session_id, user_id),
                )

    def add_turn(
        self,
        session_id: int,
        turn_number: int,
        question_text: str,
        question_topic: str,
        is_followup: bool = False,
    ) -> InterviewTurn:
        """Insert a newly generated question turn for a session."""
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO interview_turns (
                    session_id, turn_number, is_followup, question_text, question_topic
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, turn_number, int(is_followup), question_text.strip(), question_topic.strip()),
            )
            turn_id = int(cursor.lastrowid)
            row = conn.execute("SELECT * FROM interview_turns WHERE id = ?", (turn_id,)).fetchone()
        return self._to_turn(row)

    def update_turn_answer(
        self,
        turn_id: int,
        answer_text: str,
        answer_mode: str = "text",
        duration_seconds: float = 0.0,
    ) -> None:
        """Persist the candidate's response for an existing turn."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                UPDATE interview_turns
                SET answer_text = ?, answer_mode = ?, duration_seconds = ?
                WHERE id = ?
                """,
                (answer_text.strip(), answer_mode, float(duration_seconds), turn_id),
            )

    def update_turn_evaluation(self, turn_id: int, evaluation_json: str) -> None:
        """Persist serialized evaluation JSON for a single turn."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                "UPDATE interview_turns SET evaluation_json = ? WHERE id = ?",
                (evaluation_json, turn_id),
            )

    def update_turn_media_metrics(
        self,
        turn_id: int,
        speech_metrics_json: str | None = None,
        vision_metrics_json: str | None = None,
    ) -> None:
        """Persist optional speech and/or visual presentation observation JSON on a turn."""
        with get_connection(self._db_path) as conn:
            if speech_metrics_json is not None and vision_metrics_json is not None:
                conn.execute(
                    "UPDATE interview_turns SET speech_metrics_json = ?, vision_metrics_json = ? WHERE id = ?",
                    (speech_metrics_json, vision_metrics_json, turn_id),
                )
            elif speech_metrics_json is not None:
                conn.execute(
                    "UPDATE interview_turns SET speech_metrics_json = ? WHERE id = ?",
                    (speech_metrics_json, turn_id),
                )
            elif vision_metrics_json is not None:
                conn.execute(
                    "UPDATE interview_turns SET vision_metrics_json = ? WHERE id = ?",
                    (vision_metrics_json, turn_id),
                )

    def list_session_turns(self, session_id: int) -> list[InterviewTurn]:
        """Return all turns for a session in chronological turn_number order."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM interview_turns
                WHERE session_id = ?
                ORDER BY turn_number ASC, id ASC
                """,
                (session_id,),
            ).fetchall()
        return [self._to_turn(row) for row in rows]

    def delete_session(self, session_id: int, user_id: int) -> None:
        """Delete a single session owned by user_id (cascades to turns and report)."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                "DELETE FROM interview_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            )

    @staticmethod
    def _to_session(row: object) -> InterviewSession:
        return InterviewSession(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            resume_id=int(row["resume_id"]) if row["resume_id"] is not None else None,
            role_title=str(row["role_title"]),
            category=str(row["category"]),
            difficulty=str(row["difficulty"]),
            duration_minutes=int(row["duration_minutes"]),
            jd_text=str(row["jd_text"]),
            jd_gap_json=str(row["jd_gap_json"]),
            speech_enabled=bool(row["speech_enabled"]),
            camera_enabled=bool(row["camera_enabled"]),
            status=str(row["status"]),
            started_at=str(row["started_at"]),
            completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
        )

    @staticmethod
    def _to_turn(row: object) -> InterviewTurn:
        return InterviewTurn(
            id=int(row["id"]),
            session_id=int(row["session_id"]),
            turn_number=int(row["turn_number"]),
            is_followup=bool(row["is_followup"]),
            question_text=str(row["question_text"]),
            question_topic=str(row["question_topic"]),
            answer_text=str(row["answer_text"]),
            answer_mode=str(row["answer_mode"]),
            duration_seconds=float(row["duration_seconds"]),
            created_at=str(row["created_at"]),
            evaluation_json=str(row["evaluation_json"]) if row["evaluation_json"] is not None else "{}",
            speech_metrics_json=str(row["speech_metrics_json"]) if row["speech_metrics_json"] is not None else None,
            vision_metrics_json=str(row["vision_metrics_json"]) if row["vision_metrics_json"] is not None else None,
        )


class ResumeRepository:
    """SQLite persistence operations for uploaded resumes and parsed profiles."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def save_resume(
        self,
        user_id: int,
        filename: str,
        extracted_text: str,
        parsed_profile_json: str,
    ) -> ResumeRecord:
        """Store an extracted resume and its structured JSON profile."""
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO resumes (user_id, filename, extracted_text, parsed_profile_json)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, filename, extracted_text, parsed_profile_json),
            )
            resume_id = int(cursor.lastrowid)
            row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
        return self._to_resume(row)

    def get_resume(self, resume_id: int, user_id: int) -> ResumeRecord | None:
        """Fetch a resume owned by user_id."""
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM resumes WHERE id = ? AND user_id = ?",
                (resume_id, user_id),
            ).fetchone()
        return self._to_resume(row) if row is not None else None

    def list_user_resumes(self, user_id: int) -> list[ResumeRecord]:
        """List resumes uploaded by user_id, newest first."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM resumes WHERE user_id = ? ORDER BY created_at DESC, id DESC",
                (user_id,),
            ).fetchall()
        return [self._to_resume(row) for row in rows]

    def delete_resume(self, resume_id: int, user_id: int) -> None:
        """Delete a single resume owned by user_id."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                "DELETE FROM resumes WHERE id = ? AND user_id = ?",
                (resume_id, user_id),
            )

    @staticmethod
    def _to_resume(row: object) -> ResumeRecord:
        return ResumeRecord(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            filename=str(row["filename"]),
            extracted_text=str(row["extracted_text"]),
            parsed_profile_json=str(row["parsed_profile_json"]),
            created_at=str(row["created_at"]),
        )


class ReportRepository:
    """SQLite persistence operations for evaluated session performance summaries."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def upsert_report(
        self,
        session_id: int,
        overall_score: float,
        criteria_averages_json: str,
        summary_text: str,
        strengths_json: str,
        improvements_json: str,
        recommended_topics_json: str,
        next_steps_json: str,
    ) -> PerformanceReportRecord:
        """Insert or update the performance report row for a session."""
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO performance_reports (
                    session_id, overall_score, criteria_averages_json, summary_text,
                    strengths_json, improvements_json, recommended_topics_json, next_steps_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    overall_score = excluded.overall_score,
                    criteria_averages_json = excluded.criteria_averages_json,
                    summary_text = excluded.summary_text,
                    strengths_json = excluded.strengths_json,
                    improvements_json = excluded.improvements_json,
                    recommended_topics_json = excluded.recommended_topics_json,
                    next_steps_json = excluded.next_steps_json,
                    created_at = datetime('now')
                """,
                (
                    session_id,
                    float(overall_score),
                    criteria_averages_json,
                    summary_text,
                    strengths_json,
                    improvements_json,
                    recommended_topics_json,
                    next_steps_json,
                ),
            )
            row = conn.execute(
                "SELECT * FROM performance_reports WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return self._to_report(row)

    def get_by_session(self, session_id: int) -> PerformanceReportRecord | None:
        """Fetch a persisted report by session_id."""
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM performance_reports WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return self._to_report(row) if row is not None else None

    def list_user_reports(
        self,
        user_id: int,
        completed_only: bool = False,
        newest_first: bool = False,
    ) -> list[EvaluatedReportRow]:
        """List all persisted performance reports owned by a user, joined with session metadata."""
        status_clause = "AND s.status = 'completed'" if completed_only else ""
        order_dir = "DESC" if newest_first else "ASC"
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT
                    r.id AS report_id,
                    r.session_id,
                    s.role_title,
                    s.category,
                    s.difficulty,
                    s.duration_minutes,
                    s.status AS session_status,
                    s.started_at,
                    s.completed_at,
                    s.jd_text,
                    s.jd_gap_json,
                    r.overall_score,
                    r.criteria_averages_json,
                    r.summary_text,
                    r.strengths_json,
                    r.improvements_json,
                    r.recommended_topics_json,
                    r.next_steps_json,
                    r.created_at AS report_created_at
                FROM performance_reports r
                INNER JOIN interview_sessions s ON s.id = r.session_id
                WHERE s.user_id = ? {status_clause}
                ORDER BY s.started_at {order_dir}, s.id {order_dir}
                """,
                (user_id,),
            ).fetchall()

        return [
            EvaluatedReportRow(
                report_id=int(row["report_id"]),
                session_id=int(row["session_id"]),
                role_title=str(row["role_title"]),
                category=str(row["category"]),
                difficulty=str(row["difficulty"]),
                duration_minutes=int(row["duration_minutes"]),
                session_status=str(row["session_status"]),
                started_at=str(row["started_at"]),
                completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
                jd_text=str(row["jd_text"] or ""),
                jd_gap_json=str(row["jd_gap_json"] or "{}"),
                overall_score=float(row["overall_score"]),
                criteria_averages_json=str(row["criteria_averages_json"]),
                summary_text=str(row["summary_text"]),
                strengths_json=str(row["strengths_json"]),
                improvements_json=str(row["improvements_json"]),
                recommended_topics_json=str(row["recommended_topics_json"]),
                next_steps_json=str(row["next_steps_json"]),
                report_created_at=str(row["report_created_at"]),
            )
            for row in rows
        ]

    @staticmethod
    def _to_report(row: object) -> PerformanceReportRecord:
        return PerformanceReportRecord(
            id=int(row["id"]),
            session_id=int(row["session_id"]),
            overall_score=float(row["overall_score"]),
            criteria_averages_json=str(row["criteria_averages_json"]),
            summary_text=str(row["summary_text"]),
            strengths_json=str(row["strengths_json"]),
            improvements_json=str(row["improvements_json"]),
            recommended_topics_json=str(row["recommended_topics_json"]),
            next_steps_json=str(row["next_steps_json"]),
            created_at=str(row["created_at"]),
        )
