"""Screen 4: Interview Setup page with Phase 3 Resume & JD Analysis."""

from __future__ import annotations

import html
import time

import streamlit as st

from config.prompts import JobRequirementsProfile, ResumeJDGapAnalysis, ResumeProfile
from config.settings import Settings
from src.db.models import ResumeRecord, User
from src.db.repositories import ResumeRepository
from src.services.interviewer_service import InterviewerService
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService
from src.ui.components import (
    nav_bar,
    render_page_header,
    render_status_badge,
    section_label,
    sticker,
    wave_footer,
)
from src.ui.theme import (
    FONT_DISPLAY,
    MUTED_ON_NAVY,
    NAVY,
    NAVY_RULE_30,
    SAND,
    TANGERINE,
    inject_css,
)


def render_setup_page(
    user: User,
    settings: Settings,
    interviewer_service: InterviewerService,
    resume_service: ResumeService,
    jd_service: JDService,
    resume_repo: ResumeRepository,
) -> None:
    """Render role config, Resume/JD analysis cards, consent controls, and session launch."""
    inject_css()
    st.markdown(nav_bar("setup"), unsafe_allow_html=True)

    render_page_header(
        "04",
        "INTERVIEW SETUP",
        "Configure your target role, analyse your resume and job description, and launch a personalised session.",
        accent_subtitle="SESSION BRIEF & CALIBRATION",
    )

    key_ok, key_msg = settings.gemini_key_status()
    engine_badge = (
        render_status_badge("GEMINI AI READY", "black")
        if key_ok
        else render_status_badge("API KEY NOT CONFIGURED", "accent")
    )
    st.markdown(
        f"""
        <div class="swiss-card-muted" style="display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;padding:1rem 1.25rem;">
            <div>
                {section_label(f"AI ENGINE STATUS // {settings.gemini_model}")}
                <div class="swiss-body" style="font-size:0.88rem;">{html.escape(key_msg)}</div>
            </div>
            {engine_badge}
        </div>
        """,
        unsafe_allow_html=True,
    )

    left_col, summary_col = st.columns([8, 4], gap="large")

    with left_col:
        # 01 Role & Format (exact widget order: category -> role_title -> difficulty -> duration)
        st.markdown(section_label("01 // ROLE & INTERVIEW FORMAT"), unsafe_allow_html=True)
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            category = st.selectbox(
                "INTERVIEW CATEGORY",
                ["Technical", "HR", "Behavioural", "Mixed (Technical + HR)"],
                key="setup_category",
            )
            role_title = st.text_input(
                "TARGET JOB ROLE",
                value="Junior Python Developer",
                placeholder="e.g. Software Engineering Intern, Data Analyst",
                key="setup_role_title",
            )
        with c2:
            difficulty = st.selectbox(
                "DIFFICULTY LEVEL",
                ["Fresher / Entry Level", "Internship", "Intermediate"],
                key="setup_difficulty",
            )
            duration_minutes = st.select_slider(
                "TARGET DURATION (MINUTES)",
                options=[10, 15, 25],
                value=15,
                key="setup_duration",
            )

        planned_q = interviewer_service.planned_core_questions(duration_minutes)
        st.caption(
            f"Planned structure: {planned_q} core questions plus up to 1 adaptive follow-up probe per topic."
        )

        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

        # 02 Resume & Job Description Analysis (exact order: uploader -> saved_select -> jd_text -> fallback -> analyse_btn)
        st.markdown(section_label("02 // RESUME & JOB DESCRIPTION ANALYSIS (OPTIONAL)"), unsafe_allow_html=True)
        saved_resumes = resume_repo.list_user_resumes(user.id)

        r_col, jd_col = st.columns(2, gap="medium")
        with r_col:
            uploaded_file = st.file_uploader(
                f"UPLOAD RESUME (PDF OR DOCX, MAX {settings.max_resume_mb} MB)",
                type=["pdf", "docx"],
                key="setup_resume_uploader",
            )
            saved_options: dict[str, ResumeRecord | None] = {"None (use new upload or no resume)": None}
            for rec in saved_resumes[:8]:
                saved_options[f"#{rec.id} — {rec.filename} ({rec.created_at[:10]})"] = rec
            selected_saved_label = st.selectbox(
                "OR REUSE A SAVED RESUME",
                options=list(saved_options.keys()),
                key="setup_saved_resume_select",
            )
            selected_saved_resume = saved_options[selected_saved_label]

        with jd_col:
            jd_text = st.text_area(
                "PASTE JOB DESCRIPTION",
                height=155,
                key="setup_jd_text",
                placeholder="Paste required skills, responsibilities, and qualifications here (optional)...",
            )

        allow_fallback = st.checkbox(
            "Use Local Deterministic Fallback if Gemini API is unconfigured or unreachable",
            value=not key_ok,
            key="setup_allow_fallback",
            help="Uses clearly labelled local keyword/rule extraction and offline practice questions instead of failing.",
        )

        if st.button("ANALYSE RESUME & JOB DESCRIPTION", key="setup_analyse_btn", type="secondary"):
            _run_resume_jd_analysis(
                user_id=user.id,
                role_title=role_title,
                uploaded_file=uploaded_file,
                selected_saved_resume=selected_saved_resume,
                jd_text=jd_text,
                max_mb=settings.max_resume_mb,
                allow_fallback=allow_fallback,
                resume_service=resume_service,
                jd_service=jd_service,
            )

        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

        # 03 Recording Consent (exact order: speech_enabled -> camera_enabled)
        st.markdown(section_label("03 // SPEECH & VISUAL ANALYSIS CONSENT (OPTIONAL)"), unsafe_allow_html=True)
        s_col, v_col = st.columns(2, gap="medium")
        with s_col:
            speech_enabled = st.checkbox(
                "Enable Microphone Speech Recording & Analysis (Opt-In)",
                value=user.speech_consent_default,
                key="setup_speech_enabled",
            )
            st.markdown(
                """
                <div class="swiss-card-muted" style="padding:0.85rem;font-size:0.84rem;">
                    <strong>PRIVACY &amp; LIMITATIONS:</strong> Transcribes locally via faster-whisper and deletes
                    raw audio immediately. Measures mechanical pacing (WPM, pauses, fillers) only—never competence or intelligence.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with v_col:
            camera_enabled = st.checkbox(
                "Enable Camera Snapshot Framing Check (Opt-In)",
                value=user.camera_consent_default,
                key="setup_camera_enabled",
            )
            st.markdown(
                """
                <div class="swiss-card-muted" style="padding:0.85rem;font-size:0.84rem;">
                    <strong>PRIVACY &amp; LIMITATIONS:</strong> Snapshot-based framing &amp; basic posture check only
                    (not continuous video). Discards images immediately; never infers emotion, identity, or employability.
                </div>
                """,
                unsafe_allow_html=True,
            )

    with summary_col:
        resume_attached = "Uploaded" if uploaded_file is not None else ("Saved CV" if selected_saved_resume is not None else "Optional")
        jd_attached = "Provided" if jd_text.strip() else "Optional"
        short_diff = difficulty.split("/")[0].strip()
        st.markdown(
            f"""
            <div class="surf-navy-panel">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;">
                    <div>
                        <div class="surf-panel-muted">SESSION SUMMARY</div>
                        <div style="font-family:{FONT_DISPLAY};font-size:1.85rem;line-height:1.05;color:{SAND};margin-top:0.35rem;">
                            {html.escape(role_title.strip() or "TARGET ROLE")}
                        </div>
                    </div>
                    {sticker(short_diff)}
                </div>
                <hr style="border:none;border-top:1px solid rgba(232,220,190,0.3);margin:1rem 0;">
                <div style="font-size:0.88rem;line-height:1.65;color:{SAND};">
                    <span style="color:{MUTED_ON_NAVY};">CATEGORY:</span> <strong>{html.escape(category)}</strong><br>
                    <span style="color:{MUTED_ON_NAVY};">DURATION:</span> <strong>{duration_minutes} MIN ({planned_q} CORE QUESTIONS)</strong><br>
                    <span style="color:{MUTED_ON_NAVY};">RESUME:</span> <strong>{html.escape(resume_attached)}</strong> ·
                    <span style="color:{MUTED_ON_NAVY};">JD:</span> <strong>{html.escape(jd_attached)}</strong><br>
                    <span style="color:{MUTED_ON_NAVY};">SPEECH:</span> <strong>{"ON" if speech_enabled else "OFF"}</strong> ·
                    <span style="color:{MUTED_ON_NAVY};">CAMERA:</span> <strong>{"ON" if camera_enabled else "OFF"}</strong><br>
                    <span style="color:{MUTED_ON_NAVY};">ENGINE:</span> <strong>{"LOCAL FALLBACK OK" if allow_fallback else "GEMINI LIVE ONLY"}</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        launch_clicked = st.button("START AI INTERVIEW", key="setup_launch_btn", type="primary", use_container_width=True)

    _render_analysis_results()

    if launch_clicked:
        # Ensure any newly uploaded resume or pasted JD is analysed before starting
        needs_analysis = (
            (uploaded_file is not None and st.session_state.get("p3_source_name") != uploaded_file.name)
            or (selected_saved_resume is not None and st.session_state.get("p3_resume_id") != selected_saved_resume.id and uploaded_file is None)
            or (bool(jd_text.strip()) and st.session_state.get("p3_jd_source") != jd_text.strip())
        )
        if needs_analysis:
            ok_analysis = _run_resume_jd_analysis(
                user_id=user.id,
                role_title=role_title,
                uploaded_file=uploaded_file,
                selected_saved_resume=selected_saved_resume,
                jd_text=jd_text,
                max_mb=settings.max_resume_mb,
                allow_fallback=allow_fallback,
                resume_service=resume_service,
                jd_service=jd_service,
            )
            if not ok_analysis:
                return

        resume_profile: ResumeProfile | None = st.session_state.get("p3_resume_profile")
        jd_profile: JobRequirementsProfile | None = st.session_state.get("p3_jd_profile")
        gap_analysis: ResumeJDGapAnalysis | None = st.session_state.get("p3_gap_analysis")

        resume_ctx, jd_ctx = JDService.format_personalisation_context(
            resume_profile=resume_profile,
            jd_profile=jd_profile,
            gap_analysis=gap_analysis,
        )
        gap_json = gap_analysis.model_dump_json() if gap_analysis is not None else "{}"
        resume_id = st.session_state.get("p3_resume_id")

        with st.spinner("Generating opening personalised interview question..."):
            result = interviewer_service.start_interview(
                user_id=user.id,
                role_title=role_title,
                category=category,
                difficulty=difficulty,
                duration_minutes=duration_minutes,
                jd_text=jd_text,
                resume_id=resume_id,
                resume_context=resume_ctx,
                jd_context=jd_ctx,
                jd_gap_json=gap_json,
                speech_enabled=speech_enabled,
                camera_enabled=camera_enabled,
                allow_fallback=allow_fallback,
            )

        if not result.success or result.session is None:
            st.error(result.message)
        else:
            st.session_state["active_session_id"] = result.session.id
            st.session_state["workspace_engine_mode"] = result.engine_mode
            st.session_state["workspace_allow_fallback"] = allow_fallback
            st.session_state["workspace_notice"] = result.message
            st.session_state["workspace_recording"] = False
            st.session_state["turn_started_at"] = time.monotonic()
            st.session_state["page"] = "workspace"
            st.rerun()


def _run_resume_jd_analysis(
    user_id: int,
    role_title: str,
    uploaded_file,
    selected_saved_resume: ResumeRecord | None,
    jd_text: str,
    max_mb: int,
    allow_fallback: bool,
    resume_service: ResumeService,
    jd_service: JDService,
) -> bool:
    """Validate and run resume extraction, JD parsing, and gap comparison."""
    if uploaded_file is None and selected_saved_resume is None and not jd_text.strip():
        st.warning("Upload a resume or paste a job description first to run analysis.")
        return False

    resume_profile: ResumeProfile | None = None
    resume_id: int | None = None
    resume_mode = ""

    if uploaded_file is not None:
        with st.spinner("Validating and analysing uploaded resume..."):
            res = resume_service.analyze_resume(
                user_id=user_id,
                filename=uploaded_file.name,
                file_bytes=uploaded_file.getvalue(),
                max_mb=max_mb,
                allow_fallback=allow_fallback,
            )
        if not res.success or res.profile is None or res.record is None:
            st.error(res.message)
            return False
        resume_profile = res.profile
        resume_id = res.record.id
        resume_mode = res.engine_mode
        st.session_state["p3_source_name"] = uploaded_file.name
        st.session_state["p3_resume_notice"] = res.message
    elif selected_saved_resume is not None:
        resume_profile = ResumeService.parse_profile_json(selected_saved_resume.parsed_profile_json)
        resume_id = selected_saved_resume.id
        resume_mode = "saved"
        st.session_state["p3_source_name"] = selected_saved_resume.filename
        st.session_state["p3_resume_notice"] = f"Loaded saved resume #{selected_saved_resume.id}."

    st.session_state["p3_resume_profile"] = resume_profile
    st.session_state["p3_resume_id"] = resume_id
    st.session_state["p3_resume_mode"] = resume_mode

    jd_profile: JobRequirementsProfile | None = None
    gap_analysis: ResumeJDGapAnalysis | None = None
    jd_mode = ""

    if jd_text.strip():
        with st.spinner("Analysing job description & skill gaps..."):
            jd_res = jd_service.analyze_job_description(
                jd_text=jd_text,
                role_title=role_title,
                allow_fallback=allow_fallback,
            )
            if not jd_res.success or jd_res.profile is None:
                st.error(jd_res.message)
                return False
            jd_profile = jd_res.profile
            jd_mode = jd_res.engine_mode

            gap_res = jd_service.compare_resume_and_jd(
                resume_profile=resume_profile,
                jd_profile=jd_profile,
                allow_fallback=allow_fallback,
            )
            if not gap_res.success or gap_res.analysis is None:
                st.error(gap_res.message)
                return False
            gap_analysis = gap_res.analysis
            st.session_state["p3_jd_source"] = jd_text.strip()
            st.session_state["p3_jd_notice"] = gap_res.message
    else:
        st.session_state.pop("p3_jd_source", None)
        st.session_state.pop("p3_jd_notice", None)

    st.session_state["p3_jd_profile"] = jd_profile
    st.session_state["p3_gap_analysis"] = gap_analysis
    st.session_state["p3_jd_mode"] = jd_mode
    return True


def _render_list_block(title: str, items: list[str], empty_text: str) -> str:
    if not items:
        return (
            f'<div style="margin-bottom:0.65rem;">'
            f'<div class="swiss-label">{html.escape(title)}</div>'
            f'<div style="font-size:0.85rem;"><em>{html.escape(empty_text)}</em></div></div>'
        )
    lis = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    return (
        f'<div style="margin-bottom:0.65rem;">'
        f'<div class="swiss-label">{html.escape(title)}</div>'
        f'<ul style="padding-left:1.15rem;margin:0.25rem 0 0 0;font-size:0.88rem;">{lis}</ul></div>'
    )


def _render_analysis_results() -> None:
    """Display extracted resume facts separately from AI suggestions and JD gap analysis."""
    resume_profile: ResumeProfile | None = st.session_state.get("p3_resume_profile")
    jd_profile: JobRequirementsProfile | None = st.session_state.get("p3_jd_profile")
    gap_analysis: ResumeJDGapAnalysis | None = st.session_state.get("p3_gap_analysis")

    if resume_profile is None and jd_profile is None:
        return

    col_res, col_jd = st.columns(2, gap="large")

    with col_res:
        if resume_profile is not None:
            mode = st.session_state.get("p3_resume_mode", "gemini")
            badge = (
                render_status_badge("LOCAL FALLBACK", "accent")
                if mode == "fallback"
                else render_status_badge("EXTRACTED FROM RESUME", "black")
            )
            blocks = (
                _render_list_block("EDUCATION", resume_profile.education, "Not explicitly listed")
                + _render_list_block("SKILLS", resume_profile.skills, "None detected")
                + _render_list_block("PROJECTS", resume_profile.projects, "None listed")
                + _render_list_block("EXPERIENCE", resume_profile.experience, "None listed")
                + _render_list_block("QUALIFICATIONS", resume_profile.qualifications, "None listed")
            )
            st.markdown(
                f"""
                <div class="swiss-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.6rem;flex-wrap:wrap;gap:0.4rem;">
                        <span class="swiss-kicker" style="margin:0;">EXTRACTED RESUME FACTS</span>
                        {badge}
                    </div>
                    {blocks}
                </div>
                """,
                unsafe_allow_html=True,
            )

            prep_html = _render_list_block(
                "AI / SYSTEM PREPARATION SUGGESTIONS (NOT FROM RESUME)",
                resume_profile.preparation_notes,
                "No additional notes.",
            )
            st.markdown(f'<div class="swiss-card-muted">{prep_html}</div>', unsafe_allow_html=True)

    with col_jd:
        if jd_profile is not None:
            jd_mode = st.session_state.get("p3_jd_mode", "gemini")
            badge = (
                render_status_badge("LOCAL FALLBACK", "accent")
                if jd_mode == "fallback"
                else render_status_badge("JD ANALYSIS", "black")
            )
            jd_blocks = (
                f'<p class="swiss-body" style="font-size:0.88rem;margin-bottom:0.65rem;">{html.escape(jd_profile.role_summary)}</p>'
                + _render_list_block("REQUIRED SKILLS", jd_profile.required_skills, "None listed")
                + _render_list_block("PREFERRED SKILLS", jd_profile.preferred_skills, "None listed")
                + _render_list_block("KEY RESPONSIBILITIES", jd_profile.key_responsibilities, "None listed")
            )
            st.markdown(
                f"""
                <div class="swiss-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.6rem;flex-wrap:wrap;gap:0.4rem;">
                        <span class="swiss-kicker" style="margin:0;">EXTRACTED JOB REQUIREMENTS</span>
                        {badge}
                    </div>
                    {jd_blocks}
                </div>
                """,
                unsafe_allow_html=True,
            )

        if gap_analysis is not None:
            gap_blocks = (
                f'<p class="swiss-body" style="font-size:0.88rem;margin-bottom:0.65rem;">{html.escape(gap_analysis.honest_gap_summary)}</p>'
                + _render_list_block("MATCHED SKILLS", gap_analysis.matched_skills, "No direct skill matches yet")
                + _render_list_block("POTENTIAL SKILL GAPS", gap_analysis.missing_or_gap_skills, "No major gaps detected")
                + _render_list_block("RECOMMENDED FOCUS TOPICS", gap_analysis.recommended_focus_topics, "None")
            )
            st.markdown(
                f"""
                <div class="swiss-card-muted" style="border-left:6px solid {TANGERINE};">
                    <div class="swiss-kicker">RESUME VS JOB DESCRIPTION COMPARISON</div>
                    {gap_blocks}
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown(wave_footer(), unsafe_allow_html=True)
