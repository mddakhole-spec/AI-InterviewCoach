"""Screen 5: Live Interview Workspace backed by InterviewerService and SQLite."""

from __future__ import annotations

import html
import time

import streamlit as st

from config.settings import Settings
from src.db.models import User
from src.db.repositories import SessionRepository
from src.services.evaluation_service import EvaluationService
from src.services.interviewer_service import InterviewerService
from src.services.speech_service import SpeechService
from src.services.vision_service import VisionService
from src.ui.components import (
    nav_bar,
    render_evaluation_controls,
    render_page_header,
    render_speech_metrics_card,
    render_status_badge,
    render_turn_evaluation_card,
    render_vision_metrics_card,
    section_label,
    surfboard_progress,
    wave_footer,
)
from src.ui.theme import (
    MUTED_ON_NAVY,
    NAVY,
    SAND,
    SAND_LIGHT,
    TANGERINE,
    inject_css,
)


def render_workspace_page(
    user: User,
    settings: Settings,
    session_repo: SessionRepository,
    interviewer_service: InterviewerService,
    evaluation_service: EvaluationService,
    speech_service: SpeechService,
    vision_service: VisionService,
) -> None:
    """Render the active interview conversation, adaptive follow-ups, and transcript."""
    inject_css()
    st.markdown(nav_bar("workspace"), unsafe_allow_html=True)

    active_session_id = st.session_state.get("active_session_id")
    session = (
        session_repo.get_session(int(active_session_id), user.id)
        if active_session_id is not None
        else None
    )

    if session is None:
        # Attempt to resume the most recent in-progress session if present
        for summary in session_repo.list_user_sessions(user.id):
            if summary.status == "in_progress":
                session = session_repo.get_session(summary.id, user.id)
                if session is not None:
                    st.session_state["active_session_id"] = session.id
                    break

    if session is None:
        render_page_header(
            "05",
            "INTERVIEW WORKSPACE",
            "No active interview session selected.",
        )
        st.markdown(
            """
            <div class="swiss-card-heavy">
                <div class="swiss-kicker">READY TO BEGIN</div>
                <p class="swiss-body">
                    Configure a role, interview category, and duration in Interview Setup to start an
                    adaptive practice session.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("GO TO INTERVIEW SETUP", key="ws_go_setup", type="primary"):
            st.session_state["page"] = "setup"
            st.rerun()
        st.markdown(wave_footer(), unsafe_allow_html=True)
        return

    render_page_header(
        "05",
        "INTERVIEW WORKSPACE",
        f"Session #{session.id} · {session.role_title} · {session.category} · {session.difficulty}",
        accent_subtitle="ACTIVE SESSION CONSOLE",
    )

    notice = st.session_state.pop("workspace_notice", None)
    if notice:
        st.info(notice)

    turns = session_repo.list_session_turns(session.id)
    total_core = interviewer_service.planned_core_questions(session.duration_minutes)
    core_asked = sum(1 for t in turns if not t.is_followup)
    engine_mode = st.session_state.get("workspace_engine_mode", "gemini")
    allow_fallback = bool(st.session_state.get("workspace_allow_fallback", False))

    # Completed or abandoned session view (Transcript & Phase 4 Answer Evaluation)
    if session.status != "in_progress":
        status_badge = render_status_badge(session.status.upper(), "black")
        st.markdown(
            f"""
            <div class="swiss-card-heavy">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.65rem;flex-wrap:wrap;gap:0.5rem;">
                    <span class="swiss-kicker" style="margin:0;">SESSION SUMMARY // {len(turns)} TURNS RECORDED</span>
                    {status_badge}
                </div>
                <p class="swiss-body" style="margin:0;">
                    All questions and responses are saved in SQLite. Use the manual evaluation control below
                    to score each answered turn against the 6-criteria rubric.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="swiss-kicker">AI ANSWER EVALUATION (PHASE 4)</div>', unsafe_allow_html=True)
        render_evaluation_controls(
            session_id=session.id,
            user_id=user.id,
            turns=turns,
            evaluation_service=evaluation_service,
            gemini_configured=settings.is_gemini_configured,
            key_prefix="ws",
        )

        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
        _render_transcript(turns, show_evaluations=True)

        c_new, c_dash, c_rep = st.columns(3, gap="medium")
        with c_new:
            if st.button("START NEW INTERVIEW", key="ws_done_new", type="primary", use_container_width=True):
                st.session_state.pop("active_session_id", None)
                st.session_state["page"] = "setup"
                st.rerun()
        with c_dash:
            if st.button("RETURN TO DASHBOARD", key="ws_done_dash", type="secondary", use_container_width=True):
                st.session_state["page"] = "dashboard"
                st.rerun()
        with c_rep:
            if st.button("OPEN EVALUATION REPORT", key="ws_done_open_rep", type="secondary", use_container_width=True):
                st.session_state["report_session_id"] = session.id
                st.session_state["page"] = "report"
                st.rerun()
        st.markdown(wave_footer(), unsafe_allow_html=True)
        return

    if not turns:
        st.error("This session has no recorded questions yet. Start a fresh session from Setup.")
        return

    current_turn = turns[-1]

    # Surfboard Progress & Mode Bar
    col_prog, col_status = st.columns([7, 5], gap="medium")
    with col_prog:
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.2rem;">'
            f'{section_label(f"CORE PROGRESS // {core_asked:02d} OF {total_core:02d} · TURN #{current_turn.turn_number:02d}")}'
            f'{section_label(f"TARGET {session.duration_minutes} MIN")}'
            f'</div>'
            f'{surfboard_progress(core_asked, total_core)}',
            unsafe_allow_html=True,
        )
    with col_status:
        mode_badge = (
            render_status_badge("LOCAL FALLBACK MODE", "accent")
            if engine_mode == "fallback" or "[LOCAL FALLBACK]" in current_turn.question_topic
            else render_status_badge("GEMINI AI LIVE", "black")
        )
        pending_speech_key = f"ws_pending_speech_{session.id}_{current_turn.id}"
        pending_vision_key = f"ws_pending_vision_{session.id}_{current_turn.id}"
        has_voice_ready = pending_speech_key in st.session_state
        mic_badge = render_status_badge(
            "VOICE TRANSCRIBED" if has_voice_ready else ("MIC READY" if session.speech_enabled else "TEXT MODE"),
            "accent" if has_voice_ready else "default",
        )
        cam_badge = render_status_badge(
            "CAM SNAPSHOT OPT-IN" if session.camera_enabled else "CAM OFF",
            "default",
        )
        st.markdown(
            f'<div style="display:flex;gap:0.5rem;justify-content:flex-end;flex-wrap:wrap;padding-top:1.1rem;">'
            f"{mode_badge}{mic_badge}{cam_badge}</div>",
            unsafe_allow_html=True,
        )

    st.markdown('<div style="height:0.75rem;"></div>', unsafe_allow_html=True)

    # Current Question Card (solid navy panel, sand question text)
    q_badge = (
        render_status_badge("ADAPTIVE FOLLOW-UP", "accent")
        if current_turn.is_followup
        else render_status_badge("CORE QUESTION", "black")
    )
    decision_reason = st.session_state.get("last_decision_reason", "")
    reason_html = (
        f'<div style="font-size:0.84rem;margin-top:0.85rem;border-top:1px solid rgba(232,220,190,0.3);padding-top:0.6rem;color:{MUTED_ON_NAVY};">'
        f'<strong style="color:{TANGERINE};">INTERVIEWER NOTE:</strong> {html.escape(decision_reason)}</div>'
        if decision_reason
        else ""
    )
    st.markdown(
        f"""
        <div class="surf-navy-panel">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.85rem;flex-wrap:wrap;gap:0.5rem;">
                <span class="surf-panel-muted" style="margin:0;">{html.escape(current_turn.question_topic)}</span>
                {q_badge}
            </div>
            <div class="surf-question-text">
                {html.escape(current_turn.question_text)}
            </div>
            {reason_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Keys scoped strictly to (session.id, current_turn.id) so state never leaks across turns
    turn_input_key = f"ws_turn_input_{session.id}_{current_turn.id}"
    pending_transcript_key = f"ws_pending_transcript_{session.id}_{current_turn.id}"
    last_transcript_key = f"ws_last_transcript_{session.id}_{current_turn.id}"
    unapplied_transcript_key = f"ws_unapplied_transcript_{session.id}_{current_turn.id}"

    # Apply any pending speech transcript BEFORE st.text_area is instantiated
    pending_transcript = st.session_state.pop(pending_transcript_key, None)
    if pending_transcript is not None:
        new_text = str(pending_transcript).strip()
        existing_text = str(st.session_state.get(turn_input_key, "") or "").strip()
        last_auto = str(st.session_state.get(last_transcript_key, "") or "").strip()
        if not existing_text or existing_text == last_auto:
            st.session_state[turn_input_key] = new_text
            st.session_state[last_transcript_key] = new_text
            st.session_state.pop(unapplied_transcript_key, None)
        elif existing_text == new_text:
            st.session_state[last_transcript_key] = new_text
            st.session_state.pop(unapplied_transcript_key, None)
        else:
            # Preserve existing typed/edited response rather than silently overwriting it
            st.session_state[unapplied_transcript_key] = new_text

    # Optional conflict resolution bar (rendered BEFORE st.text_area instantiation)
    if unapplied_transcript_key in st.session_state:
        candidate_transcript = str(st.session_state[unapplied_transcript_key])
        st.warning(
            "A new speech transcript is ready, but your response box already contains typed or edited text. "
            "Choose whether to replace, append, or keep your current text:"
        )
        c_rep_tr, c_app_tr, c_dis_tr = st.columns(3, gap="small")
        with c_rep_tr:
            if st.button("REPLACE WITH TRANSCRIPT", key=f"ws_replace_tr_{session.id}_{current_turn.id}", type="secondary", use_container_width=True):
                st.session_state[turn_input_key] = candidate_transcript
                st.session_state[last_transcript_key] = candidate_transcript
                st.session_state.pop(unapplied_transcript_key, None)
                st.rerun()
        with c_app_tr:
            if st.button("APPEND TRANSCRIPT", key=f"ws_append_tr_{session.id}_{current_turn.id}", type="secondary", use_container_width=True):
                current_val = str(st.session_state.get(turn_input_key, "") or "").strip()
                combined = f"{current_val}\n\n{candidate_transcript}".strip() if current_val else candidate_transcript
                st.session_state[turn_input_key] = combined
                st.session_state[last_transcript_key] = combined
                st.session_state.pop(unapplied_transcript_key, None)
                st.rerun()
        with c_dis_tr:
            if st.button("KEEP EXISTING TEXT", key=f"ws_dismiss_tr_{session.id}_{current_turn.id}", type="secondary", use_container_width=True):
                st.session_state.pop(unapplied_transcript_key, None)
                st.rerun()

    # Answer Input Form (atomic single-click submission) & Controls
    answer_col, ctrl_col = st.columns([8, 4], gap="large")
    with answer_col:
        with st.form(
            key=f"ws_turn_form_{session.id}_{current_turn.id}",
            clear_on_submit=False,
            enter_to_submit=False,
            border=False,
        ):
            typed_answer = st.text_area(
                "YOUR RESPONSE",
                height=190,
                key=turn_input_key,
                placeholder="Write a clear, structured response. Brief answers may trigger an adaptive follow-up probe.",
            )
            st.markdown('<div style="height:0.35rem;"></div>', unsafe_allow_html=True)
            b_submit, b_end = st.columns([8, 4], gap="medium")
            with b_submit:
                submit_clicked = st.form_submit_button(
                    "SUBMIT ANSWER & CONTINUE →",
                    key=f"ws_submit_turn_{session.id}_{current_turn.id}",
                    type="primary",
                    use_container_width=True,
                )
            with b_end:
                end_clicked = st.form_submit_button(
                    "END INTERVIEW",
                    key=f"ws_end_early_{session.id}_{current_turn.id}",
                    type="secondary",
                    use_container_width=True,
                )

    with ctrl_col:
        st.markdown('<div class="swiss-label" style="margin-bottom:0.5rem;">SPEECH &amp; SNAPSHOT CONTROLS</div>', unsafe_allow_html=True)
        if session.speech_enabled:
            st.caption("Local STT (faster-whisper) processes audio on-device; raw audio is deleted immediately.")
            cloud_stt_consent = st.checkbox(
                "Allow Gemini Cloud Audio STT only if local faster-whisper is unavailable",
                value=False,
                key=f"ws_cloud_stt_{session.id}_{current_turn.id}",
            )
            audio_file = st.audio_input(
                "RECORD SPOKEN ANSWER",
                sample_rate=16000,
                key=f"ws_audio_{session.id}_{current_turn.id}",
            )
            if audio_file is not None:
                if st.button(
                    "TRANSCRIBE & ANALYSE SPEECH",
                    key=f"ws_transcribe_{session.id}_{current_turn.id}",
                    type="secondary",
                    use_container_width=True,
                ):
                    with st.spinner("Analysing speech pacing and transcribing locally..."):
                        speech_res = speech_service.analyze_audio(
                            audio_file.getvalue(),
                            allow_cloud_stt=cloud_stt_consent,
                        )
                    if not speech_res.success or speech_res.metrics is None:
                        st.error(speech_res.message)
                    elif not speech_res.transcript.strip():
                        st.warning(
                            "No recognizable speech transcript was produced. Your current response text was preserved."
                        )
                    else:
                        # Queue transcript via pending key; transferred before st.text_area on rerun
                        st.session_state[pending_transcript_key] = speech_res.transcript.strip()
                        st.session_state[pending_speech_key] = speech_res.metrics.model_dump_json()
                        st.session_state["workspace_notice"] = speech_res.message
                        st.rerun()

            if pending_speech_key in st.session_state:
                parsed_sp = SpeechService.parse_metrics_json(str(st.session_state[pending_speech_key]))
                if parsed_sp is not None:
                    render_speech_metrics_card(parsed_sp)
        else:
            st.markdown(
                """
                <div class="swiss-card-muted" style="padding:0.85rem;font-size:0.84rem;">
                    Text response mode active. Click Submit Answer &amp; Continue once to advance.
                </div>
                """,
                unsafe_allow_html=True,
            )

        if session.camera_enabled:
            st.markdown('<div style="height:0.5rem;"></div>', unsafe_allow_html=True)
            st.caption("Snapshot-based framing & basic posture check only (not continuous video). Frames are discarded immediately.")
            cam_snap = st.camera_input(
                "CAPTURE FRAMING SNAPSHOT (OPTIONAL)",
                key=f"ws_cam_{session.id}_{current_turn.id}",
            )
            if cam_snap is not None:
                if st.button(
                    "ANALYSE CAMERA SNAPSHOT",
                    key=f"ws_analyse_cam_{session.id}_{current_turn.id}",
                    type="secondary",
                    use_container_width=True,
                ):
                    vis_res = vision_service.analyze_snapshot(cam_snap.getvalue())
                    if not vis_res.success or vis_res.metrics is None:
                        st.error(vis_res.message)
                    else:
                        st.session_state[pending_vision_key] = vis_res.metrics.model_dump_json()
                        st.rerun()

            if pending_vision_key in st.session_state:
                parsed_vis = VisionService.parse_metrics_json(str(st.session_state[pending_vision_key]))
                if parsed_vis is not None:
                    render_vision_metrics_card(parsed_vis)

    if submit_clicked:
        started_ts = float(st.session_state.get("turn_started_at", time.monotonic()))
        elapsed = max(0.0, time.monotonic() - started_ts)
        pending_speech_json = st.session_state.get(pending_speech_key)
        pending_vision_json = st.session_state.get(pending_vision_key)
        ans_mode = "voice" if pending_speech_json is not None else "text"

        with st.spinner("Evaluating turn flow and generating next question..."):
            advance_res = interviewer_service.submit_answer_and_advance(
                session_id=session.id,
                user_id=user.id,
                turn_id=current_turn.id,
                answer_text=typed_answer,
                duration_seconds=elapsed,
                answer_mode=ans_mode,
                speech_metrics_json=str(pending_speech_json) if pending_speech_json is not None else None,
                vision_metrics_json=str(pending_vision_json) if pending_vision_json is not None else None,
                allow_fallback=allow_fallback,
            )
        if not advance_res.success:
            st.error(advance_res.message)
        else:
            st.session_state.pop(pending_transcript_key, None)
            st.session_state.pop(last_transcript_key, None)
            st.session_state.pop(unapplied_transcript_key, None)
            st.session_state.pop(pending_speech_key, None)
            st.session_state.pop(pending_vision_key, None)
            st.session_state["workspace_recording"] = False
            st.session_state["workspace_engine_mode"] = advance_res.engine_mode
            st.session_state["last_decision_reason"] = advance_res.decision_reason
            st.session_state["workspace_notice"] = advance_res.message
            st.session_state["turn_started_at"] = time.monotonic()
            st.rerun()

    if end_clicked:
        started_ts = float(st.session_state.get("turn_started_at", time.monotonic()))
        elapsed = max(0.0, time.monotonic() - started_ts)
        st.session_state.pop(pending_transcript_key, None)
        st.session_state.pop(last_transcript_key, None)
        st.session_state.pop(unapplied_transcript_key, None)
        pending_speech_json = st.session_state.pop(pending_speech_key, None)
        pending_vision_json = st.session_state.pop(pending_vision_key, None)
        ans_mode = "voice" if pending_speech_json is not None else "text"
        interviewer_service.end_interview_early(
            session_id=session.id,
            user_id=user.id,
            current_turn_id=current_turn.id,
            draft_answer=typed_answer,
            duration_seconds=elapsed,
            answer_mode=ans_mode,
            speech_metrics_json=str(pending_speech_json) if pending_speech_json is not None else None,
            vision_metrics_json=str(pending_vision_json) if pending_vision_json is not None else None,
        )
        st.session_state["workspace_recording"] = False
        st.session_state.pop("last_decision_reason", None)
        st.rerun()

    prior_turns = [t for t in turns[:-1] if t.answer_text.strip()]
    if prior_turns:
        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
        st.markdown(section_label("COMPLETED TURNS IN THIS SESSION"), unsafe_allow_html=True)
        _render_transcript(prior_turns)

    st.markdown(wave_footer(), unsafe_allow_html=True)


def _render_transcript(turns: list, show_evaluations: bool = False) -> None:
    """Render saved Q&A turns, displaying Phase 4 evaluation cards when present."""
    for turn in turns:
        if show_evaluations:
            parsed_eval = EvaluationService.parse_turn_evaluation(turn.evaluation_json)
            if parsed_eval is not None:
                render_turn_evaluation_card(turn, parsed_eval)
                continue

        badge = (
            render_status_badge("FOLLOW-UP", "accent")
            if turn.is_followup
            else render_status_badge("CORE", "black")
        )
        ans_html = (
            html.escape(turn.answer_text)
            if turn.answer_text.strip()
            else "<em>No response recorded.</em>"
        )
        st.markdown(
            f"""
            <div class="swiss-card" style="margin-bottom:0.75rem;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.55rem;flex-wrap:wrap;gap:0.5rem;">
                    <span class="swiss-label">TURN #{turn.turn_number:02d} // {html.escape(turn.question_topic)}</span>
                    {badge}
                </div>
                <div class="surf-navy-panel" style="padding:0.9rem 1.1rem;margin-bottom:0.65rem;">
                    <div style="font-weight:700;color:{SAND};">Q: {html.escape(turn.question_text)}</div>
                </div>
                <div style="background:{SAND_LIGHT};border:2px solid {NAVY};border-radius:8px;padding:0.7rem 0.9rem;font-size:0.92rem;color:{NAVY};">
                    <strong>A:</strong> {ans_html}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
