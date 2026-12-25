"""Real OpenCV video validation, metadata extraction, quality assessment, and safe frame sampling.

Never fabricates landmarks when a pose estimation runtime (e.g. MediaPipe) is unavailable.
"""
import hashlib
from pathlib import Path
from typing import Any
import cv2
import numpy as np

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_VIDEO_BYTES = 100 * 1024 * 1024  # 100 MB default
MAX_VIDEO_DURATION_SECONDS = 180.0
MIN_WIDTH = 160
MIN_HEIGHT = 120


def compute_file_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def mediapipe_available() -> dict[str, Any]:
    try:
        import mediapipe as mp
        return {
            "available": True,
            "model_name": "mediapipe_pose",
            "model_version": getattr(mp, "__version__", "unknown"),
        }
    except ImportError:
        return {
            "available": False,
            "model_name": "mediapipe_pose",
            "model_version": "not_installed",
        }


def inspect_video_file(file_path: Path) -> dict[str, Any]:
    """Validate and extract metadata + quality metrics from an actual video file via OpenCV."""
    if not file_path.exists() or not file_path.is_file():
        raise ValueError("Video file does not exist")
    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported video format '{file_path.suffix}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")
    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        raise ValueError("Video file is empty")
    if size_bytes > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds maximum allowed size ({MAX_VIDEO_BYTES // (1024 * 1024)} MB)")

    cap = cv2.VideoCapture(str(file_path))
    if not cap.isOpened():
        raise ValueError("Video file is corrupted or cannot be decoded")
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if width < MIN_WIDTH or height < MIN_HEIGHT:
            raise ValueError(f"Video resolution too low ({width}x{height}); minimum is {MIN_WIDTH}x{MIN_HEIGHT}")
        duration_s = round(frame_count / fps, 3) if fps > 0 and frame_count > 0 else 0.0
        if duration_s > MAX_VIDEO_DURATION_SECONDS:
            raise ValueError(f"Video duration ({duration_s:.1f}s) exceeds maximum ({MAX_VIDEO_DURATION_SECONDS:.0f}s)")

        # Sample up to 10 frames for blur (Laplacian variance) and brightness quality checks
        sample_step = max(1, frame_count // 10) if frame_count > 0 else 1
        blur_scores: list[float] = []
        brightness_scores: list[float] = []
        decoded_ok = 0
        idx = 0
        while decoded_ok < 10:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            blur_scores.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
            brightness_scores.append(float(np.mean(gray)))
            decoded_ok += 1
            idx += sample_step
            if frame_count > 0 and idx >= frame_count:
                break

        if decoded_ok == 0:
            raise ValueError("No valid video frames could be decoded")

        avg_blur = round(float(np.mean(blur_scores)), 2)
        avg_brightness = round(float(np.mean(brightness_scores)), 2)
        quality_warnings: list[str] = []
        if avg_blur < 40.0:
            quality_warnings.append("Low image sharpness detected (possible motion blur); landmark confidence may be reduced.")
        if avg_brightness < 45.0:
            quality_warnings.append("Video appears dark; increase lighting for more reliable pose tracking.")
        elif avg_brightness > 225.0:
            quality_warnings.append("Video appears overexposed; reduce backlighting.")

        return {
            "width": width,
            "height": height,
            "fps": round(fps, 3),
            "frame_count": frame_count,
            "duration_seconds": duration_s,
            "size_bytes": size_bytes,
            "sha256": compute_file_sha256(file_path),
            "quality": {
                "sampled_frames": decoded_ok,
                "avg_sharpness_laplacian": avg_blur,
                "avg_brightness": avg_brightness,
                "warnings": quality_warnings,
            },
        }
    finally:
        cap.release()


def sample_video_frames(file_path: Path, target_fps: float = 10.0, max_frames: int = 120) -> list[dict[str, Any]]:
    """Extract timestamp-preserving sampled frames with bounded memory usage."""
    cap = cv2.VideoCapture(str(file_path))
    if not cap.isOpened():
        raise ValueError("Cannot open video for frame sampling")
    try:
        src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        step = max(1, int(round(src_fps / max(1.0, target_fps))))
        frames: list[dict[str, Any]] = []
        idx = 0
        while len(frames) < max_frames:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if idx % step == 0:
                ts = round(idx / src_fps, 4) if src_fps > 0 else 0.0
                # Resize large frames for bounded compute
                h, w = frame.shape[:2]
                if w > 960:
                    scale = 960.0 / w
                    frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
                frames.append({"frame_index": idx, "timestamp_s": ts, "frame": frame})
            idx += 1
        return frames
    finally:
        cap.release()
