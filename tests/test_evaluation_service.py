"""Comprehensive tests for Phase 4 EvaluationService, rubric fairness, context, and fallback."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from config.prompts import (
    EVALUATION_SYSTEM_PROMPT,
    RUBRIC_CRITERIA,
    AdaptiveTurnDecision,
    CriterionScore,
    GeneratedQuestion,
    TurnEvaluationSchema,
)
from src.ai.fallbacks import fallback_evaluate_turn
from src.ai.gemini_client import GeminiAPIError, GeminiConfigurationError
from src.db.connection import init_db
from src.db.repositories import (
    ReportRepository,
    ResumeRepository,
    SessionRepository,
    UserRepository,
)
from src.services.auth_service import AuthService
from src.services.evaluation_service import EvaluationService
from src.services.interviewer_service import InterviewerService


def _create_completed_session(tmp_path: Path, jd_text: str = ""):
    db_path = tmp_path / "eval_test.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    report_repo = ReportRepository(db_path)
    resume_repo = ResumeRepository(db_path)

    user = AuthService(user_repo).register_user(
        "eval@college.edu", "Eval Student", "PassWord123"
    ).user
    assert user is not None

    mock_interviewer_ai = MagicMock()
    mock_interviewer_ai.generate_structured.side_effect = [
        GeneratedQuestion(
            topic="PYTHON BASICS",
            question="Explain the difference between a list and a tuple.",
            rationale="Core data structure check.",
        ),
        AdaptiveTurnDecision(
            ask_followup=True,
            topic="PYTHON BASICS — FOLLOW-UP",
            question="Your previous answer was brief. Can you expand with a concrete example, reasoning, or trade-off from your coursework or projects?",
            decision_reason="Probe practical example.",
        ),
    ]

    interviewer = InterviewerService(
        session_repo=session_repo,
        gemini_client=mock_interviewer_ai,
        resume_repo=resume_repo,
    )
    start_res = interviewer.start_interview(
        user_id=user.id,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
        jd_text=jd_text,
    )
    assert start_res.session is not None and start_res.first_turn is not None

    adv1 = interviewer.submit_answer_and_advance(
        session_id=start_res.session.id,
        user_id=user.id,
        turn_id=start_res.first_turn.id,
        answer_text="Lists are mutable, whereas tuples are immutable.",
    )
    assert adv1.next_turn is not None

    closed = interviewer.end_interview_early(
        session_id=start_res.session.id,
        user_id=user.id,
        current_turn_id=adv1.next_turn.id,
        draft_answer="I don't have any projects.",
    )
    assert closed is not None and closed.status == "completed"
    return user, closed, session_repo, report_repo, resume_repo


def _make_schema(scores: list[float], suffix: str = "") -> TurnEvaluationSchema:
    return TurnEvaluationSchema(
        criteria=[
            CriterionScore(
                criterion=name,
                score=val,
                justification=f"{name} justified{suffix}.",
            )
            for name, val in zip(RUBRIC_CRITERIA, scores)
        ],
        strengths=f"Clear explanation{suffix}.",
        improvements=f"Add one concrete project edge case{suffix}.",
        example_structure="1. Definition -> 2. Trade-off -> 3. Grounded Example",
        scoring_rationale=f"Appropriate for Fresher level{suffix}.",
    )


def test_evaluate_session_with_mocked_gemini_context_and_reuse(tmp_path: Path) -> None:
    jd = "Required: Python, SQL, FastAPI, unit testing."
    user, session, session_repo, report_repo, resume_repo = _create_completed_session(tmp_path, jd_text=jd)

    # Verify prompt rules cover answer distinctions, anti-fabrication, and follow-up fairness
    lower_sys = EVALUATION_SYSTEM_PROMPT.lower()
    assert "never fabricate" in lower_sys
    assert "do not automatically penalize short or concise" in lower_sys or "do not penalize merely for brevity" in lower_sys
    assert "<conversation_context>" in EVALUATION_SYSTEM_PROMPT
    assert "<jd_context>" in EVALUATION_SYSTEM_PROMPT

    mock_gemini = MagicMock()
    eval_1 = _make_schema([4.5, 4.5, 4.0, 4.0, 4.5, 4.5], suffix=" #1")  # mean = 4.33
    eval_2 = _make_schema([2.0, 3.5, 1.5, 1.2, 1.2, 3.5], suffix=" #2")  # mean = 2.15
    eval_re = _make_schema([5.0, 5.0, 5.0, 5.0, 5.0, 5.0], suffix=" #re")
    mock_gemini.generate_structured.side_effect = [eval_1, eval_2, eval_re, eval_re]

    service = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=mock_gemini,
        resume_repo=resume_repo,
    )

    first_run = service.evaluate_session(session_id=session.id, user_id=user.id)
    assert first_run.success is True
    assert first_run.newly_evaluated_count == 2
    assert first_run.reused_count == 0
    assert first_run.engine_modes_used == ("gemini",)
    assert first_run.overall_score == 3.24  # exact arithmetic mean of criteria averages
    assert mock_gemini.generate_structured.call_count == 2

    # Verify follow-up turn prompt received JD context AND prior conversation context
    followup_prompt = mock_gemini.generate_structured.call_args_list[1].kwargs["user_prompt"]
    assert "<jd_context>" in followup_prompt and "FastAPI" in followup_prompt
    assert "<conversation_context>" in followup_prompt
    assert "Lists are mutable, whereas tuples are immutable." in followup_prompt

    # Reuse without extra API calls
    second_run = service.evaluate_session(session_id=session.id, user_id=user.id, force_reevaluate=False)
    assert second_run.success is True
    assert second_run.newly_evaluated_count == 0
    assert second_run.reused_count == 2
    assert mock_gemini.generate_structured.call_count == 2

    # Explicit re-evaluation updates persisted scores
    reeval_run = service.evaluate_session(session_id=session.id, user_id=user.id, force_reevaluate=True)
    assert reeval_run.success is True
    assert reeval_run.newly_evaluated_count == 2
    assert reeval_run.overall_score == 5.0
    assert mock_gemini.generate_structured.call_count == 4

    report = report_repo.get_by_session(session.id)
    assert report is not None and report.overall_score == 5.0
    turns = session_repo.list_session_turns(session.id)
    assert all(EvaluationService.parse_turn_evaluation(t.evaluation_json) is not None for t in turns)


def test_fallback_distinguishes_all_answer_types_fairly() -> None:
    def _score_map(schema: TurnEvaluationSchema) -> dict[str, float]:
        return {c.criterion: c.score for c in schema.criteria}

    # 1. Short but technically correct answer (NOT penalized for brevity)
    short_ok = fallback_evaluate_turn(
        category="Technical",
        question_text="Explain the difference between a Python list and a tuple.",
        answer_text="Lists are mutable, whereas tuples are immutable.",
        question_topic="PYTHON BASICS",
    )
    s_short = _score_map(short_ok)
    assert s_short["Relevance"] >= 4.0
    assert s_short["Clarity"] >= 4.0
    assert s_short["Technical Understanding"] >= 4.0

    # 2. Explicit "I don't know." & "I really have no idea." -> low scores, honest feedback
    for phrase in ("I don't know.", "I really have no idea.", "I haven't studied this topic."):
        idk = fallback_evaluate_turn(
            category="Technical",
            question_text="Describe how you would systematically isolate a bug in a function that passes small test inputs but fails on edge cases.",
            answer_text=phrase,
            question_topic="DEBUGGING",
        )
        s_idk = _score_map(idk)
        assert s_idk["Relevance"] <= 1.5
        assert s_idk["Completeness"] <= 1.5
        assert s_idk["Technical Understanding"] <= 1.5
        assert "not address" in idk.scoring_rationale.lower() or "without addressing" in idk.scoring_rationale.lower()

    # 3. Honest admission of lacking practical experience ("I don't have any projects.")
    no_proj = fallback_evaluate_turn(
        category="Technical",
        question_text="Your previous answer was brief. Can you expand with a concrete example, reasoning, or trade-off from your coursework or projects?",
        answer_text="I don't have any projects.",
        question_topic="PROJECT WALKTHROUGH",
        is_followup=True,
        conversation_context="Turn #1 Q: Explain lists. A: Lists are mutable.",
    )
    s_noproj = _score_map(no_proj)
    assert s_noproj["Completeness"] <= 1.5
    assert s_noproj["Technical Understanding"] <= 1.5
    assert s_noproj["Communication Quality"] >= 3.0  # honest communication kept separate
    assert "never fabricate" in no_proj.improvements.lower()

    # 4. Incorrect technical claim WITH clear communication ("Python tuples are mutable.")
    wrong_tech = fallback_evaluate_turn(
        category="Technical",
        question_text="Explain the difference between a list and a tuple in Python.",
        answer_text="Python tuples are mutable.",
        question_topic="PYTHON BASICS",
    )
    s_wrong = _score_map(wrong_tech)
    assert s_wrong["Technical Understanding"] <= 1.5
    assert s_wrong["Clarity"] >= 3.5  # clear sentence despite wrong technical fact
    assert s_wrong["Communication Quality"] >= 3.5
    assert "immutable" in wrong_tech.improvements.lower()

    # 5. Incomplete / partial answer (answers 1 of 2 parts of a question accurately)
    partial = fallback_evaluate_turn(
        category="Technical",
        question_text="Explain the difference between a Python list and a tuple. When would you choose one over the other?",
        answer_text="Lists are mutable, whereas tuples are immutable.",
        question_topic="DATA STRUCTURES",
    )
    s_partial = _score_map(partial)
    assert s_partial["Technical Understanding"] >= 4.0
    assert s_partial["Completeness"] < s_short["Completeness"]  # partial credit for missing 2nd part

    # 6. Irrelevant answer & lengthy low-substance answer
    irrel = fallback_evaluate_turn(
        category="Technical",
        question_text="How would you debug a KeyError in an API handler?",
        answer_text="I enjoy playing cricket and watching movies on weekends.",
        question_topic="DEBUGGING",
    )
    s_irrel = _score_map(irrel)
    assert s_irrel["Relevance"] <= 1.5
    assert s_irrel["Technical Understanding"] <= 1.5

    lengthy_filler = fallback_evaluate_turn(
        category="Technical",
        question_text="How would you debug a KeyError in an API handler?",
        answer_text=(
            "Well basically in general when we work on things we always try our very best to make sure "
            "everything goes smoothly and everyone on the team collaborates nicely every single day to get great outcomes."
        ),
        question_topic="DEBUGGING",
    )
    s_filler = _score_map(lengthy_filler)
    assert s_filler["Relevance"] <= 2.0
    assert s_filler["Completeness"] <= 2.0

    # 7. Detailed & technically correct answer
    detailed = fallback_evaluate_turn(
        category="Technical",
        question_text="Explain the difference between a Python list and a tuple. When would you choose one over the other?",
        answer_text=(
            "Lists are mutable sequences whereas tuples are immutable. Because tuples are immutable and can contain "
            "hashable items, I use tuples in my project for fixed database config pairs and lists when items change."
        ),
        question_topic="DATA STRUCTURES",
    )
    s_detailed = _score_map(detailed)
    assert all(val >= 4.0 for val in s_detailed.values())

    # 8. Unverified technical claim (neither known misconception nor verified concept):
    # MUST NOT assume correctness or award misleadingly high technical scores
    unverified = fallback_evaluate_turn(
        category="Technical",
        question_text="Explain how database connection pooling improves backend latency.",
        answer_text="Connection pooling uses a database query cache so SQL executes faster.",
        question_topic="DATABASES",
    )
    s_unverified = _score_map(unverified)
    assert s_unverified["Technical Understanding"] <= 3.0
    assert "cannot verify technical accuracy" in unverified.criteria[4].justification.lower()


def test_evaluation_error_handling_and_followup_no_inflation_in_fallback(tmp_path: Path) -> None:
    user, session, session_repo, report_repo, resume_repo = _create_completed_session(tmp_path)

    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = GeminiConfigurationError("Missing API key")

    service = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=mock_gemini,
        resume_repo=resume_repo,
    )

    fail_res = service.evaluate_session(session_id=session.id, user_id=user.id, allow_fallback=False)
    assert fail_res.success is False
    assert "missing api key" in fail_res.message.lower()

    ok_res = service.evaluate_session(session_id=session.id, user_id=user.id, allow_fallback=True)
    assert ok_res.success is True
    assert ok_res.engine_modes_used == ("fallback",)
    turns = session_repo.list_session_turns(session.id)
    t1_eval = EvaluationService.parse_turn_evaluation(turns[0].evaluation_json)
    t2_eval = EvaluationService.parse_turn_evaluation(turns[1].evaluation_json)
    assert t1_eval is not None and t2_eval is not None
    # Strong Turn 1 answer must NOT inflate weak Turn 2 ("I don't have any projects.")
    assert t1_eval.overall_turn_score >= 4.0
    assert t2_eval.overall_turn_score <= 2.3
    assert t2_eval.criteria_scores["Technical Understanding"] <= 1.5

    # Verify API failure is bypassed cleanly when already evaluated turns are reused
    api_err_mock = MagicMock()
    api_err_mock.generate_structured.side_effect = GeminiAPIError("429 rate limit")
    reused = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=api_err_mock,
    ).evaluate_session(session_id=session.id, user_id=user.id, allow_fallback=False)
    assert reused.success is True and reused.reused_count == 2
