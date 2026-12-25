"""Unified MediaPipe Tasks PoseLandmarker detector with SHA-256 verification and safe multi-person selection."""
import atexit
import hashlib
import os
import threading
from typing import Any

# Confirmed SHA-256 for official Google MediaPipe PoseLandmarker Full (float16, 9,398,198 B, Apache-2.0)
# Source: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task
# Referenced by google-ai-edge/mediapipe-samples download_models.sh and litert-community/MediaPipe-PoseLandmarker-Full.
SHA256 = "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1"
MODEL_NAME = "mediapipe_pose_landmarker_full"

_lock = threading.Lock()
_model = None


class DetectorUnavailable(RuntimeError):
    """Raised when MediaPipe runtime or verified pose model file is unavailable."""


def model_path() -> str:
    return os.getenv("POSE_MODEL_PATH", "models/pose_landmarker_full.task")


def expected_sha256() -> str:
    return os.getenv("POSE_MODEL_SHA256", SHA256)


def valid(p: str) -> bool:
    """Verify the pose model file exists and matches the configured SHA-256 checksum."""
    if not os.path.isfile(p):
        return False
    with open(p, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest() == expected_sha256()


def detector_status() -> dict[str, Any]:
    """Return honest runtime status without raising."""
    path = model_path()
    try:
        import mediapipe as mp
        mp_ver = getattr(mp, "__version__", "unknown")
        mp_ok = True
    except ImportError:
        mp_ver = "not_installed"
        mp_ok = False
    file_exists = os.path.isfile(path)
    checksum_ok = valid(path) if file_exists else False
    return {
        "model_name": MODEL_NAME,
        "mediapipe_installed": mp_ok,
        "mediapipe_version": mp_ver,
        "model_path_configured": path,
        "model_file_present": file_exists,
        "checksum_verified": checksum_ok,
        "ready": bool(mp_ok and checksum_ok),
    }


def detect(rgb):
    """Return the landmark list of each detected person (max 2 poses)."""
    global _model
    path = model_path()
    if _model is None and not valid(path):
        raise DetectorUnavailable(
            "Pose model is missing or fails its checksum. Run: python -m scripts.setup_model"
        )
    try:
        import mediapipe as mp
    except ImportError as exc:
        raise DetectorUnavailable("MediaPipe runtime is not installed in this environment") from exc

    with _lock:
        if _model is None:
            V = mp.tasks.vision
            _model = V.PoseLandmarker.create_from_options(
                V.PoseLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=path),
                    num_poses=2,
                )
            )
            atexit.register(close)
        return _model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).pose_landmarks


def select_primary_pose(poses: list) -> tuple[Any | None, int]:
    """Conservatively select the primary athlete pose when multiple people appear (highest mean visibility)."""
    if not poses:
        return None, 0
    if len(poses) == 1:
        return poses[0], 1

    def _mean_vis(pose) -> float:
        vals = [float(getattr(lm, "visibility", 0.0) or 0.0) for lm in pose]
        return sum(vals) / len(vals) if vals else 0.0

    best = max(poses, key=_mean_vis)
    return best, len(poses)


def close() -> None:
    global _model
    with _lock:
        if _model is not None:
            try:
                _model.close()
            except Exception:
                pass
            _model = None
