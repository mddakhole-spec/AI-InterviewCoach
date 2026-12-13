"""Job description parsing, resume-vs-JD skill comparison, and interview context builder."""

from __future__ import annotations

from dataclasses import dataclass

from config.prompts import (
    GAP_COMPARISON_SYSTEM_PROMPT,
    JD_ANALYSIS_SYSTEM_PROMPT,
    JobRequirementsProfile,
    ResumeJDGapAnalysis,
    ResumeProfile,
    build_gap_comparison_prompt,
    build_jd_analysis_prompt,
)
from src.ai.fallbacks import fallback_analyze_jd, fallback_compare_resume_and_jd
from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError
from src.utils.validators import sanitize_text

MIN_JD_CHARS = 20


@dataclass(frozen=True)
class JDAnalysisResult:
    """Outcome of parsing a job description into structured requirements."""

    success: bool
    message: str
    profile: JobRequirementsProfile | None = None
    engine_mode: str = "gemini"


@dataclass(frozen=True)
class GapComparisonResult:
    """Outcome of comparing an extracted resume against job requirements."""

    success: bool
    message: str
    analysis: ResumeJDGapAnalysis | None = None
    engine_mode: str = "gemini"


class JDService:
    """Analyses job descriptions and performs grounded resume-to-JD gap analysis."""

    def __init__(self, gemini_client: GeminiClient) -> None:
        self._gemini = gemini_client

    def analyze_job_description(
        self,
        jd_text: str,
        role_title: str = "",
        allow_fallback: bool = False,
    ) -> JDAnalysisResult:
        """Extract required skills, preferred skills, and responsibilities from a JD."""
        cleaned = sanitize_text(jd_text, max_length=8000)
        if len(cleaned) < MIN_JD_CHARS:
            return JDAnalysisResult(
                False,
                "Job description is too short. Paste at least 20 characters describing role requirements.",
            )

        prompt = build_jd_analysis_prompt(jd_text=cleaned, role_title=role_title)
        engine_mode = "gemini"
        notice = "Job description analysed using Gemini AI."
        try:
            profile = self._gemini.generate_structured(
                system_prompt=JD_ANALYSIS_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=JobRequirementsProfile,
                temperature=0.1,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return JDAnalysisResult(False, str(exc))
            profile = fallback_analyze_jd(jd_text=cleaned, role_title=role_title)
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Analysed JD using Local Keyword Fallback."

        return JDAnalysisResult(
            success=True,
            message=notice,
            profile=profile,
            engine_mode=engine_mode,
        )

    def compare_resume_and_jd(
        self,
        resume_profile: ResumeProfile | None,
        jd_profile: JobRequirementsProfile,
        allow_fallback: bool = False,
    ) -> GapComparisonResult:
        """Compare extracted resume facts with JD requirements honestly."""
        if resume_profile is None:
            gap = fallback_compare_resume_and_jd(None, jd_profile)
            return GapComparisonResult(
                success=True,
                message="No resume attached; summarised JD requirements only.",
                analysis=gap,
                engine_mode="fallback",
            )

        prompt = build_gap_comparison_prompt(
            resume_json=resume_profile.model_dump_json(),
            jd_json=jd_profile.model_dump_json(),
        )
        engine_mode = "gemini"
        notice = "Resume-vs-JD comparison completed with Gemini AI."
        try:
            analysis = self._gemini.generate_structured(
                system_prompt=GAP_COMPARISON_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=ResumeJDGapAnalysis,
                temperature=0.2,
            )
        except (GeminiConfigurationError, GeminiAPIError) as exc:
            if not allow_fallback:
                return GapComparisonResult(False, str(exc))
            analysis = fallback_compare_resume_and_jd(resume_profile, jd_profile)
            engine_mode = "fallback"
            notice = f"Gemini AI unavailable ({exc}) Compared skills using Local Keyword Fallback."

        return GapComparisonResult(
            success=True,
            message=notice,
            analysis=analysis,
            engine_mode=engine_mode,
        )

    @staticmethod
    def format_personalisation_context(
        resume_profile: ResumeProfile | None = None,
        jd_profile: JobRequirementsProfile | None = None,
        gap_analysis: ResumeJDGapAnalysis | None = None,
    ) -> tuple[str, str]:
        """Build concise, factual context blocks for InterviewerService prompts."""
        resume_lines: list[str] = []
        if resume_profile is not None:
            if resume_profile.education:
                resume_lines.append("Education: " + "; ".join(resume_profile.education[:3]))
            if resume_profile.skills:
                resume_lines.append("Skills: " + ", ".join(resume_profile.skills[:15]))
            if resume_profile.projects:
                resume_lines.append("Projects: " + " | ".join(resume_profile.projects[:4]))
            if resume_profile.experience:
                resume_lines.append("Experience: " + " | ".join(resume_profile.experience[:4]))
            if resume_profile.qualifications:
                resume_lines.append("Qualifications: " + "; ".join(resume_profile.qualifications[:3]))

        jd_lines: list[str] = []
        if jd_profile is not None:
            jd_lines.append(f"Role Summary: {jd_profile.role_summary}")
            if jd_profile.required_skills:
                jd_lines.append("Required Skills: " + ", ".join(jd_profile.required_skills[:12]))
            if jd_profile.preferred_skills:
                jd_lines.append("Preferred Skills: " + ", ".join(jd_profile.preferred_skills[:8]))
            if jd_profile.key_responsibilities:
                jd_lines.append("Key Responsibilities: " + " | ".join(jd_profile.key_responsibilities[:4]))
        if gap_analysis is not None:
            if gap_analysis.matched_skills:
                jd_lines.append("Matched Skills: " + ", ".join(gap_analysis.matched_skills[:10]))
            if gap_analysis.missing_or_gap_skills:
                jd_lines.append("Potential Skill Gaps: " + ", ".join(gap_analysis.missing_or_gap_skills[:10]))

        return "\n".join(resume_lines), "\n".join(jd_lines)

    @staticmethod
    def parse_gap_json(gap_json: str) -> ResumeJDGapAnalysis | None:
        """Safely deserialize a saved ResumeJDGapAnalysis JSON string."""
        if not gap_json or gap_json.strip() in {"", "{}"}:
            return None
        try:
            return ResumeJDGapAnalysis.model_validate_json(gap_json)
        except Exception:
            return None
