"""Reusable Swiss UI components and sidebar navigation."""

from __future__ import annotations

import html

import streamlit as st

from src.db.models import InterviewTurn, User
from src.services.evaluation_service import EvaluationService, PersistedTurnEvaluation
from src.services.speech_service import SpeechMetrics, SpeechService
from src.services.vision_service import VisionMetrics, VisionService
from src.utils.icons import lucide_icon

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("dashboard", "DASHBOARD", "layout-grid"),
    ("setup", "NEW INTERVIEW", "play"),
    ("workspace", "WORKSPACE", "mic"),
    ("report", "LATEST REPORT", "file-text"),
    ("analytics", "ANALYTICS", "bar-chart"),
    ("settings", "SETTINGS", "settings"),
]


def render_page_header(section_number: str, title: str, subtitle: str = "") -> None:
    """Render an uppercase Swiss page header with section index in Swiss Red."""
    safe_num = html.escape(section_number)
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    sub_html = f'<p class="swiss-body" style="margin:0.5rem 0 0 0;max-width:68ch;">{safe_sub}</p>' if subtitle else ""
    st.markdown(
        f"""
        <div style="border-bottom:2px solid #000000;padding-bottom:1rem;margin-bottom:1.5rem;">
            <div class="swiss-kicker">SECTION {safe_num}</div>
            <h1 class="swiss-page-title">{safe_title}</h1>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sample_banner(phase_note: str = "SAMPLE DATA — PHASE 1 UI PREVIEW") -> None:
    """Display an unambiguous Swiss banner whenever preview sample data is shown."""
    safe_note = html.escape(phase_note)
    icon = lucide_icon("alert-triangle", size=16, color="#FF3000")
    st.markdown(
        f"""
        <div class="swiss-diag-bg" style="border:1.5px solid #000000;border-left:5px solid #FF3000;padding:0.75rem 1rem;margin-bottom:1.25rem;display:flex;align-items:center;gap:0.65rem;">
            {icon}
            <div>
                <span class="swiss-label" style="color:#FF3000;">{safe_note}</span>
                <span class="swiss-body" style="font-size:0.85rem;margin-left:0.5rem;">
                    Live AI generation, resume parsing, scoring, and audio/vision analysis connect in Phases 2–6.
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, variant: str = "default") -> str:
    """Return HTML for a rectangular Swiss status badge."""
    cls = "swiss-badge"
    if variant == "accent":
        cls += " swiss-badge-accent"
    elif variant == "black":
        cls += " swiss-badge-black"
    return f'<span class="{cls}">{html.escape(label)}</span>'


def render_sidebar_nav(active_page: str, user: User) -> str | None:
    """Render the persistent Swiss sidebar navigation and return target page if clicked."""
    selected_target: str | None = None
    with st.sidebar:
        st.markdown(
            f"""
            <div style="border-bottom:2px solid #000000;padding-bottom:0.9rem;margin-bottom:1rem;">
                <div class="swiss-kicker" style="margin-bottom:0.2rem;">SWISS EDITION // V1.0</div>
                <div style="font-size:1.15rem;font-weight:900;letter-spacing:-0.01em;text-transform:uppercase;">
                    AI INTERVIEW COACH
                </div>
            </div>
            <div style="margin-bottom:1.25rem;padding:0.75rem;background:#FFFFFF;border:1px solid #000000;">
                <div class="swiss-label" style="font-size:0.68rem;">SIGNED IN USER</div>
                <div style="font-weight:700;font-size:0.9rem;margin-top:0.2rem;">{html.escape(user.full_name)}</div>
                <div style="font-size:0.78rem;word-break:break-all;">{html.escape(user.email)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="swiss-label" style="margin-bottom:0.5rem;">NAVIGATION</div>', unsafe_allow_html=True)

        for key, label, _icon in NAV_ITEMS:
            is_active = key == active_page
            prefix = "■ " if is_active else ""
            btn_type = "primary" if is_active else "secondary"
            if st.button(f"{prefix}{label}", key=f"nav_{key}", use_container_width=True, type=btn_type):
                selected_target = key

        st.markdown('<hr class="swiss-rule-thin">', unsafe_allow_html=True)
        if st.button("SIGN OUT", key="nav_sign_out", use_container_width=True, type="secondary"):
            selected_target = "sign_out"

    return selected_target


def render_turn_evaluation_card(
    turn: InterviewTurn,
    evaluation: PersistedTurnEvaluation,
) -> None:
    """Render a Swiss-styled question-wise evaluation card with 6 rubric criteria."""
    q_badge = (
        render_status_badge("FOLLOW-UP", "accent")
        if turn.is_followup
        else render_status_badge("CORE QUESTION", "black")
    )
    mode_badge = (
        render_status_badge("LOCAL FALLBACK", "accent")
        if evaluation.engine_mode == "fallback"
        else render_status_badge("GEMINI AI", "black")
    )

    criteria_rows = ""
    for name, score in evaluation.criteria_scores.items():
        just = evaluation.criteria_justifications.get(name, "")
        pct = min(100, max(0, int((score / 5.0) * 100)))
        criteria_rows += (
            f"<tr>"
            f"<td style='width:26%;'><strong>{html.escape(name)}</strong></td>"
            f"<td style='width:14%;'><strong>{score:.1f} / 5.0</strong></td>"
            f"<td style='width:20%;'>"
            f"<div style='width:100%;height:10px;background:#F2F2F2;border:1px solid #000000;'>"
            f"<div style='width:{pct}%;height:100%;background:#000000;'></div></div></td>"
            f"<td style='font-size:0.84rem;'>{html.escape(just)}</td>"
            f"</tr>"
        )

    ans_text = html.escape(turn.answer_text) if turn.answer_text.strip() else "<em>No response recorded.</em>"

    media_notes_html = ""
    speech_m = SpeechService.parse_metrics_json(turn.speech_metrics_json)
    vision_m = VisionService.parse_metrics_json(turn.vision_metrics_json)
    if speech_m is not None or vision_m is not None:
        parts: list[str] = []
        if speech_m is not None:
            parts.append(
                f"<strong>SPEECH ({html.escape(speech_m.stt_engine)}):</strong> "
                f"Active {speech_m.active_speaking_wpm:.0f} WPM · Overall {speech_m.overall_wpm:.0f} WPM · "
                f"Pauses: {speech_m.significant_pause_count} ({speech_m.total_pause_seconds:.1f}s) · "
                f"Fillers: {speech_m.filler_count}"
            )
        if vision_m is not None:
            parts.append(
                f"<strong>SNAPSHOT ({html.escape(vision_m.detector_used)}):</strong> "
                f"{'Face visible' if vision_m.face_visible else 'Face not detected'} · "
                f"{html.escape(vision_m.horizontal_position)} · {html.escape(vision_m.posture_observation)}"
            )
        media_notes_html = (
            '<div style="background:#FFFFFF;border:1px solid #000000;padding:0.55rem 0.75rem;margin-bottom:0.8rem;font-size:0.82rem;">'
            + "<br>".join(parts)
            + "</div>"
        )

    st.markdown(
        f"""
        <div class="swiss-card" style="margin-bottom:1rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.55rem;flex-wrap:wrap;gap:0.45rem;">
                <span class="swiss-label">TURN #{turn.turn_number:02d} // {html.escape(turn.question_topic)}</span>
                <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                    {mode_badge}{q_badge}
                    {render_status_badge(f"MEAN {evaluation.overall_turn_score:.2f} / 5.00", "default")}
                </div>
            </div>
            <div style="font-weight:700;font-size:1rem;margin-bottom:0.55rem;">Q: {html.escape(turn.question_text)}</div>
            <div style="background:#F2F2F2;border-left:3px solid #000000;padding:0.7rem 0.85rem;margin-bottom:0.85rem;font-size:0.88rem;">
                <strong>YOUR ANSWER ({html.escape(turn.answer_mode.upper())}):</strong> {ans_text}
            </div>
            {media_notes_html}
            <table class="swiss-table" style="margin-bottom:0.85rem;">
                <thead><tr><th>CRITERION</th><th>SCORE</th><th>LEVEL</th><th>JUSTIFICATION</th></tr></thead>
                <tbody>{criteria_rows}</tbody>
            </table>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>WHAT WENT WELL:</strong> {html.escape(evaluation.strengths)}</div>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>IMPROVEMENTS:</strong> {html.escape(evaluation.improvements)}</div>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>SUGGESTED STRUCTURE:</strong> {html.escape(evaluation.example_structure)}</div>
            <div style="font-size:0.84rem;border-top:1px solid #000000;padding-top:0.45rem;margin-top:0.45rem;">
                <strong>SCORING RATIONALE:</strong> {html.escape(evaluation.scoring_rationale)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_speech_metrics_card(metrics: SpeechMetrics) -> None:
    """Render compact Swiss speech delivery metrics card for a recorded answer."""
    fillers_txt = (
        ", ".join(f"{k}: {v}" for k, v in metrics.filler_breakdown.items())
        if metrics.filler_breakdown
        else "None detected"
    )
    obs_html = "".join(f"<li>{html.escape(item)}</li>" for item in metrics.observations)
    st.markdown(
        f"""
        <div class="swiss-card" style="padding:0.9rem 1rem;margin-top:0.5rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;flex-wrap:wrap;gap:0.4rem;">
                <span class="swiss-kicker" style="margin:0;">SPEECH DELIVERY METRICS</span>
                {render_status_badge(metrics.stt_engine.upper(), "black")}
            </div>
            <div style="font-size:0.83rem;line-height:1.55;">
                <strong>OVERALL RATE:</strong> {metrics.overall_wpm:.1f} WPM ·
                <strong>ACTIVE RATE:</strong> {metrics.active_speaking_wpm:.1f} WPM<br>
                <strong>DURATION:</strong> {metrics.total_duration_seconds:.1f}s total ({metrics.active_speaking_seconds:.1f}s active) ·
                <strong>PAUSES (&ge;1.0s):</strong> {metrics.significant_pause_count} ({metrics.total_pause_seconds:.1f}s)<br>
                <strong>FILLERS:</strong> {metrics.filler_count} ({html.escape(fillers_txt)})
            </div>
            <ul style="padding-left:1.1rem;margin:0.45rem 0 0.45rem 0;font-size:0.82rem;">{obs_html}</ul>
            <div style="font-size:0.78rem;border-top:1px solid #000000;padding-top:0.35rem;">
                {html.escape(metrics.limitation_notice)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_vision_metrics_card(metrics: VisionMetrics) -> None:
    """Render compact Swiss snapshot framing/posture observation card."""
    badge = (
        render_status_badge("MEDIAPIPE TASKS", "black")
        if metrics.detector_used == "mediapipe_tasks"
        else render_status_badge("OPENCV HAAR FALLBACK", "accent")
    )
    recs_html = "".join(f"<li>{html.escape(r)}</li>" for r in metrics.recommendations)
    st.markdown(
        f"""
        <div class="swiss-card" style="padding:0.9rem 1rem;margin-top:0.5rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;flex-wrap:wrap;gap:0.4rem;">
                <span class="swiss-kicker" style="margin:0;">SNAPSHOT FRAMING CHECK</span>
                {badge}
            </div>
            <div style="font-size:0.83rem;line-height:1.55;">
                <strong>FACE VISIBLE:</strong> {'Yes' if metrics.face_visible else 'No'} ·
                <strong>POSITION:</strong> {html.escape(metrics.horizontal_position)} / {html.escape(metrics.vertical_position)}<br>
                <strong>DISTANCE:</strong> {html.escape(metrics.distance_framing)} ·
                <strong>FACING:</strong> {html.escape(metrics.camera_facing)}<br>
                <strong>POSTURE:</strong> {html.escape(metrics.posture_observation)}
            </div>
            <ul style="padding-left:1.1rem;margin:0.45rem 0 0.45rem 0;font-size:0.82rem;">{recs_html}</ul>
            <div style="font-size:0.78rem;border-top:1px solid #000000;padding-top:0.35rem;">
                {html.escape(metrics.limitation_notice)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_evaluation_controls(
    session_id: int,
    user_id: int,
    turns: list[InterviewTurn],
    evaluation_service: EvaluationService,
    gemini_configured: bool,
    key_prefix: str,
) -> None:
    """Render manual evaluation / re-evaluation triggers with confirmation and fallback toggle."""
    answered_turns = [t for t in turns if t.answer_text.strip()]
    if not answered_turns:
        st.info("Answer at least one question before running answer evaluation.")
        return

    evaluated_count = sum(
        1 for t in answered_turns if EvaluationService.parse_turn_evaluation(t.evaluation_json) is not None
    )
    pending_count = len(answered_turns) - evaluated_count

    eval_flash = st.session_state.pop(f"{key_prefix}_eval_flash", None)
    if eval_flash:
        st.info(eval_flash)

    allow_fallback = st.checkbox(
        "Use Local Fallback Heuristic Evaluation if Gemini API is unconfigured or unavailable",
        value=not gemini_configured,
        key=f"{key_prefix}_eval_fallback_{session_id}",
        help="Offline heuristic fallback checks structure and relevance cues only—not semantic AI judgment.",
    )

    confirm_key = f"{key_prefix}_confirm_eval_{session_id}"
    reeval_confirm_key = f"{key_prefix}_confirm_reeval_{session_id}"

    if pending_count > 0:
        if st.button(
            f"EVALUATE SESSION ANSWERS ({pending_count} PENDING)",
            key=f"{key_prefix}_btn_eval_{session_id}",
            type="primary",
        ):
            st.session_state[confirm_key] = True

        if st.session_state.get(confirm_key, False):
            st.warning(
                f"Confirm evaluating {pending_count} answered question(s)?"
                + (f" ({evaluated_count} already evaluated turn(s) will be preserved.)" if evaluated_count else "")
            )
            c_yes, c_no = st.columns(2)
            with c_yes:
                if st.button(
                    "CONFIRM & RUN EVALUATION",
                    key=f"{key_prefix}_confirm_yes_{session_id}",
                    type="primary",
                    use_container_width=True,
                ):
                    with st.spinner("Evaluating answered responses..."):
                        res = evaluation_service.evaluate_session(
                            session_id=session_id,
                            user_id=user_id,
                            allow_fallback=allow_fallback,
                            force_reevaluate=False,
                        )
                    st.session_state[confirm_key] = False
                    if res.success:
                        st.session_state[f"{key_prefix}_eval_flash"] = res.message
                        st.rerun()
                    else:
                        st.error(res.message)
            with c_no:
                if st.button(
                    "CANCEL",
                    key=f"{key_prefix}_confirm_no_{session_id}",
                    type="secondary",
                    use_container_width=True,
                ):
                    st.session_state[confirm_key] = False
                    st.rerun()
    else:
        st.markdown(
            f'<div style="margin-bottom:0.6rem;">{render_status_badge(f"ALL {evaluated_count} ANSWERED TURNS EVALUATED", "black")}</div>',
            unsafe_allow_html=True,
        )
        if st.button(
            "RE-EVALUATE ALL ANSWERS",
            key=f"{key_prefix}_btn_reeval_{session_id}",
            type="secondary",
        ):
            st.session_state[reeval_confirm_key] = True

        if st.session_state.get(reeval_confirm_key, False):
            st.warning(
                f"Re-evaluating will overwrite existing saved scores for all {len(answered_turns)} answered question(s)."
            )
            r_yes, r_no = st.columns(2)
            with r_yes:
                if st.button(
                    "CONFIRM RE-EVALUATION",
                    key=f"{key_prefix}_reeval_yes_{session_id}",
                    type="primary",
                    use_container_width=True,
                ):
                    with st.spinner("Re-evaluating all answered responses..."):
                        res = evaluation_service.evaluate_session(
                            session_id=session_id,
                            user_id=user_id,
                            allow_fallback=allow_fallback,
                            force_reevaluate=True,
                        )
                    st.session_state[reeval_confirm_key] = False
                    if res.success:
                        st.session_state[f"{key_prefix}_eval_flash"] = res.message
                        st.rerun()
                    else:
                        st.error(res.message)
            with r_no:
                if st.button(
                    "KEEP EXISTING EVALUATIONS",
                    key=f"{key_prefix}_reeval_no_{session_id}",
                    type="secondary",
                    use_container_width=True,
                ):
                    st.session_state[reeval_confirm_key] = False
                    st.rerun()
