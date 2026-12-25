"""Multi-sport intelligence registry with recording guidance, camera views, supported movements, and limitations."""
from typing import Any

SPORT_PROFILES: dict[str, dict[str, Any]] = {
    "gym_strength": {
        "sport_id": "gym_strength",
        "name": "Gym & Strength Training",
        "analyzer_version": "stage5.sport.gym.v1",
        "supported_movements": ["squat", "deadlift", "push_up", "lunge", "shoulder_press"],
        "recommended_camera_views": ["side", "front"],
        "required_landmarks": ["shoulders", "elbows", "wrists", "hips", "knees", "ankles"],
        "confidence_threshold": 0.5,
        "recording_guidance": {
            "camera_angle": "Side view (90°) for depth & trunk inclination; front view for symmetry.",
            "distance": "Position camera 2–3 meters away so full body remains visible with margin.",
            "lighting": "Even front/side lighting; avoid strong backlighting.",
            "clothing": "Fitted clothing with clear contrast against the background.",
            "common_mistakes": ["Cutting off feet or overhead lockout", "Hand-held camera shake", "Dark gym corners"],
        },
        "limitations": [
            "2D single-camera footage cannot replace laboratory 3D motion capture.",
            "Barbell path is only estimated when the bar is clearly tracked.",
        ],
    },
    "football": {
        "sport_id": "football",
        "name": "Football / Soccer",
        "analyzer_version": "stage5.sport.football.v1",
        "supported_movements": ["running_mechanics", "sprint", "acceleration_deceleration", "change_of_direction", "jumping", "kicking", "balance"],
        "recommended_camera_views": ["side", "diagonal"],
        "required_landmarks": ["hips", "knees", "ankles", "heels", "foot_indices", "shoulders"],
        "confidence_threshold": 0.5,
        "recording_guidance": {
            "camera_angle": "Side view for sprint/stride mechanics; diagonal view for kicking and change of direction.",
            "distance": "4–8 meters to capture 2–3 full stride cycles.",
            "lighting": "Daylight or bright even pitch floodlighting.",
            "common_mistakes": ["Excessive pan/zoom during sprint", "Other players occluding the athlete"],
        },
        "limitations": [
            "Ball speed and ball trajectory are not inferred unless the ball is explicitly detected and tracked.",
            "Single-camera video provides estimated timing and posture observations only.",
        ],
    },
    "basketball": {
        "sport_id": "basketball",
        "name": "Basketball",
        "analyzer_version": "stage5.sport.basketball.v1",
        "supported_movements": ["jump_mechanics", "landing_mechanics", "vertical_jump_estimate", "running", "defensive_stance", "change_of_direction", "shooting_form"],
        "recommended_camera_views": ["front", "side"],
        "required_landmarks": ["shoulders", "elbows", "wrists", "hips", "knees", "ankles"],
        "confidence_threshold": 0.5,
        "recording_guidance": {
            "camera_angle": "Front view for landing knee alignment; side view for jump takeoff and shooting form.",
            "distance": "3–5 meters with full ceiling clearance visible above max jump height.",
            "lighting": "Even indoor court lighting.",
            "common_mistakes": ["Feet leaving the frame at takeoff", "Low frame rate (<30 fps) blurring jump peak"],
        },
        "limitations": [
            "Shooting accuracy cannot be determined from a single movement video.",
            "Video vertical-jump estimates are approximate and depend on frame rate.",
        ],
    },
    "cricket": {
        "sport_id": "cricket",
        "name": "Cricket",
        "analyzer_version": "stage5.sport.cricket.v1",
        "supported_movements": ["bowling_action", "run_up", "trunk_rotation", "arm_movement", "batting_stance", "bat_swing", "footwork"],
        "recommended_camera_views": ["side", "front"],
        "required_landmarks": ["shoulders", "elbows", "wrists", "hips", "knees", "ankles"],
        "confidence_threshold": 0.55,
        "recording_guidance": {
            "camera_angle": "Side view for bowling run-up & crease alignment; front/rear view for arm path and batting stance.",
            "distance": "5–10 meters with unobstructed view of the popping crease.",
            "lighting": "High-contrast outdoor daylight recommended.",
            "common_mistakes": ["Low shutter speed causing bowling-arm motion blur", "Recording from behind the stumps with heavy perspective distortion"],
        },
        "limitations": [
            "Does NOT provide regulatory bowling-action legality certification or clinical assessment.",
            "High-speed arm motion may require 60+ fps capture for reliable elbow landmark visibility.",
        ],
    },
    "athletics": {
        "sport_id": "athletics",
        "name": "Athletics (Track & Field)",
        "analyzer_version": "stage5.sport.athletics.v1",
        "supported_movements": ["sprint_mechanics", "running_cadence_estimate", "stride_timing", "jumping", "landing_mechanics", "acceleration"],
        "recommended_camera_views": ["side"],
        "required_landmarks": ["shoulders", "hips", "knees", "ankles", "heels", "foot_indices"],
        "confidence_threshold": 0.5,
        "recording_guidance": {
            "camera_angle": "Perpendicular side view aligned mid-zone of the sprint/run.",
            "distance": "6–10 meters so multiple consecutive ground contacts stay in frame.",
            "lighting": "Bright outdoor lighting; fixed tripod strongly recommended.",
            "common_mistakes": ["Camera angled diagonally distorting stride timing", "Low frame rate"],
        },
        "limitations": [
            "Video-derived cadence and stride estimates differ from instrumented force-plate or timing-gate data.",
        ],
    },
}


def list_sports() -> list[dict[str, Any]]:
    return [
        {
            "sport_id": s["sport_id"],
            "name": s["name"],
            "analyzer_version": s["analyzer_version"],
            "supported_movements": s["supported_movements"],
            "recommended_camera_views": s["recommended_camera_views"],
        }
        for s in SPORT_PROFILES.values()
    ]


def get_sport(sport_id: str) -> dict[str, Any] | None:
    return SPORT_PROFILES.get(sport_id.lower())


SUPPORTED_SPORT_EXERCISES: dict[str, tuple[str, ...]] = {
    "gym_strength": ("squat", "deadlift", "push_up", "lunge", "shoulder_press"),
    "football": (),
    "basketball": (),
    "cricket": (),
    "athletics": (),
}


def validate_sport_exercise(sport_id: str, exercise: str) -> tuple[bool, dict]:
    """Central capability validator. Never infers support from display metadata."""
    sid = sport_id.lower()
    ex = exercise.lower()
    if sid not in SPORT_PROFILES:
        return False, {
            "code": "unsupported_sport",
            "sport_id": sid,
            "exercise": ex,
            "supported_sports": sorted(SPORT_PROFILES.keys()),
            "reason": f"Sport '{sid}' is not registered.",
        }
    allowed = SUPPORTED_SPORT_EXERCISES.get(sid, ())
    if ex not in allowed:
        return False, {
            "code": "unsupported_sport_exercise",
            "sport_id": sid,
            "exercise": ex,
            "supported_for_sport": list(allowed),
            "reason": (
                f"Exercise '{ex}' is not currently supported with a validated analyzer for sport '{sid}'."
                + (f" Supported for '{sid}': {list(allowed)}." if allowed else " No validated movement analyzer is currently enabled for this sport.")
            ),
        }
    return True, {"sport_id": sid, "exercise": ex, "status": "supported"}
