"""Reusable, numerically stable biomechanics engine:
- Joint angles (shoulder, elbow, hip, knee, ankle, trunk inclination) reusing app.vision.angle_calculator
- Symmetry / left-right comparison
- Movement phase segmentation & rep counting
- Movement Intelligence pattern detection (strictly non-medical phrasing)
"""
from typing import Any
import numpy as np
from app.vision.angle_calculator import calculate_angle

EXTENDED_JOINTS: dict[str, tuple[str, str, str]] = {
    "left_knee": ("left_hip", "left_knee", "left_ankle"),
    "right_knee": ("right_hip", "right_knee", "right_ankle"),
    "left_hip": ("left_shoulder", "left_hip", "left_knee"),
    "right_hip": ("right_shoulder", "right_hip", "right_knee"),
    "left_elbow": ("left_shoulder", "left_elbow", "left_wrist"),
    "right_elbow": ("right_shoulder", "right_elbow", "right_wrist"),
    "left_shoulder": ("left_hip", "left_shoulder", "left_elbow"),
    "right_shoulder": ("right_hip", "right_shoulder", "right_elbow"),
    "left_ankle": ("left_knee", "left_ankle", "left_foot_index"),
    "right_ankle": ("right_knee", "right_ankle", "right_foot_index"),
}


def compute_frame_angles(
    landmarks: dict[str, dict[str, Any]],
    frame_index: int = 0,
    timestamp_s: float = 0.0,
    min_confidence: float = 0.5,
) -> dict[str, dict[str, Any]]:
    """Compute validated joint angles in degrees with provenance, confidence, and side metadata."""
    def _pt(name: str):
        lm = landmarks.get(name)
        if not lm or not lm.get("detected", True):
            return None
        conf = float(lm.get("visibility", lm.get("confidence", 0.0)))
        if conf < min_confidence:
            return None
        x, y = lm.get("x"), lm.get("y")
        if x is None or y is None or not (np.isfinite(x) and np.isfinite(y)):
            return None
        return (float(x), float(y)), conf

    results: dict[str, dict[str, Any]] = {}
    for joint_name, (a_name, b_name, c_name) in EXTENDED_JOINTS.items():
        pa, pb, pc = _pt(a_name), _pt(b_name), _pt(c_name)
        side = "left" if joint_name.startswith("left_") else "right"
        if not (pa and pb and pc):
            results[joint_name] = {
                "angle_deg": None,
                "frame_index": frame_index,
                "timestamp_s": timestamp_s,
                "side": side,
                "confidence": 0.0,
                "method": "2d_image_space_vector_dot",
                "status": "unavailable_low_confidence",
            }
            continue
        ang = calculate_angle(pa[0], pb[0], pc[0])
        conf = round(min(pa[1], pb[1], pc[1]), 3)
        results[joint_name] = {
            "angle_deg": round(ang, 2) if ang is not None else None,
            "frame_index": frame_index,
            "timestamp_s": timestamp_s,
            "side": side,
            "confidence": conf,
            "method": "2d_image_space_vector_dot",
            "status": "ok" if ang is not None else "degenerate_vector",
        }

    # Trunk inclination relative to vertical (0 deg = upright)
    ls, rs = _pt("left_shoulder"), _pt("right_shoulder")
    lh, rh = _pt("left_hip"), _pt("right_hip")
    if ls and rs and lh and rh:
        s_mid = ((ls[0][0] + rs[0][0]) / 2.0, (ls[0][1] + rs[0][1]) / 2.0)
        h_mid = ((lh[0][0] + rh[0][0]) / 2.0, (lh[0][1] + rh[0][1]) / 2.0)
        vec = np.array([s_mid[0] - h_mid[0], s_mid[1] - h_mid[1]])
        norm = float(np.linalg.norm(vec))
        if norm > 1e-9:
            vertical = np.array([0.0, -1.0])
            deg = float(np.degrees(np.arccos(np.clip(float(vec @ vertical) / norm, -1.0, 1.0))))
            results["trunk_inclination"] = {
                "angle_deg": round(deg, 2),
                "frame_index": frame_index,
                "timestamp_s": timestamp_s,
                "side": "midline",
                "confidence": round(min(ls[1], rs[1], lh[1], rh[1]), 3),
                "method": "2d_midline_vertical_angle",
                "status": "ok",
            }
    return results


def segment_reps_from_signal(
    timestamps: list[float],
    values: list[float | None],
    drop_threshold: float = 15.0,
) -> dict[str, Any]:
    """Segment movement repetitions and phases from a temporal joint-angle trajectory (e.g. knee or elbow flexion)."""
    valid = [(t, v) for t, v in zip(timestamps, values) if v is not None]
    if len(valid) < 5:
        return {"rep_count": 0, "segments": [], "rom_deg": None, "status": "insufficient_frames"}

    vs = [v for _, v in valid]
    ts = [t for t, _ in valid]
    v_min, v_max = min(vs), max(vs)
    rom = round(v_max - v_min, 2)
    if rom < drop_threshold:
        return {"rep_count": 0, "segments": [], "rom_deg": rom, "status": "no_distinct_reps"}

    # Simple hysteresis peak/valley detection
    low_mark = v_min + rom * 0.3
    high_mark = v_max - rom * 0.3
    state = "top"
    rep_start = ts[0]
    bottom_t = ts[0]
    segments: list[dict[str, Any]] = []
    rep_idx = 0

    for t, v in valid:
        if state == "top" and v <= low_mark:
            state = "bottom"
            bottom_t = t
        elif state == "bottom" and v >= high_mark:
            rep_idx += 1
            segments.append({
                "rep_number": rep_idx,
                "start_s": round(rep_start, 3),
                "bottom_transition_s": round(bottom_t, 3),
                "end_s": round(t, 3),
                "duration_s": round(max(0.0, t - rep_start), 3),
                "phases": {
                    "eccentric_s": round(max(0.0, bottom_t - rep_start), 3),
                    "concentric_s": round(max(0.0, t - bottom_t), 3),
                },
            })
            state = "top"
            rep_start = t

    durations = [s["duration_s"] for s in segments]
    consistency = None
    if len(durations) >= 2:
        mean_d = float(np.mean(durations))
        std_d = float(np.std(durations))
        consistency = round(max(0.0, min(100.0, (1.0 - std_d / max(0.1, mean_d)) * 100.0)), 1)

    return {
        "rep_count": len(segments),
        "segments": segments,
        "rom_deg": rom,
        "min_angle_deg": round(v_min, 2),
        "max_angle_deg": round(v_max, 2),
        "tempo_consistency_pct": consistency,
        "status": "ok",
    }


def detect_movement_patterns(
    joint_summary: dict[str, dict[str, Any]],
    rep_info: dict[str, Any],
    target_rom_deg: float = 70.0,
) -> list[dict[str, Any]]:
    """Identify objective, non-medical movement patterns with explicit evidence and limitations."""
    patterns: list[dict[str, Any]] = []

    rom = rep_info.get("rom_deg")
    if rom is not None and rom < target_rom_deg:
        patterns.append({
            "pattern_id": "limited_rom",
            "title": "Observed reduced range of motion",
            "severity": "info",
            "supporting_measurements": {"measured_rom_deg": rom, "reference_rom_deg": target_rom_deg},
            "confidence": "medium",
            "explanation": f"Observed joint range of motion ({rom}°) was below the typical reference threshold ({target_rom_deg}°). Camera angle or movement intent may explain this.",
            "limitations": "2D image-space estimate; not a clinical mobility assessment.",
        })

    consistency = rep_info.get("tempo_consistency_pct")
    if consistency is not None and consistency < 70.0:
        patterns.append({
            "pattern_id": "rep_inconsistency",
            "title": "Potential technique tempo inconsistency",
            "severity": "attention",
            "supporting_measurements": {"tempo_consistency_pct": consistency, "rep_count": rep_info.get("rep_count", 0)},
            "confidence": "medium",
            "explanation": f"Repetition durations varied meaningfully across sets (consistency {consistency}%).",
            "limitations": "Measured from frame timestamps; pauses between reps can lower tempo consistency.",
        })

    # Left / right side difference checks
    for base_joint in ("knee", "hip", "elbow", "shoulder"):
        lk = (joint_summary.get(f"left_{base_joint}") or {}).get("avg_deg")
        rk = (joint_summary.get(f"right_{base_joint}") or {}).get("avg_deg")
        if lk is not None and rk is not None:
            diff = round(abs(lk - rk), 2)
            if diff >= 12.0:
                patterns.append({
                    "pattern_id": f"asymmetry_{base_joint}",
                    "title": f"Observed left/right movement difference ({base_joint})",
                    "severity": "attention",
                    "supporting_measurements": {"left_avg_deg": lk, "right_avg_deg": rk, "abs_diff_deg": diff},
                    "confidence": "low",
                    "explanation": f"Mean {base_joint} angle differed by {diff}° between left and right sides in camera view.",
                    "limitations": "Camera perspective/skew in single-camera footage frequently exaggerates apparent side differences.",
                })

    return patterns
