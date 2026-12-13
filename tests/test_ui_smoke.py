"""UI module unit tests, dependency/import verification, and live Streamlit server health check."""

from __future__ import annotations

import importlib
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import pytest

from config.prompts import JobRequirementsProfile, ResumeJDGapAnalysis, ResumeProfile
from config.settings import Settings
from src.db.connection import init_db
from src.db.models import User
from src.db.repositories import (
    ReportRepository,
    ResumeRepository,
    SessionRepository,
    UserRepository,
)
from src.services.auth_service import AuthService
from src.ui.theme import SWISS_CSS

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class _DummyCtx:
    """Minimal context manager mock for Streamlit columns, tabs, forms, and sidebar."""

    def __enter__(self) -> _DummyCtx:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _GuardedSessionState(dict):
    """Session-state dict that mimics Streamlit's post-instantiation write prohibition."""

    def __init__(self, instantiated_keys: set[str]) -> None:
        super().__init__()
        self._instantiated_keys = instantiated_keys

    def __setitem__(self, key: str, value: object) -> None:
        if key in self._instantiated_keys:
            raise AssertionError(
                f"StreamlitWidgetAlreadyInstantiatedError: cannot modify session_state[{key!r}] "
                "after widget with that key was instantiated in this run."
            )
        super().__setitem__(key, value)


class _MockStreamlit:
    """Lightweight Streamlit stub enforcing widget-state ordering without AppTest."""

    def __init__(self) -> None:
        self._instantiated_keys: set[str] = set()
        self.session_state: _GuardedSessionState = _GuardedSessionState(self._instantiated_keys)
        self.markdown_calls: list[str] = []
        self.metrics: list[tuple[str, str]] = []
        self.charts: list[object] = []
        self.sidebar = _DummyCtx()
        self.form_keys: list[str] = []
        self.form_submit_clicks: dict[str, bool] = {}
        self.button_clicks: dict[str, bool] = {}
        self.text_area_values: dict[str, str] = {}
        self.audio_inputs: dict[str, object] = {}
        self.downloads: list[tuple[str, bytes]] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.rerun_count: int = 0

    def begin_run(self) -> None:
        """Reset per-run instantiated widget keys before simulating a Streamlit rerun."""
        self._instantiated_keys.clear()

    def set_page_config(self, **kwargs) -> None:
        return None

    def markdown(self, body: str, unsafe_allow_html: bool = False) -> None:
        self.markdown_calls.append(body)

    def columns(self, spec, **kwargs):
        count = spec if isinstance(spec, int) else len(spec)
        return [_DummyCtx() for _ in range(count)]

    def tabs(self, labels):
        return [_DummyCtx() for _ in labels]

    def expander(self, *args, **kwargs):
        return _DummyCtx()

    def container(self, *args, **kwargs):
        return _DummyCtx()

    def form(self, key: str, **kwargs):
        self.form_keys.append(key)
        return _DummyCtx()

    def spinner(self, *args, **kwargs):
        return _DummyCtx()

    def button(self, *args, **kwargs) -> bool:
        key = kwargs.get("key")
        if key and key in self.button_clicks:
            return bool(self.button_clicks.pop(key))
        return False

    def download_button(self, label: str, data, file_name: str = "report.pdf", **kwargs) -> bool:
        payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        self.downloads.append((file_name, payload))
        return False

    def radio(self, label: str, options, index: int = 0, **kwargs):
        return options[index] if options else None

    def form_submit_button(self, *args, **kwargs) -> bool:
        key = kwargs.get("key")
        if key and key in self.form_submit_clicks:
            return self.form_submit_clicks.pop(key)
        return False

    def text_input(self, label: str, value: str = "", **kwargs) -> str:
        return value

    def text_area(self, label: str, value: str = "", **kwargs) -> str:
        key = kwargs.get("key")
        if key:
            if key in self.text_area_values:
                dict.__setitem__(self.session_state, key, self.text_area_values.pop(key))
            elif key not in self.session_state:
                dict.__setitem__(self.session_state, key, value)
            self._instantiated_keys.add(key)
            return str(self.session_state.get(key, value))
        return value

    def selectbox(self, label: str, options, **kwargs):
        if not options:
            return None
        key = kwargs.get("key")
        if key and key in self.session_state and self.session_state[key] in options:
            return self.session_state[key]
        idx = int(kwargs.get("index", 0) or 0)
        return options[min(idx, len(options) - 1)]

    def select_slider(self, label: str, options, value=None, **kwargs):
        return value if value is not None else options[0]

    def checkbox(self, label: str, value: bool = False, **kwargs) -> bool:
        return value

    def file_uploader(self, *args, **kwargs):
        return None

    def audio_input(self, *args, **kwargs):
        key = kwargs.get("key")
        if key and key in self.audio_inputs:
            return self.audio_inputs[key]
        return None

    def camera_input(self, *args, **kwargs):
        return None

    def progress(self, *args, **kwargs) -> None:
        return None

    def metric(self, label: str, value: str, **kwargs) -> None:
        self.metrics.append((label, str(value)))

    def plotly_chart(self, fig, **kwargs) -> None:
        self.charts.append(fig)

    def caption(self, *args, **kwargs) -> None:
        return None

    def info(self, *args, **kwargs) -> None:
        return None

    def warning(self, msg: str = "", *args, **kwargs) -> None:
        self.warnings.append(str(msg))
        return None

    def error(self, msg: str = "", *args, **kwargs) -> None:
        self.errors.append(str(msg))
        return None

    def success(self, *args, **kwargs) -> None:
        return None

    def rerun(self) -> None:
        self.rerun_count += 1
        return None


def test_required_dependencies_and_app_imports() -> None:
    """Verify required Phase 1 & 2 packages and all app modules import cleanly."""
    for mod_name in (
        "streamlit",
        "dotenv",
        "bcrypt",
        "plotly",
        "pytest",
        "google.genai",
        "pydantic",
        "pypdf",
        "docx",
        "faster_whisper",
        "scipy",
        "cv2",
        "mediapipe",
        "fpdf",
        "app",
        "config.settings",
        "config.prompts",
        "src.ai.gemini_client",
        "src.ai.fallbacks",
        "src.services.interviewer_service",
        "src.services.resume_service",
        "src.services.jd_service",
        "src.services.evaluation_service",
        "src.services.speech_service",
        "src.services.vision_service",
        "src.services.analytics_service",
        "src.services.pdf_export_service",
        "src.ui.theme",
        "src.ui.components",
        "src.ui.pages.landing",
        "src.ui.pages.auth",
        "src.ui.pages.dashboard",
        "src.ui.pages.setup",
        "src.ui.pages.workspace",
        "src.ui.pages.report",
        "src.ui.pages.analytics",
        "src.ui.pages.settings",
    ):
        module = importlib.import_module(mod_name)
        assert module is not None


def test_swiss_theme_palette_and_geometry() -> None:
    """Ensure Surf-Club editorial design tokens and geometry rules are strictly present."""
    from src.ui.theme import NAVY, SAND, SAND_LIGHT, TANGERINE

    assert NAVY in SWISS_CSS
    assert SAND in SWISS_CSS
    assert SAND_LIGHT in SWISS_CSS
    assert TANGERINE in SWISS_CSS
    assert "border-radius: 999px !important" in SWISS_CSS
    assert "border-radius: 8px !important" in SWISS_CSS
    assert "Anton" in SWISS_CSS
    assert "Inter" in SWISS_CSS


def test_all_eight_screens_render_cleanly(tmp_path: Path, monkeypatch) -> None:
    """Unit-test all 8 UI screen functions using a Streamlit stub."""
    from src.ai.gemini_client import GeminiClient
    from src.services.evaluation_service import EvaluationService
    from src.services.interviewer_service import InterviewerService
    from src.services.jd_service import JDService
    from src.services.resume_service import ResumeService
    from src.services.speech_service import SpeechService
    from src.services.vision_service import VisionService
    from src.ui import components
    from src.ui.pages import analytics, auth, dashboard, landing, report, settings, setup, workspace

    db_path = tmp_path / "ui_unit.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    report_repo = ReportRepository(db_path)
    auth_service = AuthService(user_repo)
    demo_user: User = auth_service.ensure_demo_user()
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySecretUnitKeyShouldNeverAppearInUI")
    cfg = Settings(db_path=db_path)
    gemini_client = GeminiClient(api_key="", model_name=cfg.gemini_model)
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
    speech_service = SpeechService(gemini_client=gemini_client)
    vision_service = VisionService()
    fallback_start = interviewer_service.start_interview(
        user_id=demo_user.id,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=15,
        allow_fallback=True,
    )
    assert fallback_start.session is not None and fallback_start.first_turn is not None
    interviewer_service.end_interview_early(
        session_id=fallback_start.session.id,
        user_id=demo_user.id,
        current_turn_id=fallback_start.first_turn.id,
        draft_answer="I built a Python SQLite project and tested it with pytest.",
    )
    eval_res = evaluation_service.evaluate_session(
        session_id=fallback_start.session.id,
        user_id=demo_user.id,
        allow_fallback=True,
    )
    assert eval_res.success is True

    mock_st = _MockStreamlit()
    mock_st.session_state["active_session_id"] = fallback_start.session.id
    mock_st.session_state["report_session_id"] = fallback_start.session.id
    mock_st.session_state["p3_resume_profile"] = ResumeProfile(
        education=["B.Tech CS"],
        skills=["Python", "SQL"],
        projects=["Student Portal"],
        preparation_notes=["Review SQL joins"],
    )
    mock_st.session_state["p3_jd_profile"] = JobRequirementsProfile(
        role_summary="Backend Intern",
        required_skills=["Python", "FastAPI"],
    )
    mock_st.session_state["p3_gap_analysis"] = ResumeJDGapAnalysis(
        matched_skills=["Python"],
        missing_or_gap_skills=["FastAPI"],
        honest_gap_summary="Python matches; study FastAPI basics.",
    )
    with patch.multiple(components, st=mock_st), patch.multiple(landing, st=mock_st), patch.multiple(
        auth, st=mock_st
    ), patch.multiple(dashboard, st=mock_st), patch.multiple(setup, st=mock_st), patch.multiple(
        workspace, st=mock_st
    ), patch.multiple(report, st=mock_st), patch.multiple(analytics, st=mock_st), patch.multiple(
        settings, st=mock_st
    ):
        landing.render_landing_page()
        auth.render_auth_page(auth_service=auth_service, settings=cfg)
        dashboard.render_dashboard_page(
            user=demo_user, session_repo=session_repo, report_repo=report_repo
        )
        setup.render_setup_page(
            user=demo_user,
            settings=cfg,
            interviewer_service=interviewer_service,
            resume_service=resume_service,
            jd_service=jd_service,
            resume_repo=resume_repo,
        )
        workspace.render_workspace_page(
            user=demo_user,
            settings=cfg,
            session_repo=session_repo,
            interviewer_service=interviewer_service,
            evaluation_service=evaluation_service,
            speech_service=speech_service,
            vision_service=vision_service,
        )
        report.render_report_page(
            user=demo_user,
            settings=cfg,
            session_repo=session_repo,
            report_repo=report_repo,
            evaluation_service=evaluation_service,
        )
        analytics.render_analytics_page(
            user=demo_user, session_repo=session_repo, report_repo=report_repo
        )
        settings.render_settings_page(user=demo_user, auth_service=auth_service, settings=cfg)

    joined_html = "\n".join(mock_st.markdown_calls)
    assert "PRACTICE REAL INTERVIEWS" in joined_html
    assert "INTERVIEW SETUP" in joined_html
    assert "INTERVIEW WORKSPACE" in joined_html
    assert "INTERVIEW PERFORMANCE REPORT" in joined_html
    assert "PROGRESS ANALYTICS" in joined_html
    assert "SETTINGS &amp; PRIVACY" in joined_html
    assert "AIzaSySecretUnitKeyShouldNeverAppearInUI" not in joined_html
    assert len(mock_st.charts) >= 4
    assert len(mock_st.downloads) == 1
    assert mock_st.downloads[0][0].endswith(".pdf")
    assert mock_st.downloads[0][1].startswith(b"%PDF-")


def test_workspace_single_click_form_progression(tmp_path: Path) -> None:
    """Verify Workspace uses atomic st.form so ONE click advances turns without skips/duplicates."""
    from unittest.mock import MagicMock

    from config.prompts import AdaptiveTurnDecision, GeneratedQuestion
    from src.ai.gemini_client import GeminiClient
    from src.services.evaluation_service import EvaluationService
    from src.services.interviewer_service import InterviewerService
    from src.services.speech_service import SpeechService
    from src.services.vision_service import VisionService
    from src.ui import components
    from src.ui.pages import workspace

    db_path = tmp_path / "ws_single_click.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    report_repo = ReportRepository(db_path)
    user = AuthService(user_repo).register_user("oneclick@college.edu", "One Click", "PassWord123").user
    assert user is not None

    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = [
        GeneratedQuestion(
            topic="CORE PYTHON",
            question="Explain lists vs tuples.",
            rationale="Core check.",
        ),
        AdaptiveTurnDecision(
            ask_followup=True,
            topic="CORE PYTHON — FOLLOW-UP",
            question="Why does immutability matter for dictionary keys?",
            decision_reason="Probe hashing detail based on Turn 1 answer.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="UNIT TESTING",
            question="Why use unit tests in backend apps?",
            decision_reason="Advance to next core topic.",
        ),
    ]

    interviewer_svc = InterviewerService(
        session_repo=session_repo,
        gemini_client=mock_gemini,
        resume_repo=resume_repo,
    )
    eval_svc = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=GeminiClient(api_key=""),
        resume_repo=resume_repo,
    )
    speech_svc = SpeechService()
    vision_svc = VisionService()
    cfg = Settings(db_path=db_path)

    start_res = interviewer_svc.start_interview(
        user_id=user.id,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
    )
    assert start_res.session is not None and start_res.first_turn is not None
    sid = start_res.session.id
    t1_id = start_res.first_turn.id

    mock_st = _MockStreamlit()
    mock_st.session_state["active_session_id"] = sid
    mock_st.session_state["workspace_allow_fallback"] = False

    # Click 1 on Turn 1: answer + single form_submit_button click
    mock_st.text_area_values[f"ws_turn_input_{sid}_{t1_id}"] = "Lists are mutable and tuples are immutable."
    mock_st.form_submit_clicks[f"ws_submit_turn_{sid}_{t1_id}"] = True

    with patch.multiple(components, st=mock_st), patch.multiple(workspace, st=mock_st):
        workspace.render_workspace_page(
            user=user,
            settings=cfg,
            session_repo=session_repo,
            interviewer_service=interviewer_svc,
            evaluation_service=eval_svc,
            speech_service=speech_svc,
            vision_service=vision_svc,
        )

    assert f"ws_turn_form_{sid}_{t1_id}" in mock_st.form_keys
    assert mock_st.rerun_count == 1
    turns_after_c1 = session_repo.list_session_turns(sid)
    assert len(turns_after_c1) == 2
    assert turns_after_c1[0].answer_text == "Lists are mutable and tuples are immutable."
    assert turns_after_c1[1].is_followup is True
    assert turns_after_c1[1].question_text == "Why does immutability matter for dictionary keys?"

    # Rerun renders Turn 2 immediately and preserves Turn 1 in history; Click 1 on Turn 2 advances to Turn 3
    t2_id = turns_after_c1[1].id
    mock_st.begin_run()
    mock_st.markdown_calls.clear()
    mock_st.text_area_values[f"ws_turn_input_{sid}_{t2_id}"] = "Immutable keys keep a stable hash value."
    mock_st.form_submit_clicks[f"ws_submit_turn_{sid}_{t2_id}"] = True

    with patch.multiple(components, st=mock_st), patch.multiple(workspace, st=mock_st):
        workspace.render_workspace_page(
            user=user,
            settings=cfg,
            session_repo=session_repo,
            interviewer_service=interviewer_svc,
            evaluation_service=eval_svc,
            speech_service=speech_svc,
            vision_service=vision_svc,
        )

    rendered_html = "\n".join(mock_st.markdown_calls)
    assert "Why does immutability matter for dictionary keys?" in rendered_html
    assert "Lists are mutable and tuples are immutable." in rendered_html
    assert mock_st.rerun_count == 2

    turns_after_c2 = session_repo.list_session_turns(sid)
    assert len(turns_after_c2) == 3
    assert turns_after_c2[1].answer_text == "Immutable keys keep a stable hash value."
    assert turns_after_c2[2].question_text == "Why use unit tests in backend apps?"
    assert len({t.question_text for t in turns_after_c2}) == 3  # no duplicates, no skips

    # One click on END INTERVIEW inside Turn 3 form saves draft and completes session
    t3_id = turns_after_c2[2].id
    mock_st.begin_run()
    mock_st.text_area_values[f"ws_turn_input_{sid}_{t3_id}"] = "Unit tests catch regressions early."
    mock_st.form_submit_clicks[f"ws_end_early_{sid}_{t3_id}"] = True

    with patch.multiple(components, st=mock_st), patch.multiple(workspace, st=mock_st):
        workspace.render_workspace_page(
            user=user,
            settings=cfg,
            session_repo=session_repo,
            interviewer_service=interviewer_svc,
            evaluation_service=eval_svc,
            speech_service=speech_svc,
            vision_service=vision_svc,
        )

    assert mock_st.rerun_count == 3
    final_session = session_repo.get_session(sid, user.id)
    assert final_session is not None and final_session.status == "completed"
    final_turns = session_repo.list_session_turns(sid)
    assert final_turns[2].answer_text == "Unit tests catch regressions early."


def test_workspace_speech_transcription_widget_safety_and_turns(tmp_path: Path) -> None:
    """Verify pending transcript sync avoids StreamlitWidgetAlreadyInstantiatedError across all speech scenarios."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from config.prompts import AdaptiveTurnDecision, GeneratedQuestion
    from src.ai.gemini_client import GeminiClient
    from src.services.evaluation_service import EvaluationService
    from src.services.interviewer_service import InterviewerService
    from src.services.speech_service import SpeechAnalysisResult, SpeechMetrics, SpeechService
    from src.services.vision_service import VisionService
    from src.ui import components
    from src.ui.pages import workspace

    db_path = tmp_path / "ws_speech_fix.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    resume_repo = ResumeRepository(db_path)
    report_repo = ReportRepository(db_path)
    user = AuthService(user_repo).register_user("voicefix@college.edu", "Voice Fix", "PassWord123").user
    assert user is not None

    mock_gemini = MagicMock()
    mock_gemini.generate_structured.side_effect = [
        GeneratedQuestion(
            topic="PYTHON BASICS",
            question="Explain lists vs tuples.",
            rationale="Core check.",
        ),
        AdaptiveTurnDecision(
            ask_followup=False,
            topic="DATABASES",
            question="Why index foreign keys in SQLite?",
            decision_reason="Proceed to next core topic.",
        ),
    ]

    interviewer_svc = InterviewerService(session_repo, mock_gemini, resume_repo=resume_repo)
    eval_svc = EvaluationService(session_repo, report_repo, GeminiClient(api_key=""), resume_repo=resume_repo)
    speech_svc = SpeechService()
    vision_svc = VisionService()
    cfg = Settings(db_path=db_path)

    start_res = interviewer_svc.start_interview(
        user_id=user.id,
        role_title="Backend Python Intern",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
        speech_enabled=True,
    )
    assert start_res.session is not None and start_res.first_turn is not None
    sid = start_res.session.id
    t1_id = start_res.first_turn.id
    t1_input_key = f"ws_turn_input_{sid}_{t1_id}"

    def _run_ws(mock_st: _MockStreamlit) -> None:
        mock_st.begin_run()
        with patch.multiple(components, st=mock_st), patch.multiple(workspace, st=mock_st):
            workspace.render_workspace_page(
                user=user,
                settings=cfg,
                session_repo=session_repo,
                interviewer_service=interviewer_svc,
                evaluation_service=eval_svc,
                speech_service=speech_svc,
                vision_service=vision_svc,
            )

    def _metrics(wc: int, txt_note: str) -> SpeechMetrics:
        return SpeechMetrics(
            stt_engine="faster-whisper",
            word_count=wc,
            total_duration_seconds=8.0,
            active_speaking_seconds=6.5,
            total_pause_seconds=1.5,
            significant_pause_count=1,
            longest_pause_seconds=1.5,
            overall_wpm=90.0,
            active_speaking_wpm=115.0,
            filler_count=0,
            filler_breakdown={},
            observations=[txt_note],
        )

    mock_st = _MockStreamlit()
    mock_st.session_state["active_session_id"] = sid
    mock_st.session_state["workspace_allow_fallback"] = False
    mock_st.audio_inputs[f"ws_audio_{sid}_{t1_id}"] = SimpleNamespace(getvalue=lambda: b"RIFFfakewav")

    # 1. Failed and empty transcription preserve manually typed draft without mutating widget state
    mock_st.text_area_values[t1_input_key] = "Manual draft answer."
    with patch.object(
        speech_svc,
        "analyze_audio",
        side_effect=[
            SpeechAnalysisResult(False, "Could not transcribe audio."),
            SpeechAnalysisResult(True, "Empty transcript.", transcript="   ", metrics=_metrics(0, "Empty")),
        ],
    ):
        mock_st.button_clicks[f"ws_transcribe_{sid}_{t1_id}"] = True
        _run_ws(mock_st)
        assert mock_st.errors == ["Could not transcribe audio."]
        assert mock_st.session_state[t1_input_key] == "Manual draft answer."

        mock_st.button_clicks[f"ws_transcribe_{sid}_{t1_id}"] = True
        _run_ws(mock_st)
        assert any("No recognizable speech transcript" in w for w in mock_st.warnings)
        assert mock_st.session_state[t1_input_key] == "Manual draft answer."

    # 2. Speech transcription when manual text already exists queues non-destructively (no silent overwrite)
    with patch.object(
        speech_svc,
        "analyze_audio",
        return_value=SpeechAnalysisResult(True, "Transcribed 5 words.", transcript="Spoken take replacing manual draft.", metrics=_metrics(5, "Take 1")),
    ):
        mock_st.button_clicks[f"ws_transcribe_{sid}_{t1_id}"] = True
        _run_ws(mock_st)
    # Pending rerun preserves manual draft and triggers conflict resolution option before text_area
    _run_ws(mock_st)
    assert mock_st.session_state[t1_input_key] == "Manual draft answer."
    assert f"ws_unapplied_transcript_{sid}_{t1_id}" in mock_st.session_state

    # Clicking REPLACE WITH TRANSCRIPT updates input safely before text_area instantiation
    mock_st.button_clicks[f"ws_replace_tr_{sid}_{t1_id}"] = True
    _run_ws(mock_st)
    _run_ws(mock_st)
    assert mock_st.session_state[t1_input_key] == "Spoken take replacing manual draft."

    # 3. Repeated transcription on an unedited voice transcript replaces cleanly with ZERO duplication
    with patch.object(
        speech_svc,
        "analyze_audio",
        return_value=SpeechAnalysisResult(
            True,
            "Transcribed 6 words.",
            transcript="Lists are mutable while tuples are immutable.",
            metrics=_metrics(7, "Take 2"),
        ),
    ):
        mock_st.button_clicks[f"ws_transcribe_{sid}_{t1_id}"] = True
        _run_ws(mock_st)
    _run_ws(mock_st)
    assert mock_st.session_state[t1_input_key] == "Lists are mutable while tuples are immutable."

    # 4. Edit transcribed answer and submit with ONE click -> saves edited text & advances cleanly
    mock_st.text_area_values[t1_input_key] = "Lists are mutable whereas tuples are immutable in Python."
    mock_st.form_submit_clicks[f"ws_submit_turn_{sid}_{t1_id}"] = True
    _run_ws(mock_st)

    turns_after = session_repo.list_session_turns(sid)
    assert len(turns_after) == 2
    assert turns_after[0].answer_text == "Lists are mutable whereas tuples are immutable in Python."
    assert turns_after[0].answer_mode == "voice"
    assert turns_after[0].speech_metrics_json is not None

    # 5. Next question starts blank with zero stale Turn 1 transcript or pending keys
    t2_id = turns_after[1].id
    _run_ws(mock_st)
    assert mock_st.session_state.get(f"ws_turn_input_{sid}_{t2_id}", "") == ""
    assert f"ws_pending_transcript_{sid}_{t1_id}" not in mock_st.session_state
    assert f"ws_last_transcript_{sid}_{t1_id}" not in mock_st.session_state
    assert f"ws_pending_speech_{sid}_{t1_id}" not in mock_st.session_state


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_streamlit_server_startup_and_http_health_check(tmp_path: Path) -> None:
    """Start real `streamlit run app.py`, verify HTTP health & root responses, and shut down cleanly."""
    port = _find_free_port()
    env = os.environ.copy()
    env["DB_PATH"] = str(tmp_path / "server_smoke.db")
    env["STREAMLIT_SERVER_HEADLESS"] = "true"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(PROJECT_ROOT / "app.py"),
        "--server.headless",
        "true",
        "--server.address",
        "127.0.0.1",
        "--server.port",
        str(port),
    ]

    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    health_url = f"http://127.0.0.1:{port}/_stcore/health"
    root_url = f"http://127.0.0.1:{port}/"
    direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + 35.0
    health_body = ""
    root_status = 0

    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                stdout_txt, stderr_txt = proc.communicate(timeout=3)
                pytest.fail(
                    f"Streamlit exited prematurely (code {proc.returncode}). "
                    f"STDOUT: {stdout_txt}\nSTDERR: {stderr_txt}"
                )
            try:
                with direct_opener.open(health_url, timeout=1.5) as resp:
                    if resp.status == 200:
                        health_body = resp.read().decode("utf-8", errors="replace").strip()
                        break
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
                time.sleep(0.4)

        if health_body != "ok":
            proc.terminate()
            stdout_txt, stderr_txt = proc.communicate(timeout=5)
            pytest.fail(
                f"Expected Streamlit health 'ok', got: {health_body!r}. "
                f"STDOUT: {stdout_txt}\nSTDERR: {stderr_txt}"
            )

        with direct_opener.open(root_url, timeout=3.0) as root_resp:
            root_status = root_resp.status
            root_html = root_resp.read().decode("utf-8", errors="replace")
        assert root_status == 200
        assert "<html" in root_html.lower()
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
