"""Plugin-style exercise-specific biomechanics analyzers (squat, deadlift, push_up, lunge, shoulder_press)."""
from dataclasses import dataclass
from typing import Any
from app.biomechanics.engine import detect_movement_patterns, segment_reps_from_signal


@dataclass(frozen=True)
class ExerciseAnalyzerSpec:
    exercise_id: str
    display_name: str
    analyzer_version: str
    primary_joint: str
    valid_camera_views: tuple[str, ...]
    required_landmarks: tuple[str, ...]
    target_rom_deg: float
    drop_threshold_deg: float
    min_confidence: float
    limitations: tuple[str, ...]


EXERCISE_ANALYZERS: dict[str, ExerciseAnalyzerSpec] = {
    "squat": ExerciseAnalyzerSpec(
        exercise_id="squat",
        display_name="Squat",
        analyzer_version="stage5.squat.v1",
        primary_joint="left_knee",
        valid_camera_views=("side", "front"),
        required_landmarks=("left_hip", "left_knee", "left_ankle", "left_shoulder"),
        target_rom_deg=70.0,
        drop_threshold_deg=20.0,
        min_confidence=0.5,
        limitations=(
            "Side view is best for depth and trunk inclination; front view is required for left/right knee tracking.",
            "Single-camera 2D estimates are not laboratory motion-capture accuracy.",
        ),
    ),
    "deadlift": ExerciseAnalyzerSpec(
        exercise_id="deadlift",
        display_name="Deadlift",
        analyzer_version="stage5.deadlift.v1",
        primary_joint="left_hip",
        valid_camera_views=("side",),
        required_landmarks=("left_shoulder", "left_hip", "left_knee", "left_ankle"),
        target_rom_deg=55.0,
        drop_threshold_deg=18.0,
        min_confidence=0.5,
        limitations=(
            "Bar path is only analyzed if a barbell object is reliably detected and tracked.",
            "Side view is required to evaluate trunk inclination relative to vertical.",
        ),
    ),
    "push_up": ExerciseAnalyzerSpec(
        exercise_id="push_up",
        display_name="Push-Up",
        analyzer_version="stage5.pushup.v1",
        primary_joint="left_elbow",
        valid_camera_views=("side", "diagonal"),
        required_landmarks=("left_shoulder", "left_elbow", "left_wrist", "left_hip"),
        target_rom_deg=65.0,
        drop_threshold_deg=20.0,
        min_confidence=0.5,
        limitations=(
            "Ensure full body from wrists to ankles stays in frame for trunk-alignment observations.",
        ),
    ),
    "lunge": ExerciseAnalyzerSpec(
        exercise_id="lunge",
        display_name="Lunge",
        analyzer_version="stage5.lunge.v1",
        primary_joint="left_knee",
        valid_camera_views=("side", "front"),
        required_landmarks=("left_hip", "left_knee", "left_ankle", "right_hip", "right_knee", "right_ankle"),
        target_rom_deg=60.0,
        drop_threshold_deg=18.0,
        min_confidence=0.5,
        limitations=(
            "Occlusion of the rear leg is common in pure side views; diagonal framing can help.",
        ),
    ),
    "shoulder_press": ExerciseAnalyzerSpec(
        exercise_id="shoulder_press",
        display_name="Shoulder Press",
        analyzer_version="stage5.press.v1",
        primary_joint="left_elbow",
        valid_camera_views=("front", "side"),
        required_landmarks=("left_shoulder", "left_elbow", "left_wrist", "right_shoulder", "right_elbow", "right_wrist"),
        target_rom_deg=70.0,
        drop_threshold_deg=20.0,
        min_confidence=0.5,
        limitations=(
            "Hands must remain inside the camera frame at full overhead lockout.",
        ),
    ),
}


def analyze_exercise_sequence(
    exercise: str,
    camera_view: str,
    timeline: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run the exercise-specific plugin analyzer against a frame-angle timeline."""
    spec = EXERCISE_ANALYZERS.get(exercise.lower())
    if spec is None:
        raise ValueError(f"Unsupported exercise '{exercise}'. Supported: {sorted(EXERCISE_ANALYZERS.keys())}")
    view_ok = camera_view in spec.valid_camera_views
    view_warning = None if view_ok else (
        f"Camera view '{camera_view}' is not ideal for {spec.display_name}. "
        f"Recommended: {', '.join(spec.valid_camera_views)}."
    )

    timestamps = [float(f.get("timestamp_s", 0.0)) for f in timeline]
    primary_vals = [(f.get("angles", {}).get(spec.primary_joint) or {}).get("angle_deg") for f in timeline]
    # Fallback to opposite side if primary side was occluded
    if all(v is None for v in primary_vals) and spec.primary_joint.startswith("left_"):
        alt = spec.primary_joint.replace("left_", "right_")
        primary_vals = [(f.get("angles", {}).get(alt) or {}).get("angle_deg") for f in timeline]

    rep_info = segment_reps_from_signal(timestamps, primary_vals, drop_threshold=spec.drop_threshold_deg)

    # Summarize all joints observed across frames
    joint_summary: dict[str, dict[str, Any]] = {}
    all_joint_names = {jn for f in timeline for jn in (f.get("angles") or {}).keys()}
    for jn in sorted(all_joint_names):
        vals = [
            float(f["angles"][jn]["angle_deg"])
            for f in timeline
            if (f.get("angles", {}).get(jn) or {}).get("angle_deg") is not None
        ]
        if vals:
            joint_summary[jn] = {
                "min_deg": round(min(vals), 2),
                "max_deg": round(max(vals), 2),
                "avg_deg": round(sum(vals) / len(vals), 2),
                "rom_deg": round(max(vals) - min(vals), 2),
                "samples": len(vals),
            }

    patterns = detect_movement_patterns(joint_summary, rep_info, target_rom_deg=spec.target_rom_deg)
    limitations = list(spec.limitations)
    if view_warning:
        limitations.insert(0, view_warning)

    return {
        "exercise": spec.exercise_id,
        "analyzer_version": spec.analyzer_version,
        "camera_view": camera_view,
        "camera_view_optimal": view_ok,
        "rep_analysis": rep_info,
        "joint_summary": joint_summary,
        "movement_patterns": patterns,
        "limitations": limitations,
        "medical_diagnosis": False,
    }
