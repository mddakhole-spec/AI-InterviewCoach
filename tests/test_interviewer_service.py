"""Tests for Phase 2 InterviewerService state machine, adaptive follow-ups, and persistence."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from config.prompts import (
    CATEGORY_GUIDANCE,
    AdaptiveTurnDecision,
    GeneratedQuestion,
    build_initial_question_prompt,
    build_next_turn_prompt,
)
from src.ai.gemini_client import GeminiConfigurationError
from src.db.connection import init_db
from src.db.repositories import SessionRepository, UserRepository
from src.services.auth_service import AuthService
from src.services.interviewer_service import InterviewerService


def _setup_repos(tmp_path: Path):
    db_path = tmp_path / "interviewer_test.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    user = AuthService(user_repo).register_user(
        "candidate@college.edu", "Candidate Student", "PassWord123"
    ).user
    assert user is not None
    return user, session_repo


def test_interviewer_flow_with_adaptive_followup_and_completion(tmp_path: Path) -> None:
    user, session_repo = _setup_repos(tmp_path)

    mock_gemini = MagicMock()
    # 10-minute session -> 4 core questions; sequence:
    # Q1 (core) -> Q2 (adaptive followup) -> Q3 (core 2) -> Q4 (core 3) -> Q5 (core 4) -> complete!
    mock_gemini.generate_structured.side_effect = [
        GeneratedQuestion(
            topic="PYTHON FUNDAMENTALS",
            question="Explain list comprehension.",
            rationale="Core syntax check.",
        ),
        AdaptiveTurnDecision(
            ask_followup=True,
            topic="PYTHON FUNDAMENTALS — MEMORY",
            question="When would you use a generator expression instead?",
            decision_reason="Candidate gave a brief definition without discussing memory.",
        ),
        # Even if AI tries ask_followup=True again, service MUST block consecutive follow-ups
        AdaptiveTurnDecision(
            ask_followup=True,
            topic="DATA STRUCTURES",
            question="How does a Python set check membership in O(1) average time?",
            decision_reason="Move to next core topic.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="DEBUGGING",
            question="How do you debug a KeyError in an API handler?",
            decision_reason="Assess practical debugging.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="TESTING",
            question="Why write unit tests with mocked dependencies?",
            decision_reason="Final core question.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="WRAP UP",
            question="Extra question that should not be asked after core budget completes.",
            decision_reason="Done.",
        ),
    ]

    service = InterviewerService(session_repo=session_repo, gemini_client=mock_gemini)

    start_res = service.start_interview(
        user_id=user.id,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
    )
    assert start_res.success is True
    assert start_res.session is not None
    assert start_res.first_turn is not None
    assert start_res.engine_mode == "gemini"
    session_id = start_res.session.id

    # Turn 1 -> adaptive follow-up
    adv1 = service.submit_answer_and_advance(
        session_id=session_id,
        user_id=user.id,
        turn_id=start_res.first_turn.id,
        answer_text="It is a concise way to build lists.",
        duration_seconds=12.5,
    )
    assert adv1.success is True and not adv1.completed
    assert adv1.next_turn is not None and adv1.next_turn.is_followup is True

    # Turn 2 (follow-up answered) -> service enforces followup_allowed=False -> forces core=True
    adv2 = service.submit_answer_and_advance(
        session_id=session_id,
        user_id=user.id,
        turn_id=adv1.next_turn.id,
        answer_text="For large data streams so items are yielded lazily.",
        duration_seconds=15.0,
    )
    assert adv2.success is True and not adv2.completed
    assert adv2.next_turn is not None and adv2.next_turn.is_followup is False

    # Core 2 -> Core 3
    adv3 = service.submit_answer_and_advance(
        session_id=session_id,
        user_id=user.id,
        turn_id=adv2.next_turn.id,
        answer_text="Sets compute a hash of the element and probe a hash table.",
    )
    assert adv3.success is True and not adv3.completed and adv3.next_turn is not None

    # Core 3 -> Core 4
    adv4 = service.submit_answer_and_advance(
        session_id=session_id,
        user_id=user.id,
        turn_id=adv3.next_turn.id,
        answer_text="Check payload keys with .get() and log missing fields cleanly.",
    )
    assert adv4.success is True and not adv4.completed and adv4.next_turn is not None

    # Core 4 answered -> session completes
    adv5 = service.submit_answer_and_advance(
        session_id=session_id,
        user_id=user.id,
        turn_id=adv4.next_turn.id,
        answer_text="Mocking isolates logic so tests do not hit live networks.",
    )
    assert adv5.success is True and adv5.completed is True

    final_session = session_repo.get_session(session_id, user.id)
    assert final_session is not None and final_session.status == "completed"
    turns = session_repo.list_session_turns(session_id)
    assert len(turns) == 5  # 4 core + 1 adaptive follow-up


def test_interviewer_requires_fallback_flag_and_supports_offline_fallback(tmp_path: Path) -> None:
    user, session_repo = _setup_repos(tmp_path)
    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = GeminiConfigurationError("Missing API key")

    service = InterviewerService(session_repo=session_repo, gemini_client=mock_gemini)

    # Without fallback enabled -> fails cleanly with error message
    fail_res = service.start_interview(
        user_id=user.id,
        role_title="Software Intern",
        category="Behavioural",
        difficulty="Internship",
        duration_minutes=15,
        allow_fallback=False,
    )
    assert fail_res.success is False
    assert "missing api key" in fail_res.message.lower()

    # With fallback enabled -> starts clearly labelled fallback session
    ok_res = service.start_interview(
        user_id=user.id,
        role_title="Software Intern",
        category="Mixed (Technical + HR)",
        difficulty="Internship",
        duration_minutes=15,
        allow_fallback=True,
    )
    assert ok_res.success is True
    assert ok_res.engine_mode == "fallback"
    assert ok_res.first_turn is not None
    assert "[LOCAL FALLBACK]" in ok_res.first_turn.question_topic

    # Brief answer triggers fallback follow-up
    adv_res = service.submit_answer_and_advance(
        session_id=ok_res.session.id,
        user_id=user.id,
        turn_id=ok_res.first_turn.id,
        answer_text="I worked on Python.",
        allow_fallback=True,
    )
    assert adv_res.success is True
    assert adv_res.engine_mode == "fallback"
    assert adv_res.next_turn is not None and adv_res.next_turn.is_followup is True

    # End interview early preserves answered turns
    closed = service.end_interview_early(
        session_id=ok_res.session.id,
        user_id=user.id,
        current_turn_id=adv_res.next_turn.id,
        draft_answer="Here is a detailed follow-up example from my project.",
    )
    assert closed is not None and closed.status == "completed"


@pytest.mark.parametrize(
    "category",
    ["Technical", "HR", "Behavioural", "Mixed (Technical + HR)"],
)
def test_categories_technical_hr_behavioural_and_mixed(tmp_path: Path, category: str) -> None:
    user, session_repo = _setup_repos(tmp_path)
    init_prompt = build_initial_question_prompt(
        role_title="Graduate Trainee",
        category=category,
        difficulty="Fresher / Entry Level",
        total_core_questions=4,
    )
    assert CATEGORY_GUIDANCE[category] in init_prompt

    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = [
        GeneratedQuestion(
            topic=f"{category.upper()} CORE",
            question=f"Sample {category} opening question?",
            rationale="Category verification.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic=f"{category.upper()} NEXT",
            question=f"Sample {category} second question?",
            decision_reason="Advance after solid opening answer.",
        ),
    ]
    service = InterviewerService(session_repo=session_repo, gemini_client=mock_gemini)

    start_res = service.start_interview(
        user_id=user.id,
        role_title="Graduate Trainee",
        category=category,
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
    )
    assert start_res.success is True
    assert start_res.session is not None and start_res.session.category == category
    assert start_res.first_turn is not None

    # Empty answer should be rejected safely
    empty_res = service.submit_answer_and_advance(
        session_id=start_res.session.id,
        user_id=user.id,
        turn_id=start_res.first_turn.id,
        answer_text="   ",
    )
    assert empty_res.success is False
    assert "provide an answer" in empty_res.message.lower()

    # Valid answer advances to Turn 2
    next_res = service.submit_answer_and_advance(
        session_id=start_res.session.id,
        user_id=user.id,
        turn_id=start_res.first_turn.id,
        answer_text="I structured my project into modular layers with clear unit tests.",
        duration_seconds=22.4,
    )
    assert next_res.success is True
    assert next_res.next_turn is not None and next_res.next_turn.turn_number == 2

    saved_turns = session_repo.list_session_turns(start_res.session.id)
    assert saved_turns[0].answer_text == "I structured my project into modular layers with clear unit tests."
    assert saved_turns[0].duration_seconds == 22.4
    next_prompt = build_next_turn_prompt(
        role_title="Graduate Trainee",
        category=category,
        difficulty="Fresher / Entry Level",
        core_questions_asked=1,
        total_core_questions=4,
        followup_allowed=True,
        history_turns=[{"is_followup": False, "topic": "T", "question": "Q", "answer": "A"}],
    )
    assert CATEGORY_GUIDANCE[category] in next_prompt
