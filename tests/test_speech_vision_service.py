"""Unit and integration tests for Phase 5 SpeechService and VisionService."""

from __future__ import annotations

import io
import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from src.db.connection import init_db
from src.db.repositories import (
    ReportRepository,
    ResumeRepository,
    SessionRepository,
    UserRepository,
)
from src.services.auth_service import AuthService
from src.services.evaluation_service import EvaluationService
from src.services.interviewer_service import InterviewerService
from src.services.speech_service import SpeechService
from src.services.vision_service import VisionService


def _build_wav_bytes(segments: list[tuple[float, float]], sample_rate: int = 16000) -> bytes:
    """Create 16-bit mono PCM WAV bytes from (duration_s, amplitude) segments."""
    pcm = bytearray()
    freq = 220.0
    for dur_s, amp in segments:
        n_samples = int(dur_s * sample_rate)
        for i in range(n_samples):
            val = int(amp * 32767.0 * math.sin(2.0 * math.pi * freq * (i / sample_rate))) if amp > 0 else 0
            pcm.extend(struct.pack("<h", max(-32768, min(32767, val))))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))
    return buf.getvalue()


def _build_jpeg_bytes(width: int = 320, height: int = 240) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", img)
    assert ok
    return encoded.tobytes()


def test_context_aware_filler_detection_avoids_false_positives() -> None:
    meaningful = (
        "Lists are like dynamic arrays in Python, so appending is fast and this actually helps "
        "because it is basically a resizable buffer."
    )
    count_clean, breakdown_clean = SpeechService.detect_filler_words(meaningful)
    assert count_clean == 0
    assert breakdown_clean == {}

    hesitant = "Um, like, I used Python, so, actually, I built it, you know, basically, uh, fast."
    count_fill, breakdown_fill = SpeechService.detect_filler_words(hesitant)
    assert count_fill >= 6
    assert breakdown_fill["um"] == 1
    assert breakdown_fill["uh"] == 1
    assert breakdown_fill["like"] == 1
    assert breakdown_fill["you know"] == 1


def test_wav_acoustics_pauses_and_wpm_distinction() -> None:
    # 1.5s speech + 1.6s silence + 1.5s speech + 1.4s silence = 6.0s total, 2 significant pauses
    wav_bytes = _build_wav_bytes([(1.5, 0.4), (1.6, 0.0), (1.5, 0.4), (1.4, 0.0)])
    acoustics = SpeechService.analyze_wav_acoustics(wav_bytes)
    assert acoustics["total_duration_seconds"] == 6.0
    assert acoustics["significant_pause_count"] == 2
    assert float(acoustics["total_pause_seconds"]) >= 2.5
    assert float(acoustics["active_speaking_seconds"]) < 6.0

    # Mock faster-whisper returning 12 words -> active WPM > overall WPM
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (
        [SimpleNamespace(text="Lists are mutable sequences whereas tuples are immutable sequences in Python projects.")],
        None,
    )
    svc = SpeechService()
    with patch.object(svc, "_get_whisper_model", return_value=mock_model):
        res = svc.analyze_audio(wav_bytes, allow_cloud_stt=False)

    assert res.success is True and res.metrics is not None
    assert res.metrics.stt_engine == "faster-whisper"
    assert res.metrics.word_count == 12
    assert res.metrics.active_speaking_wpm > res.metrics.overall_wpm
    assert "do not measure intelligence" in res.metrics.limitation_notice.lower()


def test_speech_error_handling_temp_cleanup_and_cloud_consent_gate(tmp_path: Path) -> None:
    svc = SpeechService(gemini_client=MagicMock())

    # Reject empty, corrupted, short, and silent audio
    assert not svc.analyze_audio(b"").success
    assert not svc.analyze_audio(b"not a wav").success
    assert not svc.analyze_audio(_build_wav_bytes([(0.1, 0.4)])).success
    silent_res = svc.analyze_audio(_build_wav_bytes([(1.5, 0.0)]))
    assert not silent_res.success and "no audible speech" in silent_res.message.lower()

    # Temp file deleted even when Whisper raises, and cloud STT NOT called without consent
    wav_bytes = _build_wav_bytes([(1.5, 0.4)])
    created_paths: list[Path] = []
    real_ntf = __import__("tempfile").NamedTemporaryFile

    def _tracking_ntf(*args, **kwargs):
        f = real_ntf(*args, **kwargs)
        created_paths.append(Path(f.name))
        return f

    failing_model = MagicMock()
    failing_model.transcribe.side_effect = RuntimeError("Model download blocked offline")

    with patch("src.services.speech_service.tempfile.NamedTemporaryFile", side_effect=_tracking_ntf), patch.object(
        svc, "_get_whisper_model", return_value=failing_model
    ):
        no_consent_res = svc.analyze_audio(wav_bytes, allow_cloud_stt=False)

    assert not no_consent_res.success
    assert svc._gemini.transcribe_audio.call_count == 0
    assert created_paths and all(not p.exists() for p in created_paths)

    # With explicit cloud consent, Gemini audio fallback is permitted
    svc._gemini.transcribe_audio.return_value = "Python uses dynamic typing."
    with patch.object(svc, "_get_whisper_model", return_value=failing_model):
        cloud_res = svc.analyze_audio(wav_bytes, allow_cloud_stt=True)
    assert cloud_res.success is True and cloud_res.metrics is not None
    assert cloud_res.metrics.stt_engine == "gemini-audio-optin"
    assert svc._gemini.transcribe_audio.call_count == 1


def test_vision_service_opencv_haar_fallback_and_mediapipe_tasks(tmp_path: Path) -> None:
    # Blank image -> OpenCV Haar fallback reports face_visible=False with clear limitations
    vis_haar = VisionService()
    blank_res = vis_haar.analyze_snapshot(_build_jpeg_bytes())
    assert blank_res.success is True and blank_res.metrics is not None
    assert blank_res.metrics.detector_used == "opencv_haar_fallback"
    assert blank_res.metrics.face_visible is False
    assert "not continuous video" in blank_res.metrics.limitation_notice.lower()
    assert "does not provide equivalent shoulder-posture" in blank_res.metrics.limitation_notice.lower()

    # Corrupted/empty bytes rejected cleanly
    assert not vis_haar.analyze_snapshot(b"").success
    assert not vis_haar.analyze_snapshot(b"corrupt jpeg").success

    # Mocked Haar detection centered face box -> CENTERED + disclaimer preserved
    mock_cascade = MagicMock()
    mock_cascade.empty.return_value = False
    mock_cascade.detectMultiScale.return_value = [(110, 60, 100, 100)]
    with patch.object(vis_haar, "_face_cascade", mock_cascade):
        centered_res = vis_haar.analyze_snapshot(_build_jpeg_bytes(320, 240))
    assert centered_res.success is True and centered_res.metrics is not None
    assert centered_res.metrics.face_visible is True
    assert centered_res.metrics.horizontal_position == "CENTERED"
    assert "requires mediapipe poselandmarker" in centered_res.metrics.posture_observation.lower()

    # Mocked MediaPipe Tasks FaceLandmarker + PoseLandmarker when .task assets exist
    face_task = tmp_path / "face_landmarker.task"
    pose_task = tmp_path / "pose_landmarker_lite.task"
    face_task.write_bytes(b"stub-task")
    pose_task.write_bytes(b"stub-task")
    vis_mp = VisionService(face_task_path=face_task, pose_task_path=pose_task)

    fake_face_lms = [SimpleNamespace(x=0.5, y=0.45) for _ in range(270)]
    fake_face_lms[33] = SimpleNamespace(x=0.42, y=0.40)
    fake_face_lms[263] = SimpleNamespace(x=0.58, y=0.40)
    fake_face_lms[1] = SimpleNamespace(x=0.50, y=0.46)
    fake_face_ctx = MagicMock()
    fake_face_ctx.__enter__.return_value.detect.return_value = SimpleNamespace(face_landmarks=[fake_face_lms])

    fake_pose_lms = [SimpleNamespace(x=0.5, y=0.5, visibility=0.9) for _ in range(15)]
    fake_pose_lms[11] = SimpleNamespace(x=0.35, y=0.72, visibility=0.95)
    fake_pose_lms[12] = SimpleNamespace(x=0.65, y=0.73, visibility=0.95)
    fake_pose_ctx = MagicMock()
    fake_pose_ctx.__enter__.return_value.detect.return_value = SimpleNamespace(pose_landmarks=[[pt for pt in fake_pose_lms]])

    with patch("src.services.vision_service.mp_vision.FaceLandmarker.create_from_options", return_value=fake_face_ctx), patch(
        "src.services.vision_service.mp_vision.PoseLandmarker.create_from_options", return_value=fake_pose_ctx
    ):
        mp_res = vis_mp.analyze_snapshot(_build_jpeg_bytes(320, 240))

    assert mp_res.success is True and mp_res.metrics is not None
    assert mp_res.metrics.detector_used == "mediapipe_tasks"
    assert mp_res.metrics.face_visible is True
    assert mp_res.metrics.upper_body_visible is True
    assert mp_res.metrics.camera_facing == "FACING CAMERA"
    assert mp_res.metrics.posture_observation == "LEVEL SHOULDERS"


def test_voice_and_vision_metrics_persist_and_integrate_with_phase4_evaluation(tmp_path: Path) -> None:
    db_path = tmp_path / "p5_integ.db"
    init_db(db_path)
    user_repo = UserRepository(db_path)
    session_repo = SessionRepository(db_path)
    report_repo = ReportRepository(db_path)
    resume_repo = ResumeRepository(db_path)

    user = AuthService(user_repo).register_user("p5@college.edu", "P5 Student", "PassWord123").user
    assert user is not None

    interviewer = InterviewerService(
        session_repo=session_repo,
        gemini_client=MagicMock(),
        resume_repo=resume_repo,
    )
    # Trigger deterministic fallback start cleanly
    from src.ai.gemini_client import GeminiConfigurationError

    interviewer._gemini.generate_structured.side_effect = GeminiConfigurationError("offline")
    start_res = interviewer.start_interview(
        user_id=user.id,
        role_title="Junior Python Developer",
        category="Technical",
        difficulty="Fresher / Entry Level",
        duration_minutes=10,
        speech_enabled=True,
        camera_enabled=True,
        allow_fallback=True,
    )
    assert start_res.session is not None and start_res.first_turn is not None

    wav_bytes = _build_wav_bytes([(2.0, 0.4), (1.2, 0.0), (1.8, 0.4)])
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (
        [SimpleNamespace(text="Lists are mutable whereas tuples are immutable in Python.")],
        None,
    )
    speech_svc = SpeechService()
    with patch.object(speech_svc, "_get_whisper_model", return_value=mock_model):
        sp_res = speech_svc.analyze_audio(wav_bytes)
    assert sp_res.success and sp_res.metrics is not None

    vis_res = VisionService().analyze_snapshot(_build_jpeg_bytes())
    assert vis_res.success and vis_res.metrics is not None

    closed = interviewer.end_interview_early(
        session_id=start_res.session.id,
        user_id=user.id,
        current_turn_id=start_res.first_turn.id,
        draft_answer=sp_res.transcript,
        duration_seconds=sp_res.metrics.total_duration_seconds,
        answer_mode="voice",
        speech_metrics_json=sp_res.metrics.model_dump_json(),
        vision_metrics_json=vis_res.metrics.model_dump_json(),
    )
    assert closed is not None and closed.status == "completed"

    eval_svc = EvaluationService(
        session_repo=session_repo,
        report_repo=report_repo,
        gemini_client=interviewer._gemini,
        resume_repo=resume_repo,
    )
    eval_res = eval_svc.evaluate_session(closed.id, user.id, allow_fallback=True)
    assert eval_res.success is True

    turns = session_repo.list_session_turns(closed.id)
    assert turns[0].answer_mode == "voice"
    assert SpeechService.summarize_session_speech(turns) is not None
    assert VisionService.summarize_session_vision(turns) is not None
