"""Opt-in snapshot visual framing and basic posture observation service."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision as mp_vision
from pydantic import BaseModel, Field

VISION_BASE_ETHICAL_NOTICE = (
    "Snapshot-based framing check only (not continuous video monitoring). "
    "Does not perform facial recognition, identity inference, emotion detection, or attractiveness judgments."
)


class VisionMetrics(BaseModel):
    """Persisted geometric framing/posture snapshot observations (no raw images stored)."""

    detector_used: str = Field(description="'mediapipe_tasks' or 'opencv_haar_fallback'")
    face_visible: bool
    upper_body_visible: bool | None = None
    horizontal_position: str
    vertical_position: str
    distance_framing: str
    camera_facing: str
    posture_observation: str
    recommendations: list[str] = Field(default_factory=list)
    limitation_notice: str


@dataclass(frozen=True)
class VisionAnalysisResult:
    """Outcome of decoding and analysing a single opt-in camera snapshot."""

    success: bool
    message: str
    metrics: VisionMetrics | None = None


class VisionService:
    """Analyses opt-in camera snapshots via MediaPipe Tasks or OpenCV Haar fallback."""

    def __init__(
        self,
        face_task_path: Path | None = None,
        pose_task_path: Path | None = None,
    ) -> None:
        self._face_task_path = face_task_path
        self._pose_task_path = pose_task_path
        self._face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )

    @staticmethod
    def parse_metrics_json(metrics_json: str | None) -> VisionMetrics | None:
        """Safely deserialize saved VisionMetrics JSON."""
        if not metrics_json or metrics_json.strip() in {"", "{}"}:
            return None
        try:
            return VisionMetrics.model_validate_json(metrics_json)
        except Exception:
            return None

    def has_mediapipe_assets(self) -> bool:
        """Return True when at least one MediaPipe Tasks .task model asset is available."""
        face_ok = self._face_task_path is not None and self._face_task_path.is_file()
        pose_ok = self._pose_task_path is not None and self._pose_task_path.is_file()
        return face_ok or pose_ok

    def analyze_snapshot(self, image_bytes: bytes) -> VisionAnalysisResult:
        """Decode image bytes in memory, compute framing metrics, and discard frame immediately."""
        if not image_bytes:
            return VisionAnalysisResult(False, "Captured camera snapshot is empty.")

        frame_bgr = None
        frame_rgb = None
        try:
            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame_bgr is None or frame_bgr.size == 0:
                return VisionAnalysisResult(False, "Unable to decode camera snapshot image.")

            height, width = frame_bgr.shape[:2]
            if height < 40 or width < 40:
                return VisionAnalysisResult(False, "Camera snapshot resolution is too small to inspect.")

            if self.has_mediapipe_assets():
                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                metrics = self._analyze_with_mediapipe_tasks(frame_rgb, width=width, height=height)
            else:
                metrics = self._analyze_with_opencv_haar(frame_bgr, width=width, height=height)

            return VisionAnalysisResult(
                success=True,
                message=f"Snapshot framing check completed using {metrics.detector_used}.",
                metrics=metrics,
            )
        finally:
            del frame_bgr
            del frame_rgb

    def _analyze_with_mediapipe_tasks(
        self,
        frame_rgb: np.ndarray,
        width: int,
        height: int,
    ) -> VisionMetrics:
        """Run MediaPipe Tasks FaceLandmarker and/or PoseLandmarker when .task models exist."""
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
        face_visible = False
        upper_body_visible: bool | None = None
        h_pos = "NOT DETECTED"
        v_pos = "NOT DETECTED"
        dist_label = "UNKNOWN"
        facing_label = "NOT DETECTED"
        posture_label = "Not measured (pose model asset not provided)"
        recs: list[str] = []

        if self._face_task_path is not None and self._face_task_path.is_file():
            options = mp_vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self._face_task_path)),
                num_faces=1,
            )
            with mp_vision.FaceLandmarker.create_from_options(options) as landmarker:
                face_res = landmarker.detect(mp_image)
            if face_res.face_landmarks:
                face_visible = True
                lms = face_res.face_landmarks[0]
                xs = [pt.x for pt in lms]
                ys = [pt.y for pt in lms]
                cx = (min(xs) + max(xs)) / 2.0
                cy = (min(ys) + max(ys)) / 2.0
                box_h = max(ys) - min(ys)
                h_pos, v_pos, dist_label = self._classify_framing(cx, cy, box_h)

                # Basic horizontal head-facing check using nose tip (1) vs outer eye corners (33, 263)
                if len(lms) > 263:
                    nose_x = lms[1].x
                    left_eye_x = lms[33].x
                    right_eye_x = lms[263].x
                    eye_mid = (left_eye_x + right_eye_x) / 2.0
                    eye_span = max(1e-4, abs(right_eye_x - left_eye_x))
                    yaw_offset = abs(nose_x - eye_mid) / eye_span
                    facing_label = "FACING CAMERA" if yaw_offset <= 0.25 else "HEAD TURNED SLIGHTLY"
                else:
                    facing_label = "FACE DETECTED"

        if self._pose_task_path is not None and self._pose_task_path.is_file():
            pose_opts = mp_vision.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self._pose_task_path)),
                num_poses=1,
            )
            with mp_vision.PoseLandmarker.create_from_options(pose_opts) as pose_lm:
                pose_res = pose_lm.detect(mp_image)
            if pose_res.pose_landmarks:
                plms = pose_res.pose_landmarks[0]
                if len(plms) > 12:
                    l_sh, r_sh = plms[11], plms[12]
                    upper_body_visible = (l_sh.visibility or 0.0) > 0.3 or (r_sh.visibility or 0.0) > 0.3
                    shoulder_dy = abs(l_sh.y - r_sh.y)
                    posture_label = (
                        "LEVEL SHOULDERS"
                        if shoulder_dy <= 0.05
                        else "SLIGHT SHOULDER TILT DETECTED"
                    )
                    if not face_visible and len(plms) > 0:
                        nose = plms[0]
                        h_pos, v_pos, _ = self._classify_framing(nose.x, nose.y, 0.28)
            else:
                upper_body_visible = False

        recs = self._build_recommendations(
            face_visible=face_visible,
            h_pos=h_pos,
            v_pos=v_pos,
            dist_label=dist_label,
            facing_label=facing_label,
            posture_label=posture_label,
        )
        return VisionMetrics(
            detector_used="mediapipe_tasks",
            face_visible=face_visible,
            upper_body_visible=upper_body_visible,
            horizontal_position=h_pos,
            vertical_position=v_pos,
            distance_framing=dist_label,
            camera_facing=facing_label,
            posture_observation=posture_label,
            recommendations=recs,
            limitation_notice=(
                f"{VISION_BASE_ETHICAL_NOTICE} Measured via MediaPipe Tasks landmark geometry on this single snapshot."
            ),
        )

    def _analyze_with_opencv_haar(
        self,
        frame_bgr: np.ndarray,
        width: int,
        height: int,
    ) -> VisionMetrics:
        """Fallback framing check using OpenCV frontal Haar cascade when .task assets are absent."""
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        faces = ()
        if not self._face_cascade.empty():
            faces = self._face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=4,
                minSize=(max(30, width // 12), max(30, height // 12)),
            )

        if len(faces) == 0:
            return VisionMetrics(
                detector_used="opencv_haar_fallback",
                face_visible=False,
                upper_body_visible=None,
                horizontal_position="NOT DETECTED",
                vertical_position="NOT DETECTED",
                distance_framing="NOT DETECTED",
                camera_facing="Frontal face not detected (Haar fallback)",
                posture_observation="Not measured (OpenCV Haar fallback checks face presence/framing only, not shoulder posture)",
                recommendations=[
                    "No frontal face was detected in this snapshot. Ensure adequate front lighting and face the camera directly."
                ],
                limitation_notice=(
                    f"{VISION_BASE_ETHICAL_NOTICE} OpenCV Haar fallback provides approximate frontal-face "
                    "presence and centering only—it does not provide equivalent shoulder-posture or 3D head-orientation analysis."
                ),
            )

        # Pick largest detected face bounding box
        x, y, w, h = max(faces, key=lambda rect: int(rect[2]) * int(rect[3]))
        cx = (x + w / 2.0) / float(width)
        cy = (y + h / 2.0) / float(height)
        box_h_ratio = h / float(height)
        h_pos, v_pos, dist_label = self._classify_framing(cx, cy, box_h_ratio)

        # Upper-body presence heuristic: check whether frame leaves headroom below face for shoulders
        upper_body_in_frame = (y + h) < (height * 0.88)
        facing_label = "Frontal face detected (Haar cascade; approximate only)"
        posture_note = (
            "Face/upper-frame margin visible; full shoulder-posture tilt requires MediaPipe PoseLandmarker .task asset"
            if upper_body_in_frame
            else "Face sits near bottom edge of frame; step back or tilt camera slightly down for upper-body margin"
        )

        recs = self._build_recommendations(
            face_visible=True,
            h_pos=h_pos,
            v_pos=v_pos,
            dist_label=dist_label,
            facing_label=facing_label,
            posture_label=posture_note,
        )
        return VisionMetrics(
            detector_used="opencv_haar_fallback",
            face_visible=True,
            upper_body_visible=upper_body_in_frame,
            horizontal_position=h_pos,
            vertical_position=v_pos,
            distance_framing=dist_label,
            camera_facing=facing_label,
            posture_observation=posture_note,
            recommendations=recs,
            limitation_notice=(
                f"{VISION_BASE_ETHICAL_NOTICE} OpenCV Haar fallback provides approximate frontal-face "
                "presence and centering only—it does not provide equivalent shoulder-posture or 3D head-orientation analysis."
            ),
        )

    @staticmethod
    def _classify_framing(cx: float, cy: float, box_h_ratio: float) -> tuple[str, str, str]:
        if cx < 0.35:
            h_pos = "SHIFTED LEFT"
        elif cx > 0.65:
            h_pos = "SHIFTED RIGHT"
        else:
            h_pos = "CENTERED"

        if cy < 0.25:
            v_pos = "TOO HIGH IN FRAME"
        elif cy > 0.72:
            v_pos = "TOO LOW IN FRAME"
        else:
            v_pos = "WELL FRAMED VERTICALLY"

        if box_h_ratio < 0.16:
            dist = "TOO FAR FROM CAMERA"
        elif box_h_ratio > 0.62:
            dist = "TOO CLOSE TO CAMERA"
        else:
            dist = "GOOD DISTANCE"

        return h_pos, v_pos, dist

    @staticmethod
    def _build_recommendations(
        face_visible: bool,
        h_pos: str,
        v_pos: str,
        dist_label: str,
        facing_label: str,
        posture_label: str,
    ) -> list[str]:
        if not face_visible:
            return ["Ensure you are centered and well-lit if taking another framing snapshot."]
        recs: list[str] = []
        if h_pos != "CENTERED":
            recs.append(f"Adjust camera or seating slightly—subject is {h_pos.lower()}.")
        if v_pos != "WELL FRAMED VERTICALLY":
            recs.append(f"Adjust camera height—subject is {v_pos.lower()}.")
        if dist_label != "GOOD DISTANCE":
            recs.append(f"Adjust distance—{dist_label.lower()}.")
        if "TURNED" in facing_label:
            recs.append("Keep gaze directed toward the camera lens during key answers.")
        if "TILT" in posture_label:
            recs.append("Sit upright with balanced shoulders.")
        if not recs:
            recs.append("Framing looks centered and balanced for a webcam interview.")
        return recs

    @classmethod
    def summarize_session_vision(cls, turns: list) -> dict[str, object] | None:
        """Aggregate opt-in snapshot VisionMetrics across turns for reporting."""
        parsed: list[VisionMetrics] = []
        for turn in turns:
            m = cls.parse_metrics_json(getattr(turn, "vision_metrics_json", None))
            if m is not None:
                parsed.append(m)
        if not parsed:
            return None

        visible_count = sum(1 for m in parsed if m.face_visible)
        centered_count = sum(1 for m in parsed if m.face_visible and m.horizontal_position == "CENTERED")
        detectors = list(dict.fromkeys(m.detector_used for m in parsed))
        return {
            "snapshots_analyzed": len(parsed),
            "face_visible_snapshots": visible_count,
            "centered_snapshots": centered_count,
            "detectors_used": detectors,
            "latest_posture_observation": parsed[-1].posture_observation,
            "latest_facing_observation": parsed[-1].camera_facing,
            "limitation_notice": parsed[-1].limitation_notice,
        }
