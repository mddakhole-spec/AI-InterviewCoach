"""Screen 6: Performance Report page backed by Phase 4/6 EvaluationService & SQLite."""

from __future__ import annotations

import html
import json

import plotly.graph_objects as go
import streamlit as st

from config.settings import Settings
from src.db.models import InterviewTurn, User
from src.db.repositories import ReportRepository, SessionRepository
from src.services.evaluation_service import EvaluationService, PersistedTurnEvaluation
from src.services.jd_service import JDService
from src.services.pdf_export_service import PdfExportService
from src.services.sample_data import SAMPLE_REPORT
from src.services.speech_service import SpeechService
from src.services.vision_service import VisionService
from src.ui.components import (
    nav_bar,
    render_evaluation_controls,
    render_page_header,
    render_sample_banner,
    render_status_badge,
    render_turn_evaluation_card,
    score_blocks,
    score_sun,
    section_label,
    wave_footer,
)
from src.ui.theme import (
    FONT_DISPLAY,
    MUTED_ON_NAVY,
    NAVY,
    NAVY_RULE_30,
    PLOTLY_BASE_LAYOUT,
    SAND,
    SAND_DARK,
    SAND_LIGHT,
    TANGERINE,
    TANGERINE_SMALL,
    inject_css,
)


def render_report_page(
    user: User,
    settings: Settings,
    session_repo: SessionRepository,
    report_repo: ReportRepository,
    evaluation_service: EvaluationService,
) -> None:
    """Render real Phase 4/6 session evaluation report, or Phase 1 sample preview if none exist."""
    inject_css()
    st.markdown(nav_bar("report"), unsafe_allow_html=True)

    history_rows = session_repo.list_session_history(user.id)
    if not history_rows:
        _render_sample_report_preview()
        return

    session_options = {
        (
            f"Session #{s.id} — {s.role_title} ({s.category}) "
            f"[{s.started_at[:10]} · {s.evaluation_status_label}"
            + (f" · {s.overall_score:.2f}/5.0" if s.overall_score is not None else "")
            + "]"
        ): s
        for s in history_rows
    }
    keys = list(session_options.keys())
    preferred_id = st.session_state.get("report_session_id")
    default_index = 0
    if preferred_id is not None:
        for i, (label, summary) in enumerate(session_options.items()):
            if summary.id == int(preferred_id):
                default_index = i
                if st.session_state.pop("report_nav_jump", False) or "report_session_select" not in st.session_state:
                    st.session_state["report_session_select"] = label
                break

    if st.session_state.get("report_session_select") not in session_options:
        st.session_state["report_session_select"] = keys[default_index]

    render_page_header(
        "06",
        "INTERVIEW PERFORMANCE REPORT",
        "Explainable 6-criteria answer evaluation, question-wise feedback, weak-answer improvements, and PDF export.",
        accent_subtitle="COACHING BREAKDOWN",
    )

    selected_label = st.selectbox(
        "SELECT INTERVIEW SESSION",
        options=keys,
        index=default_index,
        key="report_session_select",
    )
    selected_history = session_options[selected_label]
    st.session_state["report_session_id"] = selected_history.id

    session = session_repo.get_session(selected_history.id, user.id)
    turns = session_repo.list_session_turns(selected_history.id)
    report_rec = report_repo.get_by_session(selected_history.id)

    if session is None:
        st.error("Selected session could not be loaded.")
        st.markdown(wave_footer(), unsafe_allow_html=True)
        return

    answered_turns = [t for t in turns if t.answer_text.strip()]
    status_badge_tone = (
        "black"
        if session.status == "completed" and report_rec is not None
        else "accent"
    )
    archive_note = (
        "READ-ONLY ARCHIVED REPORT · COMPLETED SESSION"
        if session.status == "completed" and report_rec is not None
        else selected_history.evaluation_status_label
    )

    jd_snippet = (
        selected_history.jd_summary
        if selected_history.has_jd
        else "No Job Description supplied (role-level assessment)"
    )

    # Report Metadata & Score Sun Header Band
    meta_col, sun_col = st.columns([9, 3], gap="large")
    with meta_col:
        st.markdown(
            f"""
            <div class="swiss-card" style="padding:1.15rem 1.35rem;margin-bottom:0.75rem;">
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.55rem;">
                    <span class="swiss-label" style="margin:0;">INTERVIEWIQ REPORT // SESSION #{session.id}</span>
                    <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                        {render_status_badge(archive_note, status_badge_tone)}
                        {render_status_badge(session.category.upper(), "default")}
                    </div>
                </div>
                <div style="font-size:0.88rem;line-height:1.6;">
                    <strong>ROLE:</strong> {html.escape(session.role_title)} ·
                    <strong>DIFFICULTY:</strong> {html.escape(session.difficulty)} ·
                    <strong>TARGET DURATION:</strong> {session.duration_minutes} min<br>
                    <strong>DATE:</strong> {html.escape(session.started_at)}
                    {f" · <strong>COMPLETED:</strong> {html.escape(session.completed_at)}" if session.completed_at else ""}
                    · <strong>ANSWERED TURNS:</strong> {len(answered_turns)} / {len(turns)}<br>
                    <strong>TARGET POSITION / JD:</strong> {html.escape(jd_snippet)}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with sun_col:
        sun_val = report_rec.overall_score if report_rec is not None else None
        st.markdown(
            f'<div style="display:flex;justify-content:center;align-items:center;padding-top:0.2rem;">'
            f'{score_sun(sun_val, caption="SESSION SCORE")}</div>',
            unsafe_allow_html=True,
        )

    if session.status != "completed":
        st.warning(
            f"Session #{session.id} is marked '{session.status}'. Incomplete sessions are excluded from cross-session progress trends until completed and evaluated."
        )
        if st.button("RESUME THIS SESSION IN WORKSPACE", key=f"rep_resume_{session.id}", type="secondary"):
            st.session_state["active_session_id"] = session.id
            st.session_state["page"] = "workspace"
            st.rerun()

    if report_rec is None:
        st.markdown(section_label("EVALUATION CONTROLS"), unsafe_allow_html=True)
        render_evaluation_controls(
            session_id=session.id,
            user_id=user.id,
            turns=turns,
            evaluation_service=evaluation_service,
            gemini_configured=settings.is_gemini_configured,
            key_prefix="rep",
        )
        st.markdown(
            """
            <div class="swiss-card-muted" style="margin-top:0.75rem;">
                <div class="surf-section-label">NO EVALUATION SAVED YET FOR THIS SESSION</div>
                <p class="swiss-body" style="margin:0;">
                    Click <strong>EVALUATE SESSION ANSWERS</strong> above to score your recorded responses
                    and generate this session's performance report.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if answered_turns:
            st.markdown(section_label("RECORDED RESPONSES AWAITING EVALUATION"), unsafe_allow_html=True)
            for t in answered_turns:
                st.markdown(
                    f"""
                    <div class="swiss-card" style="padding:0.95rem 1.1rem;margin-bottom:0.65rem;">
                        <div class="swiss-label">TURN #{t.turn_number:02d} // {html.escape(t.question_topic)}</div>
                        <div style="font-weight:700;margin:0.25rem 0;">Q: {html.escape(t.question_text)}</div>
                        <div style="font-size:0.88rem;"><strong>Answer ({html.escape(t.answer_mode)}):</strong> {html.escape(t.answer_text)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        st.markdown(wave_footer(), unsafe_allow_html=True)
        return

    # Completed reports open read-only by default; PDF Export + re-evaluation expander (unchanged logic & keys)
    c_export, c_reeval = st.columns([4, 8], gap="medium")
    with c_export:
        pdf_bytes = PdfExportService.generate_session_report_pdf(
            session=session,
            report=report_rec,
            turns=turns,
            candidate_display_name=user.full_name,
        )
        st.download_button(
            label="DOWNLOAD PDF REPORT",
            data=pdf_bytes,
            file_name=PdfExportService.build_report_filename(session),
            mime="application/pdf",
            key=f"rep_pdf_download_{session.id}",
            type="primary",
            use_container_width=True,
        )
    with c_reeval:
        with st.expander("EVALUATION & RE-EVALUATION CONTROLS (READ-ONLY ARCHIVE PROTECTION)", expanded=False):
            st.caption(
                "This report is read-only unless you explicitly run evaluation for unscored turns or confirm re-evaluation."
            )
            render_evaluation_controls(
                session_id=session.id,
                user_id=user.id,
                turns=turns,
                evaluation_service=evaluation_service,
                gemini_configured=settings.is_gemini_configured,
                key_prefix="rep",
            )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    criteria_averages: dict[str, float] = json.loads(report_rec.criteria_averages_json or "{}")
    strengths: list[str] = json.loads(report_rec.strengths_json or "[]")
    improvements: list[str] = json.loads(report_rec.improvements_json or "[]")
    recommended_topics: list[str] = json.loads(report_rec.recommended_topics_json or "[]")
    next_steps: list[str] = json.loads(report_rec.next_steps_json or "[]")

    is_fallback_report = "LOCAL FALLBACK EVALUATION" in report_rec.summary_text
    if is_fallback_report:
        st.markdown(
            f"""
            <div style="background:{SAND_LIGHT};border:2px solid {NAVY};border-left:6px solid {TANGERINE};padding:0.75rem 1rem;margin-bottom:1.25rem;">
                <span class="swiss-label" style="color:{TANGERINE_SMALL} !important;">LOCAL FALLBACK EVALUATION</span>
                <span class="swiss-body" style="font-size:0.86rem;margin-left:0.5rem;">
                    Generated using deterministic offline heuristics—not equivalent to Gemini AI semantic evaluation.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Top Summary Grid
    c_score, c_summary = st.columns([4, 8], gap="large")
    with c_score:
        st.markdown(
            f"""
            <div class="surf-navy-panel" style="height:100%;">
                <div class="surf-panel-muted">OVERALL RUBRIC SCORE</div>
                <div style="font-family:{FONT_DISPLAY};font-size:3.5rem;line-height:1;margin:0.45rem 0;color:{TANGERINE};">
                    {report_rec.overall_score:.2f} <span style="font-size:1.35rem;color:{SAND};">/ 5.0</span>
                </div>
                <div style="font-size:0.84rem;color:{MUTED_ON_NAVY};margin-top:0.55rem;">
                    Arithmetic mean across 6 rubric criteria. Coaching indicator—not a scientific pass/fail grade.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c_summary:
        st.markdown(
            f"""
            <div class="swiss-card" style="height:100%;">
                {section_label(f"EXECUTIVE SUMMARY // {session.role_title.upper()}")}
                <p class="swiss-body" style="margin-top:0.35rem;">{html.escape(report_rec.summary_text)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # Criteria Breakdown Table (navy score_blocks, zero red/green/amber)
    st.markdown(section_label("EXPLAINABLE CRITERIA BREAKDOWN"), unsafe_allow_html=True)
    criteria_rows = ""
    for criterion, val in criteria_averages.items():
        criteria_rows += (
            f"<tr>"
            f"<td style='width:34%;'><strong>{html.escape(criterion)}</strong></td>"
            f"<td style='width:18%;'><strong>{val:.2f} / 5.0</strong></td>"
            f"<td>{score_blocks(val)}</td>"
            f"</tr>"
        )
    st.markdown(
        f"""
        <table class="swiss-table" style="margin-bottom:1.5rem;">
            <thead><tr><th>CRITERION</th><th>MEAN SCORE</th><th>BLOCKS (1–5)</th></tr></thead>
            <tbody>{criteria_rows}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )

    # Strengths & Areas for Improvement
    s_col, i_col = st.columns(2, gap="large")
    with s_col:
        items_html = "".join(f"<li style='margin-bottom:0.45rem;'>{html.escape(s)}</li>" for s in strengths)
        st.markdown(
            f"""
            <div class="swiss-card">
                {section_label("KEY STRENGTHS")}
                <ul style="padding-left:1.15rem;margin:0.45rem 0 0 0;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with i_col:
        items_html = "".join(f"<li style='margin-bottom:0.45rem;'>{html.escape(i)}</li>" for i in improvements)
        st.markdown(
            f"""
            <div class="swiss-card-muted">
                {section_label("AREAS FOR IMPROVEMENT")}
                <ul style="padding-left:1.15rem;margin:0.45rem 0 0 0;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # Question-Wise Score Distribution & Weak-Answer Spotlight
    evaluated_turn_pairs: list[tuple[InterviewTurn, PersistedTurnEvaluation]] = []
    for turn in turns:
        if not turn.answer_text.strip():
            continue
        parsed_eval = EvaluationService.parse_turn_evaluation(turn.evaluation_json)
        if parsed_eval is not None:
            evaluated_turn_pairs.append((turn, parsed_eval))

    if evaluated_turn_pairs:
        st.markdown(section_label("QUESTION-WISE SCORE DISTRIBUTION"), unsafe_allow_html=True)
        q_labels = [f"T#{t.turn_number:02d} ({t.question_topic[:18]})" for t, _ in evaluated_turn_pairs]
        q_scores = [ev.overall_turn_score for _, ev in evaluated_turn_pairs]
        # Latest bar highlighted in tangerine; others in navy (no semantic red/green/amber)
        q_colors = [NAVY] * max(0, len(q_scores) - 1) + ([TANGERINE] if q_scores else [])
        fig_q = go.Figure(
            go.Bar(
                x=q_labels,
                y=q_scores,
                marker={"color": q_colors, "line": {"color": NAVY, "width": 1.5}},
                text=[f"{s:.2f}" for s in q_scores],
                textposition="outside",
            )
        )
        fig_q.update_layout(
            **PLOTLY_BASE_LAYOUT,
            margin={"l": 40, "r": 20, "t": 25, "b": 40},
            yaxis={"range": [0, 5.4], "gridcolor": SAND_DARK, "linecolor": NAVY, "linewidth": 2},
            xaxis={"linecolor": NAVY, "linewidth": 2},
            height=260,
        )
        st.plotly_chart(fig_q, use_container_width=True, config={"displayModeBar": False})

        weak_pairs = [
            (t, ev)
            for t, ev in sorted(evaluated_turn_pairs, key=lambda p: (p[1].overall_turn_score, p[0].turn_number))
            if ev.overall_turn_score < 3.5
        ][:2]
        if weak_pairs:
            weak_html = ""
            for wt, wev in weak_pairs:
                weak_html += (
                    f"<div style='border-top:1px solid {NAVY_RULE_30};padding-top:0.55rem;margin-top:0.55rem;'>"
                    f"<div class='swiss-label' style='color:{TANGERINE_SMALL} !important;'>TURN #{wt.turn_number:02d} · {html.escape(wt.question_topic)} · MEAN {wev.overall_turn_score:.2f}/5.00</div>"
                    f"<div style='font-size:0.88rem;margin-top:0.2rem;'><strong>IMPROVEMENT TARGET:</strong> {html.escape(wev.improvements)}</div>"
                    f"<div style='font-size:0.86rem;margin-top:0.2rem;'><strong>SUGGESTED STRUCTURE:</strong> {html.escape(wev.example_structure)}</div>"
                    f"</div>"
                )
            st.markdown(
                f"""
                <div class="swiss-card-muted" style="border-left:6px solid {TANGERINE};margin-bottom:1.25rem;">
                    {section_label("WEAK-ANSWER REVISION PRIORITY")}
                    <p class="swiss-body" style="font-size:0.86rem;margin:0;">
                        Lowest-scoring responses flagged for targeted re-practice (grounded strictly in your submitted answers):
                    </p>
                    {weak_html}
                </div>
                """,
                unsafe_allow_html=True,
            )

    gap_analysis = JDService.parse_gap_json(session.jd_gap_json)
    if gap_analysis is not None and gap_analysis.missing_or_gap_skills:
        st.markdown(
            f"""
            <div class="swiss-card" style="padding:1rem 1.25rem;margin-bottom:1.25rem;">
                {section_label("JD SKILL GAPS & REVISION CONTEXT")}
                <div style="font-size:0.88rem;">
                    <strong>MATCHED SKILLS:</strong> {html.escape(', '.join(gap_analysis.matched_skills[:6]) or 'None verified')} <br>
                    <strong>GAP / UNVERIFIED SKILLS TO REVISE:</strong> {html.escape(', '.join(gap_analysis.missing_or_gap_skills[:6]))}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Question-Wise Evaluations
    st.markdown(section_label("QUESTION-WISE EVALUATION"), unsafe_allow_html=True)
    for turn, parsed_eval in evaluated_turn_pairs:
        render_turn_evaluation_card(turn, parsed_eval)

    # Phase 5 aggregated Speech & Snapshot Visual Observations
    speech_summary = SpeechService.summarize_session_speech(turns)
    vision_summary = VisionService.summarize_session_vision(turns)
    sp_col, vis_col = st.columns(2, gap="large")
    with sp_col:
        if speech_summary is None:
            st.markdown(
                f"""
                <div class="swiss-card">
                    {section_label("SPEECH ANALYSIS OBSERVATIONS")}
                    <p class="swiss-body" style="font-size:0.88rem;margin:0;">
                        No spoken recordings were submitted in this session (text mode used).
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            fillers = speech_summary["filler_breakdown"]
            filler_str = (
                ", ".join(f"{k}: {v}" for k, v in fillers.items())
                if isinstance(fillers, dict) and fillers
                else "None detected"
            )
            st.markdown(
                f"""
                <div class="swiss-card">
                    {section_label("SPEECH ANALYSIS OBSERVATIONS")}
                    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:0.75rem;margin:0.5rem 0 0.75rem 0;">
                        <div style="border-top:2px solid {NAVY};padding-top:0.35rem;">
                            <div class="surf-section-label">ACTIVE WPM</div>
                            <div class="surf-anton-num" style="font-size:2rem !important;">{speech_summary['avg_active_speaking_wpm']}</div>
                        </div>
                        <div style="border-top:2px solid {NAVY};padding-top:0.35rem;">
                            <div class="surf-section-label">PAUSES (&ge;1S)</div>
                            <div class="surf-anton-num" style="font-size:2rem !important;">{speech_summary['significant_pause_count']}</div>
                        </div>
                        <div style="border-top:2px solid {NAVY};padding-top:0.35rem;">
                            <div class="surf-section-label">FILLERS</div>
                            <div class="surf-anton-num" style="font-size:2rem !important;">{speech_summary['total_fillers']}</div>
                        </div>
                    </div>
                    <div style="font-size:0.86rem;line-height:1.55;">
                        <strong>SPOKEN TURNS:</strong> {speech_summary['spoken_turns']} ·
                        <strong>DURATION:</strong> {speech_summary['total_duration_seconds']}s ·
                        <strong>OVERALL PACE:</strong> {speech_summary['avg_overall_wpm']} WPM<br>
                        <strong>FILLER DETAIL:</strong> {html.escape(filler_str)} ·
                        <strong>STT ENGINE:</strong> {html.escape(', '.join(speech_summary['engines_used']))}
                    </div>
                    <div style="font-size:0.78rem;border-top:1px solid {NAVY_RULE_30};padding-top:0.4rem;margin-top:0.45rem;">
                        {html.escape(str(speech_summary['limitation_notice']))}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    with vis_col:
        if vision_summary is None:
            st.markdown(
                f"""
                <div class="swiss-card">
                    {section_label("VISUAL PRESENTATION OBSERVATIONS")}
                    <p class="swiss-body" style="font-size:0.88rem;margin:0;">
                        No opt-in camera snapshots were captured in this session.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="swiss-card">
                    {section_label("VISUAL PRESENTATION OBSERVATIONS")}
                    <div style="font-size:0.86rem;line-height:1.55;">
                        <strong>SNAPSHOTS ANALYSED:</strong> {vision_summary['snapshots_analyzed']} ·
                        <strong>FACE VISIBLE:</strong> {vision_summary['face_visible_snapshots']} ·
                        <strong>CENTERED:</strong> {vision_summary['centered_snapshots']}<br>
                        <strong>DETECTOR:</strong> {html.escape(', '.join(vision_summary['detectors_used']))}<br>
                        <strong>CAMERA FACING:</strong> {html.escape(str(vision_summary['latest_facing_observation']))}<br>
                        <strong>POSTURE:</strong> {html.escape(str(vision_summary['latest_posture_observation']))}
                    </div>
                    <div style="font-size:0.78rem;border-top:1px solid {NAVY_RULE_30};padding-top:0.4rem;margin-top:0.45rem;">
                        {html.escape(str(vision_summary['limitation_notice']))}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    topics_html = "".join(f"<li>{html.escape(t)}</li>" for t in recommended_topics)
    steps_html = "".join(f"<li>{html.escape(n)}</li>" for n in next_steps)
    st.markdown(
        f"""
        <div class="surf-navy-panel">
            <div class="surf-panel-muted">RECOMMENDED TOPICS &amp; NEXT STEPS</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1.25rem;margin-top:0.65rem;">
                <div>
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;color:{TANGERINE};">STUDY TOPICS</div>
                    <ul style="padding-left:1.15rem;margin-top:0.4rem;">{topics_html}</ul>
                </div>
                <div>
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;color:{TANGERINE};">NEXT PRACTICE ACTIONS</div>
                    <ul style="padding-left:1.15rem;margin-top:0.4rem;">{steps_html}</ul>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(wave_footer(), unsafe_allow_html=True)


def _render_sample_report_preview() -> None:
    """Render the clearly labelled sample report when no real sessions exist yet."""
    report = SAMPLE_REPORT
    render_page_header(
        "06",
        "INTERVIEW PERFORMANCE REPORT",
        f"{report.role_title} · {report.category} · {report.date_label}",
        accent_subtitle="SAMPLE PREVIEW",
    )
    render_sample_banner("SAMPLE PERFORMANCE REPORT — PREVIEW")

    c_score, c_summary, c_sun = st.columns([3, 6, 3], gap="large")
    with c_score:
        st.markdown(
            f"""
            <div class="surf-navy-panel" style="height:100%;">
                <div class="surf-panel-muted">OVERALL RUBRIC SCORE</div>
                <div style="font-family:{FONT_DISPLAY};font-size:3.25rem;line-height:1;margin:0.4rem 0;color:{TANGERINE};">
                    {report.overall_score:.1f} <span style="font-size:1.3rem;color:{SAND};">/ 5.0</span>
                </div>
                <div style="font-size:0.82rem;color:{MUTED_ON_NAVY};margin-top:0.55rem;">
                    Mean across 6 structured criteria. Indicative coaching metric—not a scientific pass/fail score.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c_summary:
        st.markdown(
            f"""
            <div class="swiss-card" style="height:100%;">
                {section_label("EXECUTIVE SUMMARY")}
                <p class="swiss-body" style="margin-top:0.35rem;">{html.escape(report.summary)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c_sun:
        st.markdown(
            f'<div style="display:flex;justify-content:center;align-items:center;">'
            f'{score_sun(report.overall_score, caption="SAMPLE SCORE")}</div>',
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    st.markdown(section_label("EXPLAINABLE CRITERIA BREAKDOWN"), unsafe_allow_html=True)
    criteria_rows = ""
    for criterion, val in report.criteria_averages.items():
        criteria_rows += (
            f"<tr>"
            f"<td style='width:34%;'><strong>{html.escape(criterion)}</strong></td>"
            f"<td style='width:18%;'><strong>{val:.1f} / 5.0</strong></td>"
            f"<td>{score_blocks(val)}</td>"
            f"</tr>"
        )
    st.markdown(
        f"""
        <table class="swiss-table" style="margin-bottom:1.5rem;">
            <thead><tr><th>CRITERION</th><th>SCORE</th><th>BLOCKS (1–5)</th></tr></thead>
            <tbody>{criteria_rows}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )

    s_col, i_col = st.columns(2, gap="large")
    with s_col:
        items_html = "".join(f"<li style='margin-bottom:0.45rem;'>{html.escape(s)}</li>" for s in report.strengths)
        st.markdown(
            f"""
            <div class="swiss-card">
                {section_label("KEY STRENGTHS")}
                <ul style="padding-left:1.15rem;margin:0.5rem 0 0 0;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with i_col:
        items_html = "".join(f"<li style='margin-bottom:0.45rem;'>{html.escape(i)}</li>" for i in report.improvements)
        st.markdown(
            f"""
            <div class="swiss-card-muted">
                {section_label("AREAS FOR IMPROVEMENT")}
                <ul style="padding-left:1.15rem;margin:0.5rem 0 0 0;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    st.markdown(section_label("QUESTION-WISE FEEDBACK"), unsafe_allow_html=True)
    for turn in report.turns:
        badge = (
            render_status_badge("FOLLOW-UP", "accent")
            if turn.is_followup
            else render_status_badge("CORE QUESTION", "black")
        )
        score_summary = " · ".join(f"{k}: {v:.1f}" for k, v in turn.scores.items())
        st.markdown(
            f"""
            <div class="swiss-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;flex-wrap:wrap;gap:0.5rem;">
                    <span class="swiss-label">Q{turn.turn_number:02d} // {html.escape(turn.topic)}</span>
                    {badge}
                </div>
                <div class="surf-navy-panel" style="padding:0.9rem 1.1rem;margin-bottom:0.75rem;">
                    <div style="font-weight:700;color:{SAND};margin-bottom:0.4rem;">{html.escape(turn.question)}</div>
                    <div style="font-size:0.88rem;color:{SAND};border-top:1px solid rgba(232,220,190,0.3);padding-top:0.4rem;">
                        <strong>YOUR RESPONSE EXCERPT:</strong> {html.escape(turn.answer_excerpt)}
                    </div>
                </div>
                <div style="font-size:0.82rem;margin-bottom:0.5rem;"><strong>RUBRIC:</strong> {html.escape(score_summary)}</div>
                <div style="font-size:0.9rem;margin-bottom:0.35rem;"><strong>STRENGTH:</strong> {html.escape(turn.strengths)}</div>
                <div style="font-size:0.9rem;margin-bottom:0.35rem;"><strong>IMPROVEMENT:</strong> {html.escape(turn.improvement)}</div>
                <div style="font-size:0.9rem;"><strong>SUGGESTED STRUCTURE:</strong> {html.escape(turn.example_structure)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    sp_col, vis_col = st.columns(2, gap="large")
    with sp_col:
        sp_rows = "".join(
            f"<div style='margin-bottom:0.45rem;font-size:0.88rem;'><strong>{html.escape(k)}:</strong> {html.escape(v)}</div>"
            for k, v in report.speech_observations.items()
        )
        st.markdown(
            f"""
            <div class="swiss-card">
                {section_label("SPEECH ANALYSIS OBSERVATIONS")}
                {sp_rows}
            </div>
            """,
            unsafe_allow_html=True,
        )
    with vis_col:
        vis_rows = "".join(
            f"<div style='margin-bottom:0.45rem;font-size:0.88rem;'><strong>{html.escape(k)}:</strong> {html.escape(v)}</div>"
            for k, v in report.vision_observations.items()
        )
        st.markdown(
            f"""
            <div class="swiss-card">
                {section_label("VISUAL PRESENTATION OBSERVATIONS")}
                {vis_rows}
            </div>
            """,
            unsafe_allow_html=True,
        )

    topics_html = "".join(f"<li>{html.escape(t)}</li>" for t in report.recommended_topics)
    steps_html = "".join(f"<li>{html.escape(n)}</li>" for n in report.next_steps)
    st.markdown(
        f"""
        <div class="surf-navy-panel">
            <div class="surf-panel-muted">RECOMMENDED TOPICS &amp; NEXT STEPS</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1.25rem;margin-top:0.5rem;">
                <div>
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;color:{TANGERINE};">STUDY TOPICS</div>
                    <ul style="padding-left:1.15rem;margin-top:0.4rem;">{topics_html}</ul>
                </div>
                <div>
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;color:{TANGERINE};">NEXT PRACTICE ACTIONS</div>
                    <ul style="padding-left:1.15rem;margin-top:0.4rem;">{steps_html}</ul>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(wave_footer(), unsafe_allow_html=True)
