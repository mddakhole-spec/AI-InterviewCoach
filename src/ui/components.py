"""Reusable Swiss UI components and sidebar navigation."""

from __future__ import annotations

import html

import streamlit as st

from src.db.models import InterviewTurn, User
from src.services.evaluation_service import EvaluationService, PersistedTurnEvaluation
from src.services.speech_service import SpeechMetrics, SpeechService
from src.services.vision_service import VisionMetrics, VisionService
from src.ui.theme import (
    FONT_DISPLAY,
    MUTED,
    MUTED_ON_NAVY,
    NAVY,
    NAVY_RULE_30,
    SAND,
    SAND_DARK,
    SAND_LIGHT,
    TANGERINE,
    TANGERINE_TEXT,
)
from src.utils.icons import lucide_icon

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("dashboard", "DASHBOARD", "layout-grid"),
    ("setup", "NEW INTERVIEW", "play"),
    ("workspace", "WORKSPACE", "mic"),
    ("report", "LATEST REPORT", "file-text"),
    ("analytics", "ANALYTICS", "bar-chart"),
    ("settings", "SETTINGS", "settings"),
]


def section_label(text: str) -> str:
    """Return escaped uppercase muted section label HTML."""
    return f'<div class="surf-section-label">{html.escape(text)}</div>'


def sticker(text: str) -> str:
    """Return escaped ~88px rotated tangerine sticker badge."""
    return f'<div class="surf-sticker">{html.escape(text)}</div>'


def score_blocks(score: float, max_score: int = 5) -> str:
    """Return a 5-block navy score bar on sand-dark tracks (no semantic red/green/amber)."""
    filled = max(0, min(max_score, int(round(score))))
    blocks = []
    for idx in range(max_score):
        cls = "surf-score-block surf-score-block-filled" if idx < filled else "surf-score-block"
        blocks.append(f'<span class="{cls}"></span>')
    return (
        f'<span class="surf-score-blocks" role="img" '
        f'aria-label="Score {score:.1f} out of {max_score}">'
        + "".join(blocks)
        + "</span>"
    )


def nav_bar(active: str) -> str:
    """Return full-width navy editorial masthead matching active screen state."""
    pills = []
    for key, label, _icon in NAV_ITEMS:
        cls = "surf-nav-item surf-nav-item-active" if key == active else "surf-nav-item"
        pills.append(f'<span class="{cls}">{html.escape(label)}</span>')
    return (
        f'<div class="surf-navbar">'
        f'<div class="surf-logo">'
        f'<span style="color:{TANGERINE};">INTERVIEW</span>'
        f'<span style="color:{SAND};">IQ</span>'
        f'</div>'
        f'<div class="surf-nav-links">{"".join(pills)}</div>'
        f'</div>'
    )


def score_sun(score: float | None, caption: str = "AVG SCORE") -> str:
    """Return inline Score Sun SVG (tangerine circle, sand horizontal stripes, Anton navy numeral)."""
    display_val = f"{score:.1f}" if score is not None else "—"
    aria = f"{caption}: {display_val} out of 5.0"
    safe_cap = html.escape(caption.upper())
    return (
        f'<svg viewBox="0 0 180 180" width="168" height="168" role="img" aria-label="{html.escape(aria)}" '
        f'style="display:block;max-width:100%;height:auto;">'
        f'<defs><clipPath id="sunCircleClip"><circle cx="90" cy="90" r="82"/></clipPath></defs>'
        f'<circle cx="90" cy="90" r="82" fill="{TANGERINE}" stroke="{NAVY}" stroke-width="3"/>'
        f'<g clip-path="url(#sunCircleClip)">'
        f'<rect x="0" y="106" width="180" height="4" fill="{SAND}"/>'
        f'<rect x="0" y="118" width="180" height="6" fill="{SAND}"/>'
        f'<rect x="0" y="132" width="180" height="9" fill="{SAND}"/>'
        f'<rect x="0" y="150" width="180" height="14" fill="{SAND}"/>'
        f'</g>'
        f'<text x="90" y="34" text-anchor="middle" fill="{NAVY}" '
        f'font-family="Inter, sans-serif" font-size="10" font-weight="700" letter-spacing="1.6">{safe_cap}</text>'
        f'<text x="90" y="91" text-anchor="middle" fill="{NAVY}" '
        f'font-family="Anton, Impact, sans-serif" font-size="50">{html.escape(display_val)}</text>'
        f'</svg>'
    )


def surfboard_progress(current: int, total: int) -> str:
    """Return wavy navy line SVG with a tilted tangerine surfboard positioned at current/total."""
    safe_total = max(1, int(total))
    ratio = max(0.0, min(1.0, float(current) / float(safe_total)))
    board_x = 30.0 + ratio * 540.0
    return (
        f'<svg viewBox="0 0 600 58" width="100%" height="58" role="img" '
        f'aria-label="Interview progress {current} of {safe_total} core questions" '
        f'style="display:block;overflow:visible;">'
        f'<path d="M 10 34 Q 85 18 160 34 T 310 34 T 460 34 T 590 34" '
        f'fill="none" stroke="{NAVY}" stroke-width="3" stroke-linecap="round"/>'
        f'<g transform="translate({board_x:.1f}, 24) rotate(-14)">'
        f'<ellipse cx="0" cy="0" rx="28" ry="10" fill="{TANGERINE}" stroke="{NAVY}" stroke-width="2.5"/>'
        f'<line x1="-22" y1="0" x2="22" y2="0" stroke="{NAVY}" stroke-width="2.5"/>'
        f'</g>'
        f'</svg>'
    )


def wave_footer() -> str:
    """Return decorative ~56px full-width navy wave footer band with dashed sand wave line."""
    return (
        f'<div style="margin-top:2.25rem;" aria-hidden="true">'
        f'<svg viewBox="0 0 1200 56" preserveAspectRatio="none" width="100%" height="56" '
        f'style="display:block;border-top:2px solid {NAVY};">'
        f'<rect x="0" y="0" width="1200" height="56" fill="{NAVY}"/>'
        f'<path d="M -20 30 Q 130 10 280 30 T 580 30 T 880 30 T 1180 30 T 1480 30" '
        f'fill="none" stroke="{SAND}" stroke-width="2.5" stroke-dasharray="10 8"/>'
        f'</svg>'
        f'</div>'
    )


def render_page_header(
    section_number: str,
    title: str,
    subtitle: str = "",
    accent_subtitle: str = "",
) -> None:
    """Render an editorial two-tone Anton page header with section index."""
    safe_num = html.escape(section_number)
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    accent_html = (
        f'<span class="surf-display-accent" style="font-family:{FONT_DISPLAY};font-size:0.78em;margin-top:0.1rem;">'
        f'{html.escape(accent_subtitle)}</span>'
        if accent_subtitle
        else ""
    )
    sub_html = f'<p class="swiss-body" style="margin:0.55rem 0 0 0;max-width:68ch;">{safe_sub}</p>' if subtitle else ""
    st.markdown(
        f"""
        <div style="border-bottom:2px solid {NAVY};padding-bottom:1rem;margin-bottom:1.5rem;">
            {section_label(f"SECTION {safe_num}")}
            <h1 class="surf-page-title">{safe_title}{accent_html}</h1>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sample_banner(phase_note: str = "SAMPLE DATA — PREVIEW") -> None:
    """Display a clear banner whenever preview sample data is shown."""
    safe_note = html.escape(phase_note)
    icon = lucide_icon("alert-triangle", size=16, color=TANGERINE_TEXT)
    st.markdown(
        f"""
        <div style="background:{SAND_LIGHT};border:2px solid {NAVY};border-left:6px solid {TANGERINE};padding:0.75rem 1rem;margin-bottom:1.25rem;display:flex;align-items:center;gap:0.65rem;">
            {icon}
            <div>
                <span class="swiss-label" style="color:{TANGERINE_TEXT} !important;">{safe_note}</span>
                <span class="swiss-body" style="font-size:0.85rem;margin-left:0.5rem;">
                    Live AI generation, resume parsing, scoring, and audio/vision analysis populate automatically once you record a session.
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, variant: str = "default") -> str:
    """Return HTML for a pill status badge using Surf-Club navy/tangerine/sand tokens."""
    cls = "swiss-badge"
    if variant == "accent":
        cls += " swiss-badge-accent"
    elif variant == "black":
        cls += " swiss-badge-black"
    return f'<span class="{cls}">{html.escape(label)}</span>'


def render_sidebar_nav(active_page: str, user: User) -> str | None:
    """Render the persistent navy sidebar navigation and return target page if clicked."""
    selected_target: str | None = None
    with st.sidebar:
        st.markdown(
            f"""
            <div style="border-bottom:2px solid rgba(232,220,190,0.3);padding-bottom:0.9rem;margin-bottom:1rem;">
                <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{MUTED_ON_NAVY};margin-bottom:0.25rem;">
                    AI INTERVIEW COACH
                </div>
                <div class="surf-logo" style="font-size:1.85rem;">
                    <span style="color:{TANGERINE};">INTERVIEW</span><span style="color:{SAND};">IQ</span>
                </div>
            </div>
            <div style="margin-bottom:1.25rem;padding:0.85rem;border:1.5px solid rgba(232,220,190,0.35);">
                <div style="font-size:10px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{MUTED_ON_NAVY};">
                    SIGNED IN USER
                </div>
                <div style="font-weight:700;font-size:0.95rem;margin-top:0.25rem;color:{SAND};">{html.escape(user.full_name)}</div>
                <div style="font-size:0.78rem;word-break:break-all;color:{MUTED_ON_NAVY};">{html.escape(user.email)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div style="font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{MUTED_ON_NAVY};margin-bottom:0.5rem;">NAVIGATION</div>',
            unsafe_allow_html=True,
        )

        for key, label, _icon in NAV_ITEMS:
            is_active = key == active_page
            btn_type = "primary" if is_active else "secondary"
            if st.button(label, key=f"nav_{key}", use_container_width=True, type=btn_type):
                selected_target = key

        st.markdown('<hr style="border:none;border-top:1px solid rgba(232,220,190,0.28);margin:1rem 0;">', unsafe_allow_html=True)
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
        criteria_rows += (
            f"<tr>"
            f"<td style='width:26%;'><strong>{html.escape(name)}</strong></td>"
            f"<td style='width:14%;'><strong>{score:.1f} / 5.0</strong></td>"
            f"<td style='width:20%;'>{score_blocks(score)}</td>"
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
            f'<div style="background:{SAND};border:1.5px solid {NAVY};padding:0.55rem 0.75rem;margin-bottom:0.8rem;font-size:0.82rem;">'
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
            <div class="surf-navy-panel" style="padding:1rem 1.15rem;margin-bottom:0.85rem;">
                <div style="font-weight:700;font-size:1rem;color:{SAND};margin-bottom:0.45rem;">Q: {html.escape(turn.question_text)}</div>
                <div style="font-size:0.88rem;color:{SAND};border-top:1px solid rgba(232,220,190,0.3);padding-top:0.45rem;">
                    <strong>YOUR ANSWER ({html.escape(turn.answer_mode.upper())}):</strong> {ans_text}
                </div>
            </div>
            {media_notes_html}
            <table class="swiss-table" style="margin-bottom:0.85rem;">
                <thead><tr><th>CRITERION</th><th>SCORE</th><th>BLOCKS</th><th>JUSTIFICATION</th></tr></thead>
                <tbody>{criteria_rows}</tbody>
            </table>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>WHAT WENT WELL:</strong> {html.escape(evaluation.strengths)}</div>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>IMPROVEMENTS:</strong> {html.escape(evaluation.improvements)}</div>
            <div style="font-size:0.88rem;margin-bottom:0.35rem;"><strong>SUGGESTED STRUCTURE:</strong> {html.escape(evaluation.example_structure)}</div>
            <div style="font-size:0.84rem;border-top:1px solid {NAVY_RULE_30};padding-top:0.45rem;margin-top:0.45rem;">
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
            <div style="font-size:0.78rem;border-top:1px solid {NAVY_RULE_30};padding-top:0.35rem;">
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
            <div style="font-size:0.78rem;border-top:1px solid {NAVY_RULE_30};padding-top:0.35rem;">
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
