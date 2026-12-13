"""Main Streamlit entrypoint and router for AI Interview Coach."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from config.settings import get_settings
from src.ai.gemini_client import GeminiClient
from src.db.connection import init_db
from src.db.repositories import ReportRepository, ResumeRepository, SessionRepository, UserRepository
from src.services.auth_service import AuthService
from src.services.evaluation_service import EvaluationService
from src.services.interviewer_service import InterviewerService
from src.services.jd_service import JDService
from src.services.resume_service import ResumeService
from src.services.speech_service import SpeechService
from src.services.vision_service import VisionService
from src.ui.components import render_sidebar_nav
from src.ui.pages.analytics import render_analytics_page
from src.ui.pages.auth import render_auth_page
from src.ui.pages.dashboard import render_dashboard_page
from src.ui.pages.landing import render_landing_page
from src.ui.pages.report import render_report_page
from src.ui.pages.settings import render_settings_page
from src.ui.pages.setup import render_setup_page
from src.ui.pages.workspace import render_workspace_page
from src.ui.theme import inject_swiss_theme
from src.utils.logger import get_logger


@st.cache_resource(show_spinner=False)
def _init_database_once(db_path_str: str) -> bool:
    """Initialize SQLite schema/WAL once per DB path per server process."""
    init_db(Path(db_path_str))
    return True


@st.cache_resource(show_spinner="Loading local faster-whisper speech model...")
def _get_shared_whisper_model(model_size: str):
    """Lazily load and share stateless faster-whisper weights only when STT is invoked."""
    from faster_whisper import WhisperModel

    return WhisperModel(model_size, device="cpu", compute_type="int8")


def main() -> None:
    """Initialize application services, inject Swiss styling, and route screens."""
    st.set_page_config(
        page_title="AI Interview Coach",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    settings = get_settings()
    settings.ensure_directories()
    if not settings.db_path.exists():
        init_db(settings.db_path)
    else:
        _init_database_once(str(settings.db_path))
    logger = get_logger("ai_interview_coach", log_dir=settings.log_dir, level=settings.log_level)

    inject_swiss_theme()

    user_repo = UserRepository(settings.db_path)
    session_repo = SessionRepository(settings.db_path)
    resume_repo = ResumeRepository(settings.db_path)
    report_repo = ReportRepository(settings.db_path)
    auth_service = AuthService(user_repo)
    gemini_client = GeminiClient(model_name=settings.gemini_model)
    resume_service = ResumeService(resume_repo=resume_repo, gemini_client=gemini_client)
    jd_service = JDService(gemini_client=gemini_client)
    interviewer_service = InterviewerService(
        session_repo=session_repo,
        gemini_client=gemini_client,
        resume_repo=resume_repo,
    )
    evaluation_service = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=gemini_client,
        resume_repo=resume_repo,
    )
    speech_service = SpeechService(
        gemini_client=gemini_client,
        whisper_model_size=settings.whisper_model_size,
        model_loader=_get_shared_whisper_model,
    )
    vision_service = VisionService(
        face_task_path=settings.face_landmarker_path,
        pose_task_path=settings.pose_landmarker_path,
    )

    if "page" not in st.session_state:
        st.session_state["page"] = "landing"

    user_id = st.session_state.get("user_id")
    current_user = user_repo.get_by_id(int(user_id)) if user_id is not None else None

    if user_id is not None and current_user is None:
        st.session_state.pop("user_id", None)
        st.session_state["page"] = "landing"

    page = st.session_state["page"]

    # Unauthenticated routes
    if current_user is None:
        if page == "auth":
            render_auth_page(auth_service=auth_service, settings=settings)
        else:
            render_landing_page()
        return

    # Authenticated routes with persistent Swiss sidebar
    if page in {"landing", "auth"}:
        page = "dashboard"
        st.session_state["page"] = page

    nav_action = render_sidebar_nav(active_page=page, user=current_user)
    if nav_action == "sign_out":
        logger.info("User signed out: id=%s", current_user.id)
        st.session_state.clear()
        st.session_state["page"] = "landing"
        st.rerun()
    elif nav_action is not None and nav_action != page:
        st.session_state["page"] = nav_action
        st.rerun()

    if page == "dashboard":
        render_dashboard_page(user=current_user, session_repo=session_repo, report_repo=report_repo)
    elif page == "setup":
        render_setup_page(
            user=current_user,
            settings=settings,
            interviewer_service=interviewer_service,
            resume_service=resume_service,
            jd_service=jd_service,
            resume_repo=resume_repo,
        )
    elif page == "workspace":
        render_workspace_page(
            user=current_user,
            settings=settings,
            session_repo=session_repo,
            interviewer_service=interviewer_service,
            evaluation_service=evaluation_service,
            speech_service=speech_service,
            vision_service=vision_service,
        )
    elif page == "report":
        render_report_page(
            user=current_user,
            settings=settings,
            session_repo=session_repo,
            report_repo=report_repo,
            evaluation_service=evaluation_service,
        )
    elif page == "analytics":
        render_analytics_page(user=current_user, session_repo=session_repo, report_repo=report_repo)
    elif page == "settings":
        render_settings_page(user=current_user, auth_service=auth_service, settings=settings)
    else:
        render_dashboard_page(user=current_user, session_repo=session_repo, report_repo=report_repo)


if __name__ == "__main__":
    main()
