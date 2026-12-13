"""Screen 1: Landing / Welcome page styled in the Surf-Club editorial theme."""

from __future__ import annotations

import streamlit as st

from src.ui.components import section_label, sticker, wave_footer
from src.ui.theme import (
    FONT_DISPLAY,
    MUTED_ON_NAVY,
    NAVY,
    SAND,
    TANGERINE,
    TANGERINE_TEXT,
    inject_css,
)
from src.utils.icons import lucide_icon


def render_landing_page() -> None:
    """Render the typographic editorial hero, CTAs, and feature architecture."""
    inject_css()

    # Editorial Top Bar
    st.markdown(
        f"""
        <div class="surf-navbar" style="margin-bottom:2rem;">
            <div class="surf-logo">
                <span style="color:{TANGERINE};">INTERVIEW</span><span style="color:{SAND};">IQ</span>
            </div>
            <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{MUTED_ON_NAVY};">
                FOR STUDENTS &amp; FRESHERS
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Asymmetrical Hero Grid (8 cols left / 4 cols right)
    col_hero, col_spec = st.columns([8, 4], gap="large")

    with col_hero:
        st.markdown(
            f"""
            <div class="swiss-card" style="padding:2.25rem 2rem;margin-bottom:1.25rem;">
                {section_label("01 // OBJECTIVE INTERVIEW PREPARATION")}
                <h1 class="surf-display">
                    PRACTICE REAL INTERVIEWS WITH STRUCTURED FEEDBACK.
                    <span class="surf-display-accent">PREPARE WITH CLARITY.</span>
                </h1>
                <p class="swiss-body" style="max-width:58ch;font-size:1.05rem;margin-bottom:0;">
                    Simulate technical, HR, and behavioural interviews tailored to your resume and target job
                    description. Receive explainable rubric evaluations, optional speech pacing observations,
                    and measurable session-by-session progress tracking.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        cta1, cta2, _spacer = st.columns([3, 3, 2])
        with cta1:
            if st.button("START PRACTISING", key="landing_start", type="primary", use_container_width=True):
                st.session_state["page"] = "auth"
                st.rerun()
        with cta2:
            if st.button("EXPLORE FEATURES", key="landing_explore", type="secondary", use_container_width=True):
                st.session_state["show_features_detail"] = not st.session_state.get("show_features_detail", False)

    with col_spec:
        st.markdown(
            f"""
            <div class="surf-navy-panel" style="height:100%;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;">
                    <div class="surf-panel-muted">SYSTEM SPECIFICATION</div>
                    {sticker("6 CRITERIA")}
                </div>
                <hr style="border:none;border-top:1px solid rgba(232,220,190,0.3);margin:0.85rem 0;">
                <div style="margin-bottom:1rem;">
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.4px;color:{TANGERINE};">01 / ADAPTIVE ENGINE</div>
                    <div style="font-size:0.88rem;margin-top:0.2rem;color:{SAND};">
                        Role-specific prompts with contextual follow-up questions.
                    </div>
                </div>
                <div style="margin-bottom:1rem;">
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.4px;color:{TANGERINE};">02 / TRANSPARENT RUBRIC</div>
                    <div style="font-size:0.88rem;margin-top:0.2rem;color:{SAND};">
                        6 explainable criteria—no opaque scores or fabricated advice.
                    </div>
                </div>
                <div>
                    <div style="font-size:11px;font-weight:700;letter-spacing:1.4px;color:{TANGERINE};">03 / PRIVACY BY DESIGN</div>
                    <div style="font-size:0.88rem;margin-top:0.2rem;color:{SAND};">
                        Opt-in audio/camera analysis with full user data deletion.
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # 3-Column Feature Grid
    st.markdown(section_label("02 // CORE CAPABILITIES"), unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3, gap="medium")

    features = [
        (
            "01",
            "AI INTERVIEWER",
            "mic",
            "Supports Technical, HR, and Behavioural interviews with realistic turn pacing and follow-up probes.",
        ),
        (
            "02",
            "RESUME & JD ALIGNMENT",
            "file-text",
            "Extracts skills and projects from PDF/DOCX resumes and identifies honest gaps against job descriptions.",
        ),
        (
            "03",
            "ANALYTICS & REPORTS",
            "bar-chart",
            "Generates question-wise critiques, improved answer structures, and clear progress trend charts.",
        ),
    ]

    for col, (idx, title, icon_name, desc) in zip((c1, c2, c3), features):
        with col:
            icon_svg = lucide_icon(icon_name, size=20, color=NAVY)
            st.markdown(
                f"""
                <div class="swiss-card" style="min-height:190px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.8rem;">
                        <span style="font-family:{FONT_DISPLAY};font-size:1.25rem;color:{TANGERINE_TEXT};">{idx}</span>
                        {icon_svg}
                    </div>
                    <div style="font-family:{FONT_DISPLAY};font-size:1.35rem;letter-spacing:0.015em;text-transform:uppercase;margin-bottom:0.45rem;color:{NAVY};">
                        {title}
                    </div>
                    <p class="swiss-body" style="font-size:0.92rem;margin:0;">{desc}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    if st.session_state.get("show_features_detail", False):
        st.markdown(
            f"""
            <div class="swiss-card-muted">
                {section_label("DETAILED MODULE MATRIX")}
                <table class="swiss-table">
                    <thead>
                        <tr>
                            <th>MODULE</th>
                            <th>PURPOSE</th>
                            <th>ETHICAL &amp; PRIVACY GUARDRAIL</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td><strong>Answer Evaluation</strong></td>
                            <td>Evaluates relevance, clarity, structure, completeness, technical depth, and communication.</td>
                            <td>Never rewards fabricated qualifications or invented metrics.</td>
                        </tr>
                        <tr>
                            <td><strong>Speech Analysis (Opt-In)</strong></td>
                            <td>Measures words per minute, filler words, response duration, and notable pauses.</td>
                            <td>Explicitly labelled as mechanical pacing only—not a measure of ability.</td>
                        </tr>
                        <tr>
                            <td><strong>Visual Framing (Opt-In)</strong></td>
                            <td>Checks frame presence, posture alignment, and camera-facing orientation.</td>
                            <td>Never infers emotion, personality, honesty, or employability.</td>
                        </tr>
                    </tbody>
                </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(wave_footer(), unsafe_allow_html=True)
