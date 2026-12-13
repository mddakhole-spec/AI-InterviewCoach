"""Clearly labelled Phase 1 sample data for UI walkthroughs before Phases 2–6."""

from __future__ import annotations

from dataclasses import dataclass

from src.db.models import SessionSummary


@dataclass(frozen=True)
class SampleTurnFeedback:
    """Sample question-wise evaluation item for Phase 1 UI preview."""

    turn_number: int
    topic: str
    is_followup: bool
    question: str
    answer_excerpt: str
    scores: dict[str, float]
    strengths: str
    improvement: str
    example_structure: str


@dataclass(frozen=True)
class SampleReport:
    """Complete Phase 1 sample performance report."""

    session_id: int
    role_title: str
    category: str
    difficulty: str
    date_label: str
    overall_score: float
    criteria_averages: dict[str, float]
    summary: str
    strengths: list[str]
    improvements: list[str]
    recommended_topics: list[str]
    next_steps: list[str]
    speech_observations: dict[str, str]
    vision_observations: dict[str, str]
    turns: list[SampleTurnFeedback]


SAMPLE_SESSIONS: list[SessionSummary] = [
    SessionSummary(
        id=101,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry",
        duration_minutes=15,
        status="completed",
        started_at="2026-12-08 18:10",
        overall_score=3.9,
        is_sample=True,
    ),
    SessionSummary(
        id=102,
        role_title="Software Engineering Intern",
        category="Behavioural",
        difficulty="Fresher / Entry",
        duration_minutes=15,
        status="completed",
        started_at="2026-12-05 16:40",
        overall_score=3.6,
        is_sample=True,
    ),
    SessionSummary(
        id=103,
        role_title="Data Analyst Trainee",
        category="Mixed",
        difficulty="Intermediate",
        duration_minutes=25,
        status="completed",
        started_at="2026-12-01 11:20",
        overall_score=3.2,
        is_sample=True,
    ),
]

SAMPLE_WORKSPACE_QUESTIONS: list[dict[str, str | bool | int]] = [
    {
        "number": 1,
        "topic": "CORE PYTHON & DATA STRUCTURES",
        "is_followup": False,
        "question": (
            "Explain the difference between a Python list and a tuple. "
            "When would you choose one over the other in a backend project?"
        ),
    },
    {
        "number": 2,
        "topic": "ADAPTIVE FOLLOW-UP — MEMORY & MUTABILITY",
        "is_followup": True,
        "question": (
            "You mentioned immutability. Why can a tuple still act as a dictionary key "
            "only under certain conditions?"
        ),
    },
    {
        "number": 3,
        "topic": "PROJECT ARCHITECTURE",
        "is_followup": False,
        "question": (
            "Walk me through one technical bug you resolved in a recent project. "
            "How did you isolate the root cause?"
        ),
    },
]

SAMPLE_REPORT = SampleReport(
    session_id=101,
    role_title="Junior Python Developer",
    category="Technical",
    difficulty="Fresher / Entry",
    date_label="2026-12-08 (SAMPLE)",
    overall_score=3.9,
    criteria_averages={
        "Relevance": 4.3,
        "Clarity": 4.0,
        "Answer Structure": 3.5,
        "Completeness": 3.7,
        "Technical Understanding": 4.1,
        "Communication Quality": 3.8,
    },
    summary=(
        "SAMPLE SUMMARY (PHASE 1 PREVIEW): Strong foundational Python knowledge and direct answers. "
        "Responses would benefit from more consistent use of Situation-Action-Result framing when "
        "explaining debugging and project trade-offs."
    ),
    strengths=[
        "Directly answered core conceptual questions without rambling.",
        "Demonstrated accurate understanding of mutability and dictionary hashing.",
        "Used concrete examples from coursework instead of abstract definitions.",
    ],
    improvements=[
        "Include edge-case considerations earlier in technical explanations.",
        "Quantify outcomes when describing project debugging steps.",
        "Pause briefly before complex answers to reduce filler phrases.",
    ],
    recommended_topics=[
        "Time & space complexity of Python dictionaries and sets",
        "Structured STAR storytelling for debugging questions",
        "Exception handling and input validation patterns",
    ],
    next_steps=[
        "Practice 2 behavioural debugging prompts using Situation -> Task -> Action -> Result.",
        "Run a Mixed interview with your resume uploaded in Phase 3.",
    ],
    speech_observations={
        "Status": "SAMPLE OBSERVATION (PHASE 5 PREVIEW)",
        "Estimated Pace": "138 words/min (steady conversational pace)",
        "Filler Words Detected": "4 occurrences ('um', 'like') across 3 responses",
        "Notable Pauses": "2 pauses longer than 2.0 seconds",
        "Limitation Notice": (
            "Automated speech metrics reflect mechanical pacing only and do not evaluate "
            "intelligence, confidence, or job suitability."
        ),
    },
    vision_observations={
        "Status": "SAMPLE OBSERVATION (PHASE 5 OPT-IN PREVIEW)",
        "Frame Presence": "Visible in 96% of sampled checkpoints",
        "Positioning": "Centered upper-body alignment",
        "Camera Facing": "Generally oriented toward camera lens",
        "Limitation Notice": (
            "Computer vision checks measure basic framing geometry only and cannot infer "
            "honesty, personality, emotions, or employability."
        ),
    },
    turns=[
        SampleTurnFeedback(
            turn_number=1,
            topic="CORE PYTHON & DATA STRUCTURES",
            is_followup=False,
            question=str(SAMPLE_WORKSPACE_QUESTIONS[0]["question"]),
            answer_excerpt=(
                "Lists are mutable and use square brackets, while tuples are immutable and use "
                "parentheses. I use tuples for fixed coordinates or database config pairs."
            ),
            scores={
                "Relevance": 4.5,
                "Clarity": 4.2,
                "Answer Structure": 3.8,
                "Completeness": 3.8,
                "Technical Understanding": 4.3,
                "Communication Quality": 4.0,
            },
            strengths="Accurate distinction between mutability and practical use cases.",
            improvement="Mention memory overhead and hashability as key backend considerations.",
            example_structure="1. Core difference -> 2. Performance/hashability implication -> 3. Concrete example.",
        ),
        SampleTurnFeedback(
            turn_number=2,
            topic="ADAPTIVE FOLLOW-UP — MEMORY & MUTABILITY",
            is_followup=True,
            question=str(SAMPLE_WORKSPACE_QUESTIONS[1]["question"]),
            answer_excerpt=(
                "A tuple can be a dictionary key only if every element inside it is also immutable, "
                "because lists inside tuples break hashing."
            ),
            scores={
                "Relevance": 4.6,
                "Clarity": 4.0,
                "Answer Structure": 3.6,
                "Completeness": 4.0,
                "Technical Understanding": 4.4,
                "Communication Quality": 3.9,
            },
            strengths="Correctly identified recursive hashability requirement.",
            improvement="State explicitly that Python raises TypeError: unhashable type: 'list'.",
            example_structure="Direct rule -> Exception behaviour -> Quick code example.",
        ),
    ],
)

SAMPLE_PREPARATION_RECOMMENDATIONS: list[dict[str, str]] = [
    {
        "code": "01",
        "title": "STRUCTURED DEBUGGING STORIES",
        "detail": "Practice framing project bug fixes with Problem -> Hypothesis -> Verification -> Outcome.",
    },
    {
        "code": "02",
        "title": "TIME COMPLEXITY TRADE-OFFS",
        "detail": "Review Big-O lookups for lists, dicts, and sets before Technical sessions.",
    },
    {
        "code": "03",
        "title": "CONCISE HR INTRODUCTIONS",
        "detail": "Keep 'Tell me about yourself' under 90 seconds focused on projects and learning.",
    },
]
