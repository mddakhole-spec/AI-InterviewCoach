"""Screen 8: Settings, Privacy Controls, and Data Deletion page."""

from __future__ import annotations

import html

import streamlit as st

from config.settings import Settings
from src.db.models import User
from src.services.auth_service import AuthService
from src.ui.components import (
    nav_bar,
    render_page_header,
    render_status_badge,
    section_label,
    wave_footer,
)
from src.ui.theme import NAVY, SAND_LIGHT, inject_css


def render_settings_page(user: User, auth_service: AuthService, settings: Settings) -> None:
    """Render account settings, recording defaults, server API status, and data deletion."""
    inject_css()
    st.markdown(nav_bar("settings"), unsafe_allow_html=True)

    render_page_header(
        "08",
        "SETTINGS & PRIVACY",
        "Manage your account details, default consent preferences, and data retention controls.",
        accent_subtitle="PRIVACY & SYSTEM CONTROLS",
    )

    flash_msg = st.session_state.pop("settings_flash", None)
    if flash_msg:
        st.success(flash_msg)

    col_profile, col_system = st.columns([7, 5], gap="large")

    with col_profile:
        st.markdown(section_label("01 // ACCOUNT & RECORDING DEFAULTS"), unsafe_allow_html=True)
        with st.form("settings_preferences_form"):
            full_name = st.text_input("FULL NAME", value=user.full_name)
            speech_default = st.checkbox(
                "Opt-in to Speech Analysis by default on new interviews",
                value=user.speech_consent_default,
            )
            camera_default = st.checkbox(
                "Opt-in to Camera Presentation Check by default on new interviews",
                value=user.camera_consent_default,
            )
            auto_delete = st.checkbox(
                "Immediately delete raw audio recordings after transcription (Recommended)",
                value=user.auto_delete_audio,
            )
            save_prefs = st.form_submit_button("SAVE PREFERENCES", type="primary", use_container_width=True)

            if save_prefs:
                res = auth_service.update_preferences(
                    user_id=user.id,
                    full_name=full_name,
                    speech_consent_default=speech_default,
                    camera_consent_default=camera_default,
                    auto_delete_audio=auto_delete,
                )
                if res.success:
                    st.session_state["settings_flash"] = res.message
                    st.rerun()
                else:
                    st.error(res.message)

        st.markdown('<div style="height:1rem;"></div>', unsafe_allow_html=True)
        st.markdown(section_label("02 // PASSWORD SECURITY"), unsafe_allow_html=True)
        with st.form("settings_password_form"):
            current_pw = st.text_input("CURRENT PASSWORD", type="password")
            new_pw = st.text_input("NEW PASSWORD", type="password")
            confirm_pw = st.text_input("CONFIRM NEW PASSWORD", type="password")
            update_pw = st.form_submit_button("UPDATE PASSWORD", type="secondary", use_container_width=True)

            if update_pw:
                if new_pw != confirm_pw:
                    st.error("New passwords do not match.")
                else:
                    res = auth_service.change_password(
                        user_id=user.id,
                        email=user.email,
                        current_password=current_pw,
                        new_password=new_pw,
                    )
                    if res.success:
                        st.success(res.message)
                    else:
                        st.error(res.message)

    with col_system:
        st.markdown(section_label("03 // SERVER CONFIGURATION STATUS"), unsafe_allow_html=True)
        key_ok, key_message = settings.gemini_key_status()
        api_badge = (
            render_status_badge("CONFIGURED IN .ENV", "black")
            if key_ok
            else render_status_badge("NOT YET CONFIGURED", "accent")
        )
        st.markdown(
            f"""
            <div class="swiss-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.75rem;">
                    <span class="swiss-label">GEMINI API KEY</span>
                    {api_badge}
                </div>
                <p class="swiss-body" style="font-size:0.86rem;margin-bottom:0.5rem;">
                    {html.escape(key_message)}
                </p>
                <p class="swiss-body" style="font-size:0.82rem;margin-bottom:0.5rem;">
                    API keys are loaded exclusively server-side from <code>.env</code> and are never exposed
                    in the browser or stored in source code.
                </p>
                <div style="font-size:0.82rem;"><strong>MODEL:</strong> {html.escape(settings.gemini_model)}</div>
                <div style="font-size:0.82rem;"><strong>DATABASE:</strong> Local SQLite (<code>{html.escape(settings.db_path.name)}</code>)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(section_label("04 // DATA DELETION (PRIVACY CONTROL)"), unsafe_allow_html=True)
        st.markdown(
            f"""
            <div style="background:{SAND_LIGHT};border:2px solid {NAVY};padding:1rem 1.15rem;margin-bottom:0.85rem;">
                <p class="swiss-body" style="font-size:0.86rem;margin:0;">
                    You have full control over your practice records. Deletions cascade immediately across
                    sessions, transcripts, resumes, and reports.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("DELETE ALL INTERVIEW HISTORY & RESUMES", key="settings_wipe_history", type="secondary", use_container_width=True):
            st.session_state["confirm_wipe"] = True

        if st.session_state.get("confirm_wipe", False):
            st.warning("Confirm permanent deletion of all saved sessions, reports, and resumes?")
            c_yes, c_no = st.columns(2)
            with c_yes:
                if st.button("CONFIRM DELETE HISTORY", key="settings_confirm_wipe", type="primary", use_container_width=True):
                    auth_service.wipe_user_history(user.id)
                    st.session_state["confirm_wipe"] = False
                    st.success("All interview history and resumes have been deleted.")
                    st.rerun()
            with c_no:
                if st.button("CANCEL", key="settings_cancel_wipe", type="secondary", use_container_width=True):
                    st.session_state["confirm_wipe"] = False
                    st.rerun()

        st.markdown('<div style="height:0.5rem;"></div>', unsafe_allow_html=True)
        if st.button("PERMANENTLY DELETE ACCOUNT", key="settings_delete_acct", type="secondary", use_container_width=True):
            st.session_state["confirm_delete_account"] = True

        if st.session_state.get("confirm_delete_account", False):
            st.error("This permanently removes your account and all data. This action cannot be undone.")
            d_yes, d_no = st.columns(2)
            with d_yes:
                if st.button("CONFIRM ACCOUNT DELETION", key="settings_confirm_del_acct", type="primary", use_container_width=True):
                    auth_service.delete_account(user.id)
                    st.session_state.clear()
                    st.session_state["page"] = "landing"
                    st.rerun()
            with d_no:
                if st.button("KEEP ACCOUNT", key="settings_cancel_del_acct", type="secondary", use_container_width=True):
                    st.session_state["confirm_delete_account"] = False
                    st.rerun()

    st.markdown(wave_footer(), unsafe_allow_html=True)
