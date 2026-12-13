"""Screen 2: Login and Registration page."""

from __future__ import annotations

import streamlit as st

from config.settings import Settings
from src.services.auth_service import AuthService


def render_auth_page(auth_service: AuthService, settings: Settings) -> None:
    """Render Login, Registration, and Demo Student quick-access flow."""
    if st.button("← BACK TO WELCOME", key="auth_back", type="secondary"):
        st.session_state["page"] = "landing"
        st.rerun()

    st.markdown('<div style="height:0.75rem;"></div>', unsafe_allow_html=True)

    col_info, col_form = st.columns([5, 7], gap="large")

    with col_info:
        st.markdown(
            """
            <div class="swiss-dot-bg" style="border:2px solid #000000;padding:1.75rem;">
                <div class="swiss-kicker">02 // ACCOUNT ACCESS</div>
                <h1 class="swiss-page-title" style="margin-bottom:1rem;">SIGN IN OR CREATE AN ACCOUNT.</h1>
                <p class="swiss-body">
                    Your practice history, resume summaries, and performance reports are stored privately in
                    your local SQLite database. Passwords are salted and hashed with bcrypt.
                </p>
                <hr class="swiss-rule-thin">
                <div class="swiss-label" style="margin-bottom:0.35rem;">DEMO / EVALUATION ACCESS</div>
                <p class="swiss-body" style="font-size:0.88rem;margin-bottom:0;">
                    Need to inspect the dashboard and sample reports immediately? Use the one-click
                    Demo Student account below.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div style="height:0.75rem;"></div>', unsafe_allow_html=True)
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
                st.markdown('<div class="swiss-label">REGISTERED CREDENTIALS</div>', unsafe_allow_html=True)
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
                st.markdown('<div class="swiss-label">NEW STUDENT ACCOUNT</div>', unsafe_allow_html=True)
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
