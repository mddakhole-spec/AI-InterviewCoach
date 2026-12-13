"""Integration tests for SQLite schema, repositories, and cascade deletions."""

from __future__ import annotations

from pathlib import Path

from src.db.connection import get_connection, init_db
from src.db.repositories import SessionRepository, UserRepository


def test_init_db_and_user_crud_cascade(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)

    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)

    user = user_repo.create_user("test@college.edu", "Test Student", "hashed_pw")
    assert user.id > 0
    assert user.email == "test@college.edu"

    # Insert a session and turn directly to verify cascade deletion
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO interview_sessions (user_id, role_title, category, difficulty, duration_minutes, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user.id, "Python Intern", "Technical", "Fresher", 15, "completed"),
        )
        session_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO interview_turns (session_id, turn_number, question_text, answer_text)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, 1, "What is a dict?", "A hash map."),
        )

    sessions = session_repo.list_user_sessions(user.id)
    assert len(sessions) == 1
    assert sessions[0].role_title == "Python Intern"

    # Deleting user data clears sessions and cascades to turns
    user_repo.delete_user_data(user.id)
    assert session_repo.list_user_sessions(user.id) == []
    with get_connection(db_path) as conn:
        turn_count = conn.execute("SELECT COUNT(*) FROM interview_turns").fetchone()[0]
    assert turn_count == 0

    # Deleting user account removes user record
    user_repo.delete_user_account(user.id)
    assert user_repo.get_by_id(user.id) is None
