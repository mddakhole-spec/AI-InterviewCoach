"""Local-first speech recording analysis, faster-whisper STT, and pause/filler metrics."""

from __future__ import annotations

import io
import os
import re
import tempfile
import threading
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
from pydantic import BaseModel, Field
from scipy.ndimage import uniform_filter1d

from src.ai.gemini_client import GeminiAPIError, GeminiClient, GeminiConfigurationError

MIN_AUDIO_SECONDS = 0.4
MAX_AUDIO_SECONDS = 300.0
SIGNIFICANT_PAUSE_SECONDS = 1.0
SPEECH_LIMITATION_NOTICE = (
    "Automated speech metrics (speaking rate, pauses, and filler counts) measure mechanical "
    "pacing only. They do not measure intelligence, competence, confidence, or interview suitability."
)

# Hesitation markers that are genuine fillers in almost any interview transcript
_UNAMBIGUOUS_FILLERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("um", re.compile(r"\b(?:um+)\b", re.IGNORECASE)),
    ("uh", re.compile(r"\b(?:uh+)\b", re.IGNORECASE)),
    ("er/erm", re.compile(r"\b(?:er|erm)\b", re.IGNORECASE)),
    ("ah", re.compile(r"\b(?:ah+)\b", re.IGNORECASE)),
    ("you know", re.compile(r"\byou\s+know\b", re.IGNORECASE)),
    ("i mean", re.compile(r"(?:^|[,.!?]\s*)\bi\s+mean\b(?=\s*,|\s+um|\s+uh|\s+like|$)", re.IGNORECASE)),
)

# Context-sensitive words: only counted when punctuated/hesitated as discourse fillers
_CONTEXTUAL_FILLERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "like",
        re.compile(
            r"(?:,\s*\blike\b\s*,|\blike\s*,|\b(?:um+|uh+|er+|erm)\s*,?\s*\blike\b|\blike\s+\blike\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "so",
        re.compile(
            r"(?:(?:^|[.!?]\s*)\bso\s*,|\b(?:um+|uh+)\s*,?\s*\bso\b|\bso\s+\bso\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "actually",
        re.compile(
            r"(?:(?:^|[,.!?]\s*)\bactually\s*,|\b(?:um+|uh+)\s*,?\s*\bactually\b|\bactually\s+\bactually\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "basically",
        re.compile(
            r"(?:(?:^|[,.!?]\s*)\bbasically\s*,|\b(?:um+|uh+)\s*,?\s*\bbasically\b|\bbasically\s+\bbasically\b)",
            re.IGNORECASE,
        ),
    ),
)


class SpeechMetrics(BaseModel):
    """Persisted objective acoustic and pacing observations for a spoken turn."""

    stt_engine: str = Field(description="'faster-whisper' or 'gemini-audio-optin'")
    word_count: int = Field(ge=0)
    total_duration_seconds: float = Field(ge=0.0)
    active_speaking_seconds: float = Field(ge=0.0)
    total_pause_seconds: float = Field(ge=0.0)
    significant_pause_count: int = Field(ge=0)
    longest_pause_seconds: float = Field(ge=0.0)
    overall_wpm: float = Field(ge=0.0)
    active_speaking_wpm: float = Field(ge=0.0)
    filler_count: int = Field(ge=0)
    filler_breakdown: dict[str, int] = Field(default_factory=dict)
    observations: list[str] = Field(default_factory=list)
    limitation_notice: str = Field(default=SPEECH_LIMITATION_NOTICE)


@dataclass(frozen=True)
class SpeechAnalysisResult:
    """Outcome of validating, transcribing, and analysing a spoken audio response."""

    success: bool
    message: str
    transcript: str = ""
    metrics: SpeechMetrics | None = None


_WHISPER_LOCK = threading.Lock()


class SpeechService:
    """Handles WAV acoustic pause analysis, local faster-whisper STT, and filler analysis."""

    def __init__(
        self,
        gemini_client: GeminiClient | None = None,
        whisper_model_size: str = "tiny",
        model_loader: Callable[[str], Any] | None = None,
    ) -> None:
        self._gemini = gemini_client
        self._whisper_model_size = whisper_model_size
        self._whisper_model = None
        self._model_loader = model_loader

    def _get_whisper_model(self):
        if self._model_loader is not None:
            return self._model_loader(self._whisper_model_size)
        if self._whisper_model is None:
            from faster_whisper import WhisperModel

            self._whisper_model = WhisperModel(
                self._whisper_model_size,
                device="cpu",
                compute_type="int8",
            )
        return self._whisper_model

    @staticmethod
    def parse_metrics_json(metrics_json: str | None) -> SpeechMetrics | None:
        """Safely deserialize saved SpeechMetrics JSON."""
        if not metrics_json or metrics_json.strip() in {"", "{}"}:
            return None
        try:
            return SpeechMetrics.model_validate_json(metrics_json)
        except Exception:
            return None

    @staticmethod
    def analyze_wav_acoustics(audio_bytes: bytes) -> dict[str, float | int]:
        """Extract duration, active speaking time, and significant pauses (>= 1.0s) from WAV bytes."""
        if not audio_bytes:
            raise ValueError("Audio recording is empty.")

        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                sample_rate = wf.getframerate()
                n_frames = wf.getnframes()
                raw_frames = wf.readframes(n_frames)
        except (wave.Error, EOFError) as exc:
            raise ValueError("Unsupported or corrupted WAV audio recording.") from exc

        if sample_rate <= 0 or n_frames <= 0:
            raise ValueError("Audio recording contains zero frames.")

        duration_s = n_frames / float(sample_rate)
        if duration_s < MIN_AUDIO_SECONDS:
            raise ValueError(
                f"Recording is too short ({duration_s:.1f}s). Record at least {MIN_AUDIO_SECONDS:.1f}s."
            )
        if duration_s > MAX_AUDIO_SECONDS:
            raise ValueError(
                f"Recording exceeds the {int(MAX_AUDIO_SECONDS)}s per-answer limit."
            )

        if sample_width == 2:
            samples = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
        elif sample_width == 1:
            samples = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif sample_width == 4:
            samples = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:
            raise ValueError(f"Unsupported WAV sample width: {sample_width * 8}-bit.")

        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1)

        if samples.size == 0:
            raise ValueError("Audio recording contains no PCM samples.")

        peak_rms = float(np.sqrt(np.mean(samples**2)))
        if peak_rms < 0.0015:
            raise ValueError(
                "No audible speech signal detected in the recording. Check your microphone input level."
            )

        # Compute 50 ms frame RMS energy and smooth lightly with scipy
        hop = max(1, int(0.05 * sample_rate))
        usable = (samples.size // hop) * hop
        if usable == 0:
            return {
                "total_duration_seconds": round(duration_s, 2),
                "active_speaking_seconds": round(duration_s, 2),
                "total_pause_seconds": 0.0,
                "significant_pause_count": 0,
                "longest_pause_seconds": 0.0,
            }

        frames = samples[:usable].reshape(-1, hop)
        rms = np.sqrt(np.mean(frames**2, axis=1))
        smoothed_rms = uniform_filter1d(rms, size=3, mode="nearest")

        # Adaptive threshold relative to 90th-percentile speech level
        ref_level = float(np.percentile(smoothed_rms, 90))
        silence_threshold = max(0.006, 0.14 * ref_level)
        is_silent = smoothed_rms < silence_threshold

        frame_duration = hop / float(sample_rate)
        min_pause_frames = max(1, int(round(SIGNIFICANT_PAUSE_SECONDS / frame_duration)))

        pause_runs: list[float] = []
        run_len = 0
        for silent in is_silent:
            if silent:
                run_len += 1
            else:
                if run_len >= min_pause_frames:
                    pause_runs.append(run_len * frame_duration)
                run_len = 0
        if run_len >= min_pause_frames:
            pause_runs.append(run_len * frame_duration)

        total_pause_s = min(duration_s, sum(pause_runs))
        active_s = max(0.0, duration_s - total_pause_s)
        longest_pause_s = max(pause_runs) if pause_runs else 0.0

        return {
            "total_duration_seconds": round(duration_s, 2),
            "active_speaking_seconds": round(active_s, 2),
            "total_pause_seconds": round(total_pause_s, 2),
            "significant_pause_count": len(pause_runs),
            "longest_pause_seconds": round(longest_pause_s, 2),
        }

    @staticmethod
    def detect_filler_words(transcript: str) -> tuple[int, dict[str, int]]:
        """Detect filler occurrences while minimizing false positives on meaningful prose."""
        if not transcript.strip():
            return 0, {}

        breakdown: dict[str, int] = {}
        for label, pattern in _UNAMBIGUOUS_FILLERS + _CONTEXTUAL_FILLERS:
            matches = pattern.findall(transcript)
            if matches:
                breakdown[label] = len(matches)
        return sum(breakdown.values()), breakdown

    def transcribe_locally(self, audio_bytes: bytes) -> str:
        """Transcribe WAV bytes locally via faster-whisper, deleting temp file in finally."""
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                tmp_file.write(audio_bytes)
                tmp_path = tmp_file.name

            with _WHISPER_LOCK:
                model = self._get_whisper_model()
                segments, _info = model.transcribe(tmp_path, language="en", vad_filter=True)
                text = " ".join(seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()).strip()
            return text
        finally:
            if tmp_path:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except OSError:
                    pass

    def analyze_audio(
        self,
        audio_bytes: bytes,
        allow_cloud_stt: bool = False,
    ) -> SpeechAnalysisResult:
        """Analyze WAV acoustics, transcribe locally (or opt-in cloud), and compute metrics."""
        try:
            acoustics = self.analyze_wav_acoustics(audio_bytes)
        except ValueError as exc:
            return SpeechAnalysisResult(False, str(exc))

        transcript = ""
        stt_engine = "faster-whisper"
        local_error: str | None = None

        try:
            transcript = self.transcribe_locally(audio_bytes)
        except Exception as exc:
            local_error = str(exc)

        if not transcript and allow_cloud_stt:
            if self._gemini is None:
                return SpeechAnalysisResult(False, "Cloud speech transcription is unavailable.")
            try:
                transcript = self._gemini.transcribe_audio(audio_bytes, mime_type="audio/wav")
                stt_engine = "gemini-audio-optin"
            except (GeminiConfigurationError, GeminiAPIError) as exc:
                return SpeechAnalysisResult(
                    False,
                    f"Local transcription failed ({local_error or 'no transcript'}) and opt-in Gemini audio failed: {exc}",
                )

        if not transcript:
            if local_error:
                return SpeechAnalysisResult(
                    False,
                    "Local faster-whisper transcription could not run (for example, first-run model download "
                    "offline). You can type your response or opt in to Gemini audio transcription if configured.",
                )
            return SpeechAnalysisResult(
                False,
                "No recognizable words were transcribed from the recording. Speak clearly or type your response.",
            )

        words = re.findall(r"[A-Za-z0-9'_-]+", transcript)
        word_count = len(words)
        total_s = float(acoustics["total_duration_seconds"])
        active_s = float(acoustics["active_speaking_seconds"])

        overall_wpm = round((word_count / total_s) * 60.0, 1) if total_s > 0 else 0.0
        active_wpm = round((word_count / active_s) * 60.0, 1) if active_s >= 1.0 else overall_wpm
        filler_count, filler_breakdown = self.detect_filler_words(transcript)

        observations = self._build_delivery_observations(
            overall_wpm=overall_wpm,
            active_wpm=active_wpm,
            pause_count=int(acoustics["significant_pause_count"]),
            total_pause_s=float(acoustics["total_pause_seconds"]),
            filler_count=filler_count,
            word_count=word_count,
        )

        metrics = SpeechMetrics(
            stt_engine=stt_engine,
            word_count=word_count,
            total_duration_seconds=total_s,
            active_speaking_seconds=active_s,
            total_pause_seconds=float(acoustics["total_pause_seconds"]),
            significant_pause_count=int(acoustics["significant_pause_count"]),
            longest_pause_seconds=float(acoustics["longest_pause_seconds"]),
            overall_wpm=overall_wpm,
            active_speaking_wpm=active_wpm,
            filler_count=filler_count,
            filler_breakdown=filler_breakdown,
            observations=observations,
            limitation_notice=SPEECH_LIMITATION_NOTICE,
        )
        return SpeechAnalysisResult(
            success=True,
            message=f"Transcribed {word_count} word(s) locally via {stt_engine}. Review and edit below before submitting.",
            transcript=transcript,
            metrics=metrics,
        )

    @staticmethod
    def _build_delivery_observations(
        overall_wpm: float,
        active_wpm: float,
        pause_count: int,
        total_pause_s: float,
        filler_count: int,
        word_count: int,
    ) -> list[str]:
        notes: list[str] = []
        if word_count < 5:
            notes.append("Very brief spoken sample; pacing rates are less informative on fewer than 5 words.")
        elif active_wpm > 175:
            notes.append(
                f"Active speaking rate ({active_wpm:.0f} WPM) is brisk; slowing slightly on key definitions can improve listener comprehension."
            )
        elif active_wpm < 95:
            notes.append(
                f"Active speaking rate ({active_wpm:.0f} WPM) is deliberate and measured."
            )
        else:
            notes.append(
                f"Active speaking rate ({active_wpm:.0f} WPM; overall {overall_wpm:.0f} WPM including pauses) is in a steady conversational range."
            )

        if pause_count > 0:
            notes.append(
                f"Detected {pause_count} pause(s) of >= {SIGNIFICANT_PAUSE_SECONDS:.0f}s totaling {total_pause_s:.1f}s; short deliberate pauses are natural for organizing thoughts."
            )
        else:
            notes.append("No extended pauses (>= 1.0s) detected.")

        if filler_count > 0:
            notes.append(
                f"Detected {filler_count} filler occurrence(s); replacing hesitations with a brief silent breath often sounds clearer."
            )
        else:
            notes.append("No notable filler hesitations detected in this response.")
        return notes

    @classmethod
    def summarize_session_speech(cls, turns: list) -> dict[str, object] | None:
        """Aggregate turn-level SpeechMetrics across an interview session for reporting."""
        parsed: list[SpeechMetrics] = []
        for turn in turns:
            m = cls.parse_metrics_json(getattr(turn, "speech_metrics_json", None))
            if m is not None:
                parsed.append(m)
        if not parsed:
            return None

        total_words = sum(m.word_count for m in parsed)
        total_dur = sum(m.total_duration_seconds for m in parsed)
        total_active = sum(m.active_speaking_seconds for m in parsed)
        total_pause = sum(m.total_pause_seconds for m in parsed)
        total_pause_count = sum(m.significant_pause_count for m in parsed)
        total_fillers = sum(m.filler_count for m in parsed)

        merged_fillers: dict[str, int] = {}
        for m in parsed:
            for k, v in m.filler_breakdown.items():
                merged_fillers[k] = merged_fillers.get(k, 0) + v

        avg_overall_wpm = round((total_words / total_dur) * 60.0, 1) if total_dur > 0 else 0.0
        avg_active_wpm = round((total_words / total_active) * 60.0, 1) if total_active >= 1.0 else avg_overall_wpm

        return {
            "spoken_turns": len(parsed),
            "total_words": total_words,
            "total_duration_seconds": round(total_dur, 1),
            "total_pause_seconds": round(total_pause, 1),
            "significant_pause_count": total_pause_count,
            "avg_overall_wpm": avg_overall_wpm,
            "avg_active_speaking_wpm": avg_active_wpm,
            "total_fillers": total_fillers,
            "filler_breakdown": merged_fillers,
            "engines_used": list(dict.fromkeys(m.stt_engine for m in parsed)),
            "limitation_notice": SPEECH_LIMITATION_NOTICE,
        }
