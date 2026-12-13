"""Swiss International PDF performance report generator using fpdf2."""

from __future__ import annotations

import json
import re

from fpdf import FPDF

from src.db.models import InterviewSession, InterviewTurn, PerformanceReportRecord
from src.services.evaluation_service import EvaluationService
from src.services.jd_service import JDService
from src.services.speech_service import SpeechService
from src.services.vision_service import VisionService

_SWISS_BLACK = (0, 0, 0)
_SWISS_WHITE = (255, 255, 255)
_SWISS_GREY = (242, 242, 242)
_SWISS_RED = (255, 48, 0)

_KEY_REDACTION_RE = re.compile(r"(AIza[0-9A-Za-z_\-]{10,}|GEMINI_API_KEY\s*=\s*\S+)", re.IGNORECASE)
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\(?:[^\s,;\"']|\\)+")

_UNICODE_REPLACEMENTS = {
    "\u2014": "-",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "-",
    "\u00b7": "|",
    "\u2192": "->",
    "\u2265": ">=",
    "\u2264": "<=",
    "\u2026": "...",
    "\u00a0": " ",
}


def sanitize_pdf_text(text: str, max_chars: int = 2500) -> str:
    """Normalize text for safe Helvetica Latin-1 PDF output and strip secret/path leakage."""
    cleaned = str(text or "")
    for src, dst in _UNICODE_REPLACEMENTS.items():
        cleaned = cleaned.replace(src, dst)
    cleaned = _KEY_REDACTION_RE.sub("[REDACTED]", cleaned)
    cleaned = _WIN_PATH_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", cleaned)
    if len(cleaned) > max_chars:
        cleaned = cleaned[: max_chars - 3].rstrip() + "..."
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


class _SwissReportPDF(FPDF):
    """Custom FPDF subclass implementing strict Swiss grid headers and footers."""

    def __init__(self, header_subtitle: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self._header_subtitle = sanitize_pdf_text(header_subtitle, max_chars=90)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(left=14, top=16, right=14)

    def header(self) -> None:
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(*_SWISS_RED)
        self.cell(42, 5, "INTERVIEWIQ // REPORT", align="L")
        self.set_text_color(*_SWISS_BLACK)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 5, self._header_subtitle, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*_SWISS_BLACK)
        self.set_line_width(0.45)
        self.line(14, self.get_y() + 1, 196, self.get_y() + 1)
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(*_SWISS_BLACK)
        self.set_line_width(0.25)
        self.line(14, self.get_y(), 196, self.get_y())
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*_SWISS_BLACK)
        self.cell(125, 6, "InterviewIQ Coaching Report | Educational practice feedback only.", align="L")
        self.cell(0, 6, f"PAGE {self.page_no()}/{{nb}}", align="R")


class PdfExportService:
    """Exports an evaluated InterviewSession + PerformanceReportRecord to Swiss-styled PDF bytes."""

    @classmethod
    def build_report_filename(cls, session: InterviewSession) -> str:
        """Build a clean, filesystem-safe PDF download filename without exposing internal IDs."""
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", session.role_title.strip()).strip("_").lower() or "interview"
        date_part = session.started_at[:10].replace("-", "")
        return f"interviewiq_report_{slug[:28]}_{date_part}.pdf"

    @classmethod
    def generate_session_report_pdf(
        cls,
        session: InterviewSession,
        report: PerformanceReportRecord,
        turns: list[InterviewTurn],
        candidate_display_name: str = "Candidate",
    ) -> bytes:
        """Generate complete Swiss International PDF bytes for an evaluated interview report."""
        criteria_averages = cls._parse_dict(report.criteria_averages_json)
        strengths = cls._parse_list(report.strengths_json)
        improvements = cls._parse_list(report.improvements_json)
        recommended_topics = cls._parse_list(report.recommended_topics_json)
        next_steps = cls._parse_list(report.next_steps_json)

        subtitle = f"{session.role_title} | {session.category} | {session.started_at[:10]}"
        pdf = _SwissReportPDF(header_subtitle=subtitle)
        pdf.alias_nb_pages()
        pdf.add_page()

        # Hero Title Block
        pdf.set_font("Helvetica", "B", 20)
        pdf.set_text_color(*_SWISS_BLACK)
        pdf.cell(0, 9, "INTERVIEW PERFORMANCE REPORT", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(
            0,
            5,
            sanitize_pdf_text(
                f"Candidate: {candidate_display_name} | Role: {session.role_title} | "
                f"Format: {session.category} ({session.difficulty}) | Date: {session.started_at}"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(3)

        # Section 01: Overall Score & Summary Box
        cls._section_heading(pdf, "01", "OVERALL PERFORMANCE SUMMARY")
        start_y = pdf.get_y()
        pdf.set_fill_color(*_SWISS_BLACK)
        pdf.set_text_color(*_SWISS_WHITE)
        pdf.rect(14, start_y, 52, 24, style="F")
        pdf.set_xy(16, start_y + 3)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.cell(48, 4, "OVERALL SCORE (1-5)")
        pdf.set_xy(16, start_y + 9)
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(48, 9, f"{report.overall_score:.2f} / 5.00")

        pdf.set_fill_color(*_SWISS_GREY)
        pdf.set_draw_color(*_SWISS_BLACK)
        pdf.rect(68, start_y, 128, 24, style="DF")
        pdf.set_xy(71, start_y + 2.5)
        pdf.set_text_color(*_SWISS_BLACK)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.multi_cell(122, 4.2, sanitize_pdf_text(report.summary_text, max_chars=360), new_x="LMARGIN", new_y="NEXT")
        pdf.set_xy(pdf.l_margin, start_y + 28)

        # Section 02: Six-Criteria Evaluation Breakdown
        cls._section_heading(pdf, "02", "SIX-CRITERIA RUBRIC EVALUATION")
        min_crit_val = min(criteria_averages.values()) if criteria_averages else 0.0
        for criterion, score_val in criteria_averages.items():
            row_y = pdf.get_y()
            if row_y > 265:
                pdf.add_page()
                row_y = pdf.get_y()
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(*_SWISS_BLACK)
            pdf.set_xy(14, row_y)
            pdf.cell(62, 6, sanitize_pdf_text(criterion, max_chars=40))
            pdf.cell(22, 6, f"{float(score_val):.2f} / 5.00", align="R")

            bar_x = 102
            bar_w = 94
            pdf.set_fill_color(*_SWISS_GREY)
            pdf.set_draw_color(*_SWISS_BLACK)
            pdf.rect(bar_x, row_y + 1.2, bar_w, 3.6, style="DF")
            fill_w = max(0.0, min(1.0, float(score_val) / 5.0)) * bar_w
            is_min = float(score_val) == float(min_crit_val) and len(criteria_averages) > 1
            pdf.set_fill_color(*(_SWISS_RED if is_min else _SWISS_BLACK))
            if fill_w > 0:
                pdf.rect(bar_x, row_y + 1.2, fill_w, 3.6, style="F")
            pdf.set_y(row_y + 6.8)
        pdf.ln(3)

        # Section 03: Strengths & Improvement Areas
        cls._section_heading(pdf, "03", "STRENGTHS & IMPROVEMENT AREAS")
        cls._bullet_block(pdf, "KEY STRENGTHS", strengths)
        cls._bullet_block(pdf, "PRIORITY IMPROVEMENTS", improvements)

        # Section 04: Revision Topics, JD Context & Next Steps
        cls._section_heading(pdf, "04", "RECOMMENDED TOPICS & NEXT STEPS")
        gap_analysis = JDService.parse_gap_json(session.jd_gap_json)
        if gap_analysis is not None and gap_analysis.missing_or_gap_skills:
            cls._bullet_block(
                pdf,
                "UNVERIFIED OR GAP JD SKILLS TO REVISE",
                gap_analysis.missing_or_gap_skills[:6],
            )
        cls._bullet_block(pdf, "STUDY & REVISION TOPICS", recommended_topics)
        cls._bullet_block(pdf, "SUGGESTED NEXT STEPS", next_steps)

        # Section 05: Speech & Visual Observations
        cls._section_heading(pdf, "05", "SPEECH & VISUAL PRESENTATION OBSERVATIONS")
        speech_summary = SpeechService.summarize_session_speech(turns)
        vision_summary = VisionService.summarize_session_vision(turns)
        if speech_summary is None:
            cls._para(pdf, "Speech Analysis: Not enabled or no spoken recordings submitted (text mode used).")
        else:
            fillers = speech_summary.get("filler_breakdown") or {}
            filler_str = ", ".join(f"{k}: {v}" for k, v in fillers.items()) if isinstance(fillers, dict) and fillers else "None detected"
            cls._para(
                pdf,
                f"Speech ({', '.join(speech_summary['engines_used'])}): "
                f"{speech_summary['spoken_turns']} spoken turn(s), {speech_summary['total_duration_seconds']}s total | "
                f"Overall {speech_summary['avg_overall_wpm']} WPM, Active {speech_summary['avg_active_speaking_wpm']} WPM | "
                f"Pauses >=1.0s: {speech_summary['significant_pause_count']} ({speech_summary['total_pause_seconds']}s) | "
                f"Fillers: {speech_summary['total_fillers']} ({filler_str})."
            )
        if vision_summary is None:
            cls._para(pdf, "Visual Presentation Analysis: Not enabled or no camera snapshots captured.")
        else:
            cls._para(
                pdf,
                f"Visual Snapshot ({', '.join(vision_summary['detectors_used'])}): "
                f"{vision_summary['snapshots_analyzed']} snapshot(s), face visible in {vision_summary['face_visible_snapshots']}, "
                f"centered in {vision_summary['centered_snapshots']} | "
                f"Facing: {vision_summary['latest_facing_observation']} | Posture: {vision_summary['latest_posture_observation']}."
            )
        pdf.ln(2)

        # Section 06: Question-Wise Breakdown
        cls._section_heading(pdf, "06", "QUESTION-WISE FEEDBACK")
        for turn in turns:
            if not turn.answer_text.strip():
                continue
            parsed = EvaluationService.parse_turn_evaluation(turn.evaluation_json)
            if parsed is None:
                continue
            if pdf.get_y() > 235:
                pdf.add_page()

            kind = "FOLLOW-UP" if turn.is_followup else "CORE"
            pdf.set_fill_color(*_SWISS_GREY)
            pdf.set_draw_color(*_SWISS_BLACK)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(*_SWISS_BLACK)
            pdf.cell(
                0,
                6.5,
                sanitize_pdf_text(
                    f"TURN #{turn.turn_number:02d} [{kind}] // {turn.question_topic}   |   MEAN: {parsed.overall_turn_score:.2f} / 5.00"
                ),
                border=1,
                fill=True,
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.multi_cell(pdf.epw, 4.3, sanitize_pdf_text(f"Q: {turn.question_text}", max_chars=450), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "", 8.2)
            pdf.multi_cell(
                pdf.epw,
                4.2,
                sanitize_pdf_text(f"Answer ({turn.answer_mode}): {turn.answer_text}", max_chars=650),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            crit_line = " | ".join(f"{k}: {v:.1f}" for k, v in parsed.criteria_scores.items())
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 7.8)
            pdf.multi_cell(pdf.epw, 4.0, sanitize_pdf_text(f"Criteria: {crit_line}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "", 8.0)
            pdf.multi_cell(pdf.epw, 4.1, sanitize_pdf_text(f"+ Strengths: {parsed.strengths}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 4.1, sanitize_pdf_text(f"- Improve: {parsed.improvements}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 4.1, sanitize_pdf_text(f"> Structure: {parsed.example_structure}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)

        return bytes(pdf.output())

    @staticmethod
    def _section_heading(pdf: FPDF, num: str, title: str) -> None:
        if pdf.get_y() > 260:
            pdf.add_page()
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(*_SWISS_RED)
        pdf.cell(8, 6, f"{num}")
        pdf.set_text_color(*_SWISS_BLACK)
        pdf.cell(0, 6, sanitize_pdf_text(f"// {title}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*_SWISS_BLACK)
        pdf.set_line_width(0.35)
        pdf.line(14, pdf.get_y(), 196, pdf.get_y())
        pdf.ln(2.5)

    @staticmethod
    def _para(pdf: FPDF, text: str) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 8.3)
        pdf.set_text_color(*_SWISS_BLACK)
        pdf.multi_cell(pdf.epw, 4.2, sanitize_pdf_text(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    @staticmethod
    def _bullet_block(pdf: FPDF, heading: str, items: list[str]) -> None:
        if pdf.get_y() > 258:
            pdf.add_page()
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 8.2)
        pdf.set_text_color(*_SWISS_BLACK)
        pdf.cell(0, 5, sanitize_pdf_text(heading), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.3)
        if not items:
            pdf.set_x(pdf.l_margin)
            pdf.cell(0, 4.5, "- None recorded.", new_x="LMARGIN", new_y="NEXT")
        else:
            for item in items:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 4.2, sanitize_pdf_text(f"- {item}", max_chars=500), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    @staticmethod
    def _parse_list(raw_json: str) -> list[str]:
        try:
            data = json.loads(raw_json or "[]")
            if isinstance(data, list):
                return [str(x) for x in data if str(x).strip()]
        except (ValueError, TypeError):
            pass
        return []

    @staticmethod
    def _parse_dict(raw_json: str) -> dict[str, float]:
        try:
            data = json.loads(raw_json or "{}")
            if isinstance(data, dict):
                return {str(k): float(v) for k, v in data.items() if v is not None}
        except (ValueError, TypeError):
            pass
        return {}
