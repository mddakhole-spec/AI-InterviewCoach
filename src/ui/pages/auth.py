"""Screen 2: Login and Registration page styled cleanly with Surf-Club tokens."""

from __future__ import annotations

import streamlit as st

from config.settings import Settings
from src.services.auth_service import AuthService
from src.ui.components import section_label, wave_footer
from src.ui.theme import FONT_DISPLAY, MUTED_ON_NAVY, SAND, TANGERINE, inject_css


def render_auth_page(auth_service: AuthService, settings: Settings) -> None:
    """Render Login, Registration, and Demo Student quick-access flow."""
    inject_css()

    st.markdown(
        f"""
        <div class="surf-navbar" style="margin-bottom:1.25rem;">
            <div class="surf-logo">
                <span style="color:{TANGERINE};">INTERVIEW</span><span style="color:{SAND};">IQ</span>
            </div>
            <div style="font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{MUTED_ON_NAVY};">
                ACCOUNT ACCESS
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("← BACK TO WELCOME", key="auth_back", type="secondary"):
        st.session_state["page"] = "landing"
        st.rerun()

    st.markdown('<div style="height:0.75rem;"></div>', unsafe_allow_html=True)

    col_info, col_form = st.columns([5, 7], gap="large")

    with col_info:
        st.markdown(
            f"""
            <div class="surf-navy-panel">
                <div class="surf-panel-muted">02 // ACCOUNT ACCESS</div>
                <h1 style="font-family:{FONT_DISPLAY};font-size:2.5rem;line-height:0.98;text-transform:uppercase;color:{SAND};margin:0.45rem 0 0.85rem 0;">
                    SIGN IN OR CREATE AN ACCOUNT.
                    <span style="color:{TANGERINE};display:block;">PRACTICE PRIVATELY.</span>
                </h1>
                <p style="font-size:0.95rem;line-height:1.55;color:{SAND};">
                    Your practice history, resume summaries, and performance reports are stored privately in
                    your local SQLite database. Passwords are salted and hashed with bcrypt.
                </p>
                <hr style="border:none;border-top:1px solid rgba(232,220,190,0.3);margin:1rem 0;">
                <div style="font-size:11px;font-weight:700;letter-spacing:1.4px;color:{TANGERINE};margin-bottom:0.35rem;">
                    DEMO / EVALUATION ACCESS
                </div>
                <p style="font-size:0.88rem;margin-bottom:0;color:{MUTED_ON_NAVY};">
                    Need to inspect the dashboard and sample reports immediately? Use the one-click
                    Demo Student account below.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div style="height:0.5rem;"></div>', unsafe_allow_html=True)
        if st.button("SIGN IN AS DEMO STUDENT", key="auth_demo_btn", type="secondary", use_container_width=True):
            demo_user = auth_service.ensure_demo_user(settings.demo_email)
            st.session_state["user_id"] = demo_user.id
            st.session_state["is_demo"] = True
            st.session_state["page"] = "dashboard"
            st.rerun()

    with col_form:
        tab_login, tab_register = st.tabs(["SIGN IN", "CREATE ACCOUNT"])

        with tab_login:
            with st.form("login_form", clear_on_submit=False):
                st.markdown(section_label("REGISTERED CREDENTIALS"), unsafe_allow_html=True)
                email = st.text_input("EMAIL ADDRESS", placeholder="student@college.edu")
                password = st.text_input("PASSWORD", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("SIGN IN", type="primary", use_container_width=True)

                if submitted:
                    result = auth_service.authenticate_user(email=email, password=password)
                    if result.success and result.user is not None:
                        st.session_state["user_id"] = result.user.id
                        st.session_state["is_demo"] = result.user.email == settings.demo_email
                        st.session_state["page"] = "dashboard"
                        st.rerun()
                    else:
                        st.error(result.message)

        with tab_register:
            with st.form("register_form", clear_on_submit=False):
                st.markdown(section_label("NEW STUDENT ACCOUNT"), unsafe_allow_html=True)
                full_name = st.text_input("FULL NAME", placeholder="Anushka Verma")
                reg_email = st.text_input("EMAIL ADDRESS", placeholder="anushka@college.edu")
                reg_password = st.text_input(
                    "PASSWORD (MIN 8 CHARS, LETTERS + NUMBERS)",
                    type="password",
                    placeholder="Create a strong password",
                )
                confirm_password = st.text_input(
                    "CONFIRM PASSWORD",
                    type="password",
                    placeholder="Re-enter password",
                )
                reg_submitted = st.form_submit_button("CREATE ACCOUNT", type="primary", use_container_width=True)

                if reg_submitted:
                    if reg_password != confirm_password:
                        st.error("Passwords do not match.")
                    else:
                        result = auth_service.register_user(
                            email=reg_email,
                            full_name=full_name,
                            password=reg_password,
                        )
                        if result.success and result.user is not None:
                            st.session_state["user_id"] = result.user.id
                            st.session_state["is_demo"] = False
                            st.session_state["page"] = "dashboard"
                            st.rerun()
                        else:
                            st.error(result.message)

    st.markdown(wave_footer(), unsafe_allow_html=True)
