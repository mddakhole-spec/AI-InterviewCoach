"""Pure-Python progress tracking and cross-session analytics engine."""

from __future__ import annotations

import json
from dataclasses import dataclass

from config.prompts import RUBRIC_CRITERIA
from src.db.models import EvaluatedReportRow, SessionHistoryRow
from src.db.repositories import ReportRepository, SessionRepository
from src.services.evaluation_service import EvaluationService
from src.services.jd_service import JDService
from src.services.speech_service import SpeechService


@dataclass(frozen=True)
class TrendPoint:
    """Single evaluated completed interview point on the progress timeline."""

    session_id: int
    label: str
    started_at: str
    role_title: str
    category: str
    difficulty: str
    overall_score: float
    delta_from_prev: float | None


@dataclass(frozen=True)
class CriterionProgress:
    """Aggregate score and longitudinal delta for one rubric criterion."""

    criterion: str
    mean_score: float
    latest_score: float
    first_score: float
    delta_first_to_latest: float | None


@dataclass(frozen=True)
class SessionComparison:
    """Side-by-side comparison between two evaluated interview sessions."""

    session_a: EvaluatedReportRow
    session_b: EvaluatedReportRow
    overall_delta: float
    criterion_deltas: dict[str, tuple[float, float, float]]
    improved_criteria: list[str]
    declined_criteria: list[str]


@dataclass(frozen=True)
class TurnScorePoint:
    """Turn-level rubric score for question-wise score distribution."""

    session_id: int
    role_title: str
    turn_number: int
    question_topic: str
    is_followup: bool
    overall_turn_score: float
    answer_mode: str


@dataclass(frozen=True)
class SpeechTrendPoint:
    """Session-level speech delivery aggregate for spoken interview sessions."""

    session_id: int
    label: str
    started_at: str
    role_title: str
    spoken_turns: int
    avg_overall_wpm: float
    avg_active_wpm: float
    total_fillers: int
    total_pause_seconds: float


@dataclass(frozen=True)
class PrepRecommendation:
    """Actionable preparation recommendation derived from stored evaluations and gaps."""

    code: str
    title: str
    detail: str


@dataclass(frozen=True)
class UserProgressSummary:
    """Complete verified progress snapshot derived solely from stored SQLite records."""

    total_sessions: int
    completed_sessions: int
    evaluated_completed_count: int
    incomplete_count: int
    awaiting_evaluation_count: int
    mean_overall_score: float | None
    latest_score: float | None
    overall_improvement_delta: float | None
    trend_points: list[TrendPoint]
    criteria_progress: list[CriterionProgress]
    consistent_strengths: list[str]
    priority_weak_areas: list[str]
    turn_score_distribution: list[TurnScorePoint]
    speech_trends: list[SpeechTrendPoint]
    history_rows: list[SessionHistoryRow]
    evaluated_reports: list[EvaluatedReportRow]


class AnalyticsService:
    """Computes progress metrics, comparisons, and trends without synthetic or fabricated scores."""

    def __init__(self, session_repo: SessionRepository, report_repo: ReportRepository) -> None:
        self._session_repo = session_repo
        self._report_repo = report_repo

    @staticmethod
    def _parse_criteria_json(raw_json: str) -> dict[str, float]:
        try:
            data = json.loads(raw_json or "{}")
            if isinstance(data, dict):
                return {str(k): float(v) for k, v in data.items() if v is not None}
        except (ValueError, TypeError):
            pass
        return {}

    @staticmethod
    def _parse_str_list(raw_json: str) -> list[str]:
        try:
            data = json.loads(raw_json or "[]")
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except (ValueError, TypeError):
            pass
        return []

    def compute_user_progress(self, user_id: int) -> UserProgressSummary:
        """Aggregate real progress across completed & evaluated sessions owned by user_id."""
        history_rows = self._session_repo.list_session_history(user_id)
        evaluated_reports = self._report_repo.list_user_reports(
            user_id=user_id,
            completed_only=True,
            newest_first=False,
        )

        completed_sessions = sum(1 for row in history_rows if row.status == "completed")
        incomplete_count = sum(1 for row in history_rows if row.status != "completed")
        awaiting_eval_count = sum(
            1 for row in history_rows if row.status == "completed" and not row.is_evaluated
        )

        trend_points: list[TrendPoint] = []
        criteria_history: dict[str, list[float]] = {c: [] for c in RUBRIC_CRITERIA}
        turn_points: list[TurnScorePoint] = []
        speech_trends: list[SpeechTrendPoint] = []

        prev_score: float | None = None
        for rep in evaluated_reports:
            delta = (
                round(rep.overall_score - prev_score, 2)
                if prev_score is not None
                else None
            )
            prev_score = rep.overall_score
            short_role = rep.role_title[:16]
            trend_points.append(
                TrendPoint(
                    session_id=rep.session_id,
                    label=f"#{rep.session_id} {short_role}",
                    started_at=rep.started_at,
                    role_title=rep.role_title,
                    category=rep.category,
                    difficulty=rep.difficulty,
                    overall_score=round(rep.overall_score, 2),
                    delta_from_prev=delta,
                )
            )

            crit_map = self._parse_criteria_json(rep.criteria_averages_json)
            for criterion in RUBRIC_CRITERIA:
                if criterion in crit_map:
                    criteria_history[criterion].append(crit_map[criterion])

            turns = self._session_repo.list_session_turns(rep.session_id)
            for turn in turns:
                parsed_eval = EvaluationService.parse_turn_evaluation(turn.evaluation_json)
                if parsed_eval is not None:
                    turn_points.append(
                        TurnScorePoint(
                            session_id=rep.session_id,
                            role_title=rep.role_title,
                            turn_number=turn.turn_number,
                            question_topic=turn.question_topic,
                            is_followup=turn.is_followup,
                            overall_turn_score=round(parsed_eval.overall_turn_score, 2),
                            answer_mode=turn.answer_mode,
                        )
                    )

            speech_summary = SpeechService.summarize_session_speech(turns)
            if speech_summary is not None:
                speech_trends.append(
                    SpeechTrendPoint(
                        session_id=rep.session_id,
                        label=f"#{rep.session_id} {short_role}",
                        started_at=rep.started_at,
                        role_title=rep.role_title,
                        spoken_turns=int(speech_summary["spoken_turns"]),
                        avg_overall_wpm=float(speech_summary["avg_overall_wpm"]),
                        avg_active_wpm=float(speech_summary["avg_active_speaking_wpm"]),
                        total_fillers=int(speech_summary["total_fillers"]),
                        total_pause_seconds=float(speech_summary["total_pause_seconds"]),
                    )
                )

        criteria_progress: list[CriterionProgress] = []
        for criterion in RUBRIC_CRITERIA:
            vals = criteria_history[criterion]
            if not vals:
                continue
            mean_val = round(sum(vals) / len(vals), 2)
            first_val = round(vals[0], 2)
            latest_val = round(vals[-1], 2)
            delta_val = round(latest_val - first_val, 2) if len(vals) >= 2 else None
            criteria_progress.append(
                CriterionProgress(
                    criterion=criterion,
                    mean_score=mean_val,
                    latest_score=latest_val,
                    first_score=first_val,
                    delta_first_to_latest=delta_val,
                )
            )

        mean_overall = (
            round(sum(r.overall_score for r in evaluated_reports) / len(evaluated_reports), 2)
            if evaluated_reports
            else None
        )
        latest_score = round(evaluated_reports[-1].overall_score, 2) if evaluated_reports else None
        overall_delta = (
            round(evaluated_reports[-1].overall_score - evaluated_reports[0].overall_score, 2)
            if len(evaluated_reports) >= 2
            else None
        )

        sorted_by_mean = sorted(criteria_progress, key=lambda c: c.mean_score)
        priority_weak = [
            c.criterion for c in sorted_by_mean if c.mean_score < 3.5
        ]
        if not priority_weak and sorted_by_mean:
            priority_weak = [c.criterion for c in sorted_by_mean[:2]]

        consistent_strengths = [
            c.criterion for c in sorted(criteria_progress, key=lambda c: -c.mean_score) if c.mean_score >= 3.8
        ]
        if not consistent_strengths and sorted_by_mean:
            consistent_strengths = [sorted_by_mean[-1].criterion]

        return UserProgressSummary(
            total_sessions=len(history_rows),
            completed_sessions=completed_sessions,
            evaluated_completed_count=len(evaluated_reports),
            incomplete_count=incomplete_count,
            awaiting_evaluation_count=awaiting_eval_count,
            mean_overall_score=mean_overall,
            latest_score=latest_score,
            overall_improvement_delta=overall_delta,
            trend_points=trend_points,
            criteria_progress=criteria_progress,
            consistent_strengths=consistent_strengths,
            priority_weak_areas=priority_weak,
            turn_score_distribution=turn_points,
            speech_trends=speech_trends,
            history_rows=history_rows,
            evaluated_reports=evaluated_reports,
        )

    @classmethod
    def compare_sessions(
        cls,
        session_a: EvaluatedReportRow,
        session_b: EvaluatedReportRow,
    ) -> SessionComparison:
        """Compare baseline session_a against target session_b across overall & 6 criteria."""
        crit_a = cls._parse_criteria_json(session_a.criteria_averages_json)
        crit_b = cls._parse_criteria_json(session_b.criteria_averages_json)

        criterion_deltas: dict[str, tuple[float, float, float]] = {}
        improved: list[str] = []
        declined: list[str] = []

        for criterion in RUBRIC_CRITERIA:
            val_a = round(crit_a.get(criterion, 0.0), 2)
            val_b = round(crit_b.get(criterion, 0.0), 2)
            delta = round(val_b - val_a, 2)
            criterion_deltas[criterion] = (val_a, val_b, delta)
            if delta >= 0.15:
                improved.append(f"{criterion} (+{delta:.2f})")
            elif delta <= -0.15:
                declined.append(f"{criterion} ({delta:.2f})")

        return SessionComparison(
            session_a=session_a,
            session_b=session_b,
            overall_delta=round(session_b.overall_score - session_a.overall_score, 2),
            criterion_deltas=criterion_deltas,
            improved_criteria=improved,
            declined_criteria=declined,
        )

    @classmethod
    def derive_dashboard_recommendations(
        cls,
        progress: UserProgressSummary,
    ) -> list[PrepRecommendation]:
        """Build real preparation recommendations strictly from stored evaluated sessions."""
        if not progress.evaluated_reports:
            return []

        recs: list[PrepRecommendation] = []
        if progress.criteria_progress:
            weakest = min(progress.criteria_progress, key=lambda c: c.mean_score)
            recs.append(
                PrepRecommendation(
                    code="01",
                    title=f"Target Criterion: {weakest.criterion}",
                    detail=(
                        f"Your lowest historical mean across evaluated sessions is {weakest.mean_score:.2f}/5.00 "
                        f"in {weakest.criterion}. Use concrete examples and clear outlines in your next round."
                    ),
                )
            )

        latest_rep = progress.evaluated_reports[-1]
        topics = cls._parse_str_list(latest_rep.recommended_topics_json)
        if topics:
            recs.append(
                PrepRecommendation(
                    code="02",
                    title="Latest Report Focus Topics",
                    detail="Priority topics from your latest evaluated session: " + "; ".join(topics[:3]),
                )
            )

        gap = JDService.parse_gap_json(latest_rep.jd_gap_json)
        if gap is not None and gap.missing_or_gap_skills:
            recs.append(
                PrepRecommendation(
                    code="03",
                    title="Job Description Skill Gaps",
                    detail="Unverified or gap skills from your latest target JD: "
                    + ", ".join(gap.missing_or_gap_skills[:5]),
                )
            )
        elif progress.overall_improvement_delta is not None:
            direction = "up" if progress.overall_improvement_delta >= 0 else "down"
            recs.append(
                PrepRecommendation(
                    code="03",
                    title="Cross-Session Trajectory",
                    detail=(
                        f"Overall score moved {direction} by {progress.overall_improvement_delta:+.2f} "
                        f"from Session #{progress.evaluated_reports[0].session_id} to "
                        f"Session #{latest_rep.session_id}."
                    ),
                )
            )

        return recs[:3]
