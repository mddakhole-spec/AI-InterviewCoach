"""AI Interviewer orchestration, adaptive follow-up logic, and session state management."""

from __future__ import annotations

from dataclasses import dataclass

from config.prompts import (
    INTERVIEWER_SYSTEM_PROMPT,
    AdaptiveTurnDecision,
    GeneratedQuestion,
    build_initial_question_prompt,
    build_next_turn_prompt,
)
from src.ai.fallbacks import generate_fallback_initial_question, generate_fallback_next_turn
from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError
from src.db.models import InterviewSession, InterviewTurn
from src.db.repositories import ResumeRepository, SessionRepository
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService
from src.utils.validators import sanitize_text

DURATION_CORE_QUESTIONS: dict[int, int] = {
    10: 4,
    15: 5,
    25: 7,
}
MAX_FOLLOWUPS_PER_CORE = 1


@dataclass(frozen=True)
class InterviewStartResult:
    """Outcome of creating a new interview session and generating Turn 1."""

    success: bool
    message: str
    session: InterviewSession | None = None
    first_turn: InterviewTurn | None = None
    engine_mode: str = "gemini"  # "gemini" | "fallback"


@dataclass(frozen=True)
class InterviewAdvanceResult:
    """Outcome of submitting an answer and advancing the interview state."""

    success: bool
    message: str
    completed: bool = False
    next_turn: InterviewTurn | None = None
    engine_mode: str = "gemini"
    decision_reason: str = ""


class InterviewerService:
    """Manages interview sessions, adaptive follow-up decisions, and turn persistence."""

    def __init__(
        self,
        session_repo: SessionRepository,
        gemini_client: GeminiClient,
        resume_repo: ResumeRepository | None = None,
    ) -> None:
        self._session_repo = session_repo
        self._gemini = gemini_client
        self._resume_repo = resume_repo

    @staticmethod
    def planned_core_questions(duration_minutes: int) -> int:
        """Map target interview duration to a realistic core question count."""
        return DURATION_CORE_QUESTIONS.get(duration_minutes, 5)

    def start_interview(
        self,
        user_id: int,
        role_title: str,
        category: str,
        difficulty: str,
        duration_minutes: int,
        jd_text: str = "",
        resume_id: int | None = None,
        resume_context: str = "",
        jd_context: str = "",
        jd_gap_json: str = "{}",
        speech_enabled: bool = False,
        camera_enabled: bool = False,
        allow_fallback: bool = False,
    ) -> InterviewStartResult:
        """Generate Question 1, create the SQLite session, and persist Turn 1."""
        clean_role = sanitize_text(role_title, max_length=120)
        if len(clean_role) < 2:
            return InterviewStartResult(False, "Target job role must be at least 2 characters.")

        total_core = self.planned_core_questions(duration_minutes)
        prompt = build_initial_question_prompt(
            role_title=clean_role,
            category=category,
            difficulty=difficulty,
            total_core_questions=total_core,
            resume_context=resume_context,
            jd_context=jd_context,
        )

        engine_mode = "gemini"
        notice = "Session started with Gemini AI."
        try:
            generated = self._gemini.generate_structured(
                system_prompt=INTERVIEWER_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=GeneratedQuestion,
                temperature=0.5,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return InterviewStartResult(False, str(exc))
            generated = generate_fallback_initial_question(
                role_title=clean_role,
                category=category,
                resume_context=resume_context,
                jd_context=jd_context,
            )
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Started using Local Practice Fallback."

        session = self._session_repo.create_session(
            user_id=user_id,
            role_title=clean_role,
            category=category,
            difficulty=difficulty,
            duration_minutes=duration_minutes,
            jd_text=sanitize_text(jd_text, max_length=8000),
            jd_gap_json=jd_gap_json or "{}",
            resume_id=resume_id,
            speech_enabled=speech_enabled,
            camera_enabled=camera_enabled,
        )
        first_turn = self._session_repo.add_turn(
            session_id=session.id,
            turn_number=1,
            question_text=generated.question,
            question_topic=generated.topic,
            is_followup=False,
        )
        return InterviewStartResult(
            success=True,
            message=notice,
            session=session,
            first_turn=first_turn,
            engine_mode=engine_mode,
        )

    def submit_answer_and_advance(
        self,
        session_id: int,
        user_id: int,
        turn_id: int,
        answer_text: str,
        duration_seconds: float = 0.0,
        answer_mode: str = "text",
        speech_metrics_json: str | None = None,
        vision_metrics_json: str | None = None,
        allow_fallback: bool = False,
    ) -> InterviewAdvanceResult:
        """Save the current answer and either ask a follow-up, ask next core question, or complete."""
        session = self._session_repo.get_session(session_id=session_id, user_id=user_id)
        if session is None:
            return InterviewAdvanceResult(False, "Interview session not found.")
        if session.status != "in_progress":
            return InterviewAdvanceResult(False, f"Session is already {session.status}.", completed=True)

        clean_answer = sanitize_text(answer_text, max_length=6000)
        if not clean_answer:
            return InterviewAdvanceResult(False, "Please provide an answer before advancing.")

        turns = self._session_repo.list_session_turns(session_id)
        if not turns or turns[-1].id != turn_id:
            return InterviewAdvanceResult(False, "Turn sequence mismatch; reload the active workspace.")

        self._session_repo.update_turn_answer(
            turn_id=turn_id,
            answer_text=clean_answer,
            answer_mode=answer_mode,
            duration_seconds=max(0.0, duration_seconds),
        )
        if speech_metrics_json is not None or vision_metrics_json is not None:
            self._session_repo.update_turn_media_metrics(
                turn_id=turn_id,
                speech_metrics_json=speech_metrics_json,
                vision_metrics_json=vision_metrics_json,
            )
        updated_turns = self._session_repo.list_session_turns(session_id)

        total_core = self.planned_core_questions(session.duration_minutes)
        core_count = sum(1 for t in updated_turns if not t.is_followup)
        consecutive_followups = self._count_trailing_followups(updated_turns)
        followup_allowed = consecutive_followups < MAX_FOLLOWUPS_PER_CORE

        # End interview cleanly once all core questions (and any final allowed follow-up) are done
        if core_count >= total_core and not followup_allowed:
            self._session_repo.update_session_status(session_id, user_id, "completed")
            return InterviewAdvanceResult(
                success=True,
                message="Interview completed. All planned questions have been answered.",
                completed=True,
            )

        history_payload = [
            {
                "is_followup": t.is_followup,
                "topic": t.question_topic,
                "question": t.question_text,
                "answer": t.answer_text,
            }
            for t in updated_turns
        ]
        resume_context, jd_context = self._load_session_context(session)
        prompt = build_next_turn_prompt(
            role_title=session.role_title,
            category=session.category,
            difficulty=session.difficulty,
            core_questions_asked=core_count,
            total_core_questions=total_core,
            followup_allowed=followup_allowed,
            history_turns=history_payload,
            resume_context=resume_context,
            jd_context=jd_context,
        )

        engine_mode = "gemini"
        notice = "Next question generated by Gemini AI."
        try:
            decision = self._gemini.generate_structured(
                system_prompt=INTERVIEWER_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=AdaptiveTurnDecision,
                temperature=0.5,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return InterviewAdvanceResult(False, str(exc))
            decision = generate_fallback_next_turn(
                role_title=session.role_title,
                category=session.category,
                core_questions_asked=core_count,
                followup_allowed=followup_allowed,
                last_answer=clean_answer,
                last_topic=updated_turns[-1].question_topic,
                resume_context=resume_context,
                jd_context=jd_context,
            )
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Using Local Practice Fallback."

        is_followup = bool(decision.ask_followup and followup_allowed)
        # If AI chose NOT to follow up and all core questions have already been asked, complete session
        if not is_followup and core_count >= total_core:
            self._session_repo.update_session_status(session_id, user_id, "completed")
            return InterviewAdvanceResult(
                success=True,
                message="Interview completed. Thank you for completing all questions.",
                completed=True,
                engine_mode=engine_mode,
                decision_reason=decision.decision_reason,
            )

        next_turn_number = len(updated_turns) + 1
        next_turn = self._session_repo.add_turn(
            session_id=session_id,
            turn_number=next_turn_number,
            question_text=decision.question,
            question_topic=decision.topic,
            is_followup=is_followup,
        )
        return InterviewAdvanceResult(
            success=True,
            message=notice,
            completed=False,
            next_turn=next_turn,
            engine_mode=engine_mode,
            decision_reason=decision.decision_reason,
        )

    def end_interview_early(
        self,
        session_id: int,
        user_id: int,
        current_turn_id: int | None = None,
        draft_answer: str = "",
        duration_seconds: float = 0.0,
        answer_mode: str = "text",
        speech_metrics_json: str | None = None,
        vision_metrics_json: str | None = None,
    ) -> InterviewSession | None:
        """Save any non-empty draft answer and close the active interview session."""
        session = self._session_repo.get_session(session_id=session_id, user_id=user_id)
        if session is None:
            return None

        clean_draft = sanitize_text(draft_answer, max_length=6000)
        if current_turn_id is not None and clean_draft:
            self._session_repo.update_turn_answer(
                turn_id=current_turn_id,
                answer_text=clean_draft,
                answer_mode=answer_mode,
                duration_seconds=max(0.0, duration_seconds),
            )
            if speech_metrics_json is not None or vision_metrics_json is not None:
                self._session_repo.update_turn_media_metrics(
                    turn_id=current_turn_id,
                    speech_metrics_json=speech_metrics_json,
                    vision_metrics_json=vision_metrics_json,
                )

        turns = self._session_repo.list_session_turns(session_id)
        answered_count = sum(1 for t in turns if t.answer_text.strip())
        final_status = "completed" if answered_count > 0 else "abandoned"
        self._session_repo.update_session_status(session_id, user_id, final_status)
        return self._session_repo.get_session(session_id=session_id, user_id=user_id)

    @staticmethod
    def _count_trailing_followups(turns: list[InterviewTurn]) -> int:
        count = 0
        for turn in reversed(turns):
            if turn.is_followup:
                count += 1
            else:
                break
        return count

    def _load_session_context(self, session: InterviewSession) -> tuple[str, str]:
        """Reconstruct factual resume & JD gap context for multi-turn prompts."""
        resume_profile = None
        if session.resume_id is not None and self._resume_repo is not None:
            record = self._resume_repo.get_resume(session.resume_id, session.user_id)
            if record is not None:
                resume_profile = ResumeService.parse_profile_json(record.parsed_profile_json)

        gap_analysis = JDService.parse_gap_json(session.jd_gap_json)
        resume_ctx, jd_ctx = JDService.format_personalisation_context(
            resume_profile=resume_profile,
            jd_profile=None,
            gap_analysis=gap_analysis,
        )
        if not jd_ctx and session.jd_text.strip():
            jd_ctx = f"Job Description Excerpt:\n{session.jd_text.strip()[:1200]}"
        return resume_ctx, jd_ctx
