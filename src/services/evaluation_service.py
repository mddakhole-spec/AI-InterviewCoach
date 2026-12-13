"""AI Answer Evaluation engine with explainable 6-criteria rubric scoring and SQLite persistence."""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import BaseModel, Field

from config.prompts import (
    EVALUATION_SYSTEM_PROMPT,
    RUBRIC_CRITERIA,
    TurnEvaluationSchema,
    build_turn_evaluation_prompt,
)
from src.ai.fallbacks import fallback_evaluate_turn
from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError
from src.db.models import InterviewSession, InterviewTurn, PerformanceReportRecord
from src.db.repositories import ReportRepository, ResumeRepository, SessionRepository
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService


class PersistedTurnEvaluation(BaseModel):
    """Normalized, persisted per-turn evaluation stored in interview_turns.evaluation_json."""

    engine_mode: str = Field(description="'gemini' or 'fallback'")
    overall_turn_score: float = Field(ge=1.0, le=5.0)
    criteria_scores: dict[str, float]
    criteria_justifications: dict[str, str]
    strengths: str
    improvements: str
    example_structure: str
    scoring_rationale: str


@dataclass(frozen=True)
class SessionEvaluationResult:
    """Result of evaluating all answered turns in an interview session."""

    success: bool
    message: str
    newly_evaluated_count: int = 0
    reused_count: int = 0
    overall_score: float = 0.0
    criteria_averages: dict[str, float] | None = None
    turn_evaluations: dict[int, PersistedTurnEvaluation] | None = None
    report_record: PerformanceReportRecord | None = None
    engine_modes_used: tuple[str, ...] = ()


class EvaluationService:
    """Evaluates interview responses per question and aggregates explainable session scores."""

    def __init__(
        self,
        session_repo: SessionRepository,
        report_repo: ReportRepository,
        gemini_client: GeminiClient,
        resume_repo: ResumeRepository | None = None,
    ) -> None:
        self._session_repo = session_repo
        self._report_repo = report_repo
        self._gemini = gemini_client
        self._resume_repo = resume_repo

    @staticmethod
    def parse_turn_evaluation(evaluation_json: str) -> PersistedTurnEvaluation | None:
        """Safely deserialize a saved PersistedTurnEvaluation JSON string."""
        if not evaluation_json or evaluation_json.strip() in {"", "{}"}:
            return None
        try:
            return PersistedTurnEvaluation.model_validate_json(evaluation_json)
        except Exception:
            return None

    @staticmethod
    def compute_arithmetic_mean(values: list[float]) -> float:
        """Compute deterministic arithmetic mean rounded to 2 decimal places."""
        if not values:
            return 0.0
        return round(sum(values) / len(values), 2)

    def evaluate_turn(
        self,
        session: InterviewSession,
        turn: InterviewTurn,
        resume_context: str = "",
        jd_context: str = "",
        conversation_context: str = "",
        allow_fallback: bool = False,
    ) -> tuple[bool, str, PersistedTurnEvaluation | None]:
        """Evaluate a single answered turn via Gemini or fallback and persist evaluation_json."""
        if not turn.answer_text.strip():
            return False, f"Turn #{turn.turn_number} has no recorded answer to evaluate.", None

        prompt = build_turn_evaluation_prompt(
            role_title=session.role_title,
            category=session.category,
            difficulty=session.difficulty,
            question_topic=turn.question_topic,
            question_text=turn.question_text,
            answer_text=turn.answer_text,
            is_followup=turn.is_followup,
            resume_context=resume_context,
            jd_context=jd_context,
            conversation_context=conversation_context,
        )

        engine_mode = "gemini"
        notice = "Evaluated with Gemini AI."
        try:
            raw_eval = self._gemini.generate_structured(
                system_prompt=EVALUATION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=TurnEvaluationSchema,
                temperature=0.2,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return False, str(exc), None
            raw_eval = fallback_evaluate_turn(
                category=session.category,
                question_text=turn.question_text,
                answer_text=turn.answer_text,
                question_topic=turn.question_topic,
                is_followup=turn.is_followup,
                conversation_context=conversation_context,
            )
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Used Local Fallback Heuristic Evaluation."

        persisted = self._normalize_evaluation(raw_eval, engine_mode=engine_mode)
        self._session_repo.update_turn_evaluation(turn.id, persisted.model_dump_json())
        return True, notice, persisted

    def evaluate_session(
        self,
        session_id: int,
        user_id: int,
        allow_fallback: bool = False,
        force_reevaluate: bool = False,
    ) -> SessionEvaluationResult:
        """Evaluate answered turns in a session, reusing prior results unless forced."""
        session = self._session_repo.get_session(session_id=session_id, user_id=user_id)
        if session is None:
            return SessionEvaluationResult(False, "Interview session not found.")

        turns = self._session_repo.list_session_turns(session_id)
        answered_turns = [t for t in turns if t.answer_text.strip()]
        if not answered_turns:
            return SessionEvaluationResult(
                False,
                "This session has no answered questions yet. Record at least one answer before evaluating.",
            )

        resume_context, jd_context = self._load_session_context(session)
        turn_evals: dict[int, PersistedTurnEvaluation] = {}
        newly_evaluated = 0
        reused = 0
        modes: list[str] = []

        for idx, turn in enumerate(answered_turns):
            existing = None if force_reevaluate else self.parse_turn_evaluation(turn.evaluation_json)
            if existing is not None:
                turn_evals[turn.id] = existing
                reused += 1
                modes.append(existing.engine_mode)
                continue

            conv_context = self._format_prior_conversation_context(answered_turns[:idx]) if idx > 0 else ""
            ok, msg, persisted = self.evaluate_turn(
                session=session,
                turn=turn,
                resume_context=resume_context,
                jd_context=jd_context,
                conversation_context=conv_context,
                allow_fallback=allow_fallback,
            )
            if not ok or persisted is None:
                return SessionEvaluationResult(
                    False,
                    f"Evaluation stopped at Turn #{turn.turn_number}: {msg}",
                    newly_evaluated_count=newly_evaluated,
                    reused_count=reused,
                    turn_evaluations=turn_evals,
                )
            turn_evals[turn.id] = persisted
            newly_evaluated += 1
            modes.append(persisted.engine_mode)

        criteria_averages = self._aggregate_criteria_averages(list(turn_evals.values()))
        overall_score = self.compute_arithmetic_mean(list(criteria_averages.values()))
        report = self._save_session_report(
            session=session,
            turn_evals=list(turn_evals.values()),
            criteria_averages=criteria_averages,
            overall_score=overall_score,
            modes_used=tuple(dict.fromkeys(modes)),
            evaluated_turns=answered_turns,
            turn_eval_map=turn_evals,
        )

        if newly_evaluated == 0 and reused > 0:
            status_msg = f"Loaded {reused} existing evaluated answer(s) without extra API calls."
        elif "fallback" in modes and "gemini" not in modes:
            status_msg = (
                f"Evaluated {newly_evaluated} answer(s) using LOCAL FALLBACK EVALUATION "
                "(heuristic checks only; configure GEMINI_API_KEY in .env for semantic AI evaluation)."
            )
        else:
            status_msg = (
                f"Evaluated {newly_evaluated} answer(s)"
                + (f" and reused {reused} existing evaluation(s)." if reused else ".")
            )

        return SessionEvaluationResult(
            success=True,
            message=status_msg,
            newly_evaluated_count=newly_evaluated,
            reused_count=reused,
            overall_score=overall_score,
            criteria_averages=criteria_averages,
            turn_evaluations=turn_evals,
            report_record=report,
            engine_modes_used=tuple(dict.fromkeys(modes)),
        )

    def _normalize_evaluation(
        self,
        raw: TurnEvaluationSchema,
        engine_mode: str,
    ) -> PersistedTurnEvaluation:
        """Clamp scores to 1.0–5.0, ensure all 6 rubric keys, and compute exact mean."""
        by_lower = {item.criterion.strip().lower(): item for item in raw.criteria}
        scores: dict[str, float] = {}
        justifications: dict[str, str] = {}

        for criterion in RUBRIC_CRITERIA:
            matched = by_lower.get(criterion.lower())
            if matched is None:
                # Fallback fuzzy match if model slightly altered casing/spacing
                for key_lower, candidate in by_lower.items():
                    if criterion.lower() in key_lower or key_lower in criterion.lower():
                        matched = candidate
                        break
            if matched is not None:
                clamped = round(min(5.0, max(1.0, float(matched.score))), 2)
                scores[criterion] = clamped
                justifications[criterion] = matched.justification.strip() or "Evaluated against rubric."
            else:
                scores[criterion] = 3.0
                justifications[criterion] = "Default midpoint assigned because criterion was omitted."

        overall_turn = self.compute_arithmetic_mean(list(scores.values()))
        return PersistedTurnEvaluation(
            engine_mode=engine_mode,
            overall_turn_score=overall_turn,
            criteria_scores=scores,
            criteria_justifications=justifications,
            strengths=raw.strengths.strip(),
            improvements=raw.improvements.strip(),
            example_structure=raw.example_structure.strip(),
            scoring_rationale=raw.scoring_rationale.strip(),
        )

    @classmethod
    def _aggregate_criteria_averages(
        cls,
        evaluations: list[PersistedTurnEvaluation],
    ) -> dict[str, float]:
        averages: dict[str, float] = {}
        for criterion in RUBRIC_CRITERIA:
            vals = [ev.criteria_scores[criterion] for ev in evaluations if criterion in ev.criteria_scores]
            averages[criterion] = cls.compute_arithmetic_mean(vals)
        return averages

    def _save_session_report(
        self,
        session: InterviewSession,
        turn_evals: list[PersistedTurnEvaluation],
        criteria_averages: dict[str, float],
        overall_score: float,
        modes_used: tuple[str, ...],
        evaluated_turns: list[InterviewTurn] | None = None,
        turn_eval_map: dict[int, PersistedTurnEvaluation] | None = None,
    ) -> PerformanceReportRecord:
        if evaluated_turns and turn_eval_map:
            paired = [
                (turn, turn_eval_map[turn.id])
                for turn in evaluated_turns
                if turn.id in turn_eval_map
            ]
            # Prioritize strongest turns for strengths and lowest-scoring turns for targeted improvements.
            by_strongest = sorted(paired, key=lambda pair: (-pair[1].overall_turn_score, pair[0].turn_number))
            by_weakest = sorted(paired, key=lambda pair: (pair[1].overall_turn_score, pair[0].turn_number))
            strengths = list(
                dict.fromkeys(
                    ev.strengths for _, ev in by_strongest if ev.strengths
                )
            )[:4]
            improvements = list(
                dict.fromkeys(
                    f"Turn #{turn.turn_number:02d} ({turn.question_topic}): {ev.improvements}"
                    for turn, ev in by_weakest
                    if ev.improvements
                )
            )[:4]
        else:
            paired = []
            strengths = list(dict.fromkeys(ev.strengths for ev in turn_evals if ev.strengths))[:4]
            improvements = list(dict.fromkeys(ev.improvements for ev in turn_evals if ev.improvements))[:4]

        sorted_criteria = sorted(criteria_averages.items(), key=lambda kv: kv[1])
        revision_items = [f"Strengthen {name} (current mean {val:.1f}/5.0)" for name, val in sorted_criteria[:2]]

        if paired:
            weak_topics = [
                f"Revise {turn.question_topic} fundamentals (Turn #{turn.turn_number:02d}: {ev.overall_turn_score:.2f}/5.0)"
                for turn, ev in sorted(paired, key=lambda p: (p[1].overall_turn_score, p[0].turn_number))
                if ev.overall_turn_score < 3.5 and turn.question_topic.strip()
            ]
            revision_items.extend(weak_topics[:2])

        gap_analysis = JDService.parse_gap_json(session.jd_gap_json)
        if gap_analysis is not None and gap_analysis.recommended_focus_topics:
            revision_items.extend(gap_analysis.recommended_focus_topics[:2])
        recommended_topics = list(dict.fromkeys(revision_items))[:5]

        next_steps = [
            f"Re-practice your lowest-scoring criterion ({sorted_criteria[0][0]}: {sorted_criteria[0][1]:.2f}/5.0) using structured outlines.",
            "Review each weak answer's suggested structure above and rehearse an updated technical explanation.",
        ]
        if len(sorted_criteria) > 1:
            next_steps.append(
                f"Reinforce secondary focus area ({sorted_criteria[1][0]}: {sorted_criteria[1][1]:.2f}/5.0) with concrete examples."
            )

        mode_label = (
            "LOCAL FALLBACK EVALUATION (heuristic checks only)"
            if modes_used == ("fallback",)
            else ("GEMINI AI + LOCAL FALLBACK MIXED" if "fallback" in modes_used else "GEMINI AI SEMANTIC EVALUATION")
        )
        summary_text = (
            f"[{mode_label}] Evaluated {len(turn_evals)} answered response(s) for "
            f"{session.role_title} ({session.category}, {session.difficulty}). "
            f"Overall arithmetic mean across 6 rubric criteria: {overall_score:.2f} / 5.00."
        )

        return self._report_repo.upsert_report(
            session_id=session.id,
            overall_score=overall_score,
            criteria_averages_json=json.dumps(criteria_averages),
            summary_text=summary_text,
            strengths_json=json.dumps(strengths),
            improvements_json=json.dumps(improvements),
            recommended_topics_json=json.dumps(recommended_topics),
            next_steps_json=json.dumps(next_steps),
        )

    def _load_session_context(self, session: InterviewSession) -> tuple[str, str]:
        """Load factual resume and JD/gap context for grounded turn evaluation."""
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

    @staticmethod
    def _format_prior_conversation_context(prior_turns: list[InterviewTurn]) -> str:
        """Format recent preceding Q&A turns (up to last 3) for follow-up context."""
        recent = prior_turns[-3:]
        lines: list[str] = []
        for t in recent:
            kind = "FOLLOW-UP" if t.is_followup else "CORE"
            lines.append(
                f"Turn #{t.turn_number} [{kind} | {t.question_topic}]:\n"
                f"Q: {t.question_text}\n"
                f"A: {t.answer_text}"
            )
        return "\n\n".join(lines)
