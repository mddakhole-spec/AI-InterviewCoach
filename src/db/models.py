"""Typed domain models for database entities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class User:
    """Authenticated user account and privacy preferences."""

    id: int
    email: str
    full_name: str
    speech_consent_default: bool
    camera_consent_default: bool
    auto_delete_audio: bool
    created_at: str


@dataclass(frozen=True)
class SessionSummary:
    """Summary row for interview history and analytics tables."""

    id: int
    role_title: str
    category: str
    difficulty: str
    duration_minutes: int
    status: str
    started_at: str
    overall_score: float | None = None
    is_sample: bool = False


@dataclass(frozen=True)
class InterviewSession:
    """Full persisted interview session record."""

    id: int
    user_id: int
    resume_id: int | None
    role_title: str
    category: str
    difficulty: str
    duration_minutes: int
    jd_text: str
    speech_enabled: bool
    camera_enabled: bool
    status: str
    started_at: str
    jd_gap_json: str = "{}"
    completed_at: str | None = None


@dataclass(frozen=True)
class ResumeRecord:
    """Persisted uploaded resume text and structured profile JSON."""

    id: int
    user_id: int
    filename: str
    extracted_text: str
    parsed_profile_json: str
    created_at: str


@dataclass(frozen=True)
class InterviewTurn:
    """Single question-and-answer turn within an interview session."""

    id: int
    session_id: int
    turn_number: int
    is_followup: bool
    question_text: str
    question_topic: str
    answer_text: str
    answer_mode: str
    duration_seconds: float
    created_at: str
    evaluation_json: str = "{}"
    speech_metrics_json: str | None = None
    vision_metrics_json: str | None = None


@dataclass(frozen=True)
class PerformanceReportRecord:
    """Persisted interview evaluation summary and recommendations."""

    id: int
    session_id: int
    overall_score: float
    criteria_averages_json: str
    summary_text: str
    strengths_json: str
    improvements_json: str
    recommended_topics_json: str
    next_steps_json: str
    created_at: str


@dataclass(frozen=True)
class SessionHistoryRow:
    """Enriched interview history row combining session, turn counts, and report state."""

    id: int
    role_title: str
    category: str
    difficulty: str
    duration_minutes: int
    status: str
    started_at: str
    completed_at: str | None
    jd_summary: str
    has_jd: bool
    answered_turn_count: int
    evaluated_turn_count: int
    overall_score: float | None = None
    report_created_at: str | None = None

    @property
    def is_evaluated(self) -> bool:
        """Return True when a persisted performance report exists for this session."""
        return self.overall_score is not None and self.report_created_at is not None

    @property
    def evaluation_status_label(self) -> str:
        """Human-readable status distinguishing completed, awaiting evaluation, and incomplete."""
        if self.status == "completed" and self.is_evaluated:
            return "EVALUATED"
        if self.status == "completed":
            return "AWAITING EVALUATION"
        if self.status == "in_progress" and self.is_evaluated:
            return "IN PROGRESS · PARTIAL REPORT"
        if self.status == "in_progress":
            return "INCOMPLETE · IN PROGRESS"
        return self.status.upper()


@dataclass(frozen=True)
class EvaluatedReportRow:
    """Joined session and persisted performance report row for cross-session analytics."""

    report_id: int
    session_id: int
    role_title: str
    category: str
    difficulty: str
    duration_minutes: int
    session_status: str
    started_at: str
    completed_at: str | None
    jd_text: str
    jd_gap_json: str
    overall_score: float
    criteria_averages_json: str
    summary_text: str
    strengths_json: str
    improvements_json: str
    recommended_topics_json: str
    next_steps_json: str
    report_created_at: str
