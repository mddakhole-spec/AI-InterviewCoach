"""Screen 1: Landing / Welcome page following Swiss International Style."""

from __future__ import annotations

import streamlit as st

from src.utils.icons import lucide_icon


def render_landing_page() -> None:
    """Render the typographic Swiss hero, CTAs, and feature architecture."""
    # Top masthead
    st.markdown(
        """
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #000000;padding-bottom:0.85rem;margin-bottom:2rem;">
            <div style="font-weight:900;font-size:1rem;letter-spacing:0.06em;text-transform:uppercase;">
                AI INTERVIEW COACH <span style="color:#FF3000;">// 01</span>
            </div>
            <div class="swiss-label">FOR STUDENTS &amp; FRESHERS</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Asymmetrical Hero Grid (8 cols left / 4 cols right)
    col_hero, col_spec = st.columns([8, 4], gap="large")

    with col_hero:
        st.markdown(
            """
            <div class="swiss-grid-bg" style="border:2px solid #000000;padding:2.25rem 2rem;margin-bottom:1.25rem;">
                <div class="swiss-kicker">01 // OBJECTIVE INTERVIEW PREPARATION</div>
                <h1 class="swiss-hero-title">PRACTICE REAL INTERVIEWS WITH STRUCTURED FEEDBACK.</h1>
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
            """
            <div class="swiss-dot-bg" style="border:2px solid #000000;padding:1.5rem;height:100%;">
                <div class="swiss-kicker">SYSTEM SPECIFICATION</div>
                <hr class="swiss-rule-thin">
                <div style="margin-bottom:1rem;">
                    <div class="swiss-label">01 / ADAPTIVE ENGINE</div>
                    <div class="swiss-body" style="font-size:0.88rem;margin-top:0.2rem;">
                        Role-specific prompts with contextual follow-up questions.
                    </div>
                </div>
                <div style="margin-bottom:1rem;">
                    <div class="swiss-label">02 / TRANSPARENT RUBRIC</div>
                    <div class="swiss-body" style="font-size:0.88rem;margin-top:0.2rem;">
                        6 explainable criteria—no opaque scores or fabricated advice.
                    </div>
                </div>
                <div>
                    <div class="swiss-label">03 / PRIVACY BY DESIGN</div>
                    <div class="swiss-body" style="font-size:0.88rem;margin-top:0.2rem;">
                        Opt-in audio/camera analysis with full user data deletion.
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # 3-Column Feature Grid
    st.markdown('<div class="swiss-kicker">02 // CORE CAPABILITIES</div>', unsafe_allow_html=True)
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
            icon_svg = lucide_icon(icon_name, size=20, color="#FF3000")
            st.markdown(
                f"""
                <div class="swiss-card" style="min-height:190px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.8rem;">
                        <span class="swiss-kicker" style="margin:0;">{idx}</span>
                        {icon_svg}
                    </div>
                    <div style="font-weight:900;font-size:1.05rem;text-transform:uppercase;margin-bottom:0.5rem;">
                        {title}
                    </div>
                    <p class="swiss-body" style="font-size:0.9rem;margin:0;">{desc}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    if st.session_state.get("show_features_detail", False):
        st.markdown(
            """
            <div class="swiss-card-muted">
                <div class="swiss-kicker">DETAILED MODULE MATRIX</div>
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
