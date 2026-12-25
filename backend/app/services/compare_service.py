"""Deterministic comparison of two saved assessments. Reports differences, never a verdict."""

def compare(a, b):
    a, b = sorted((a, b), key=lambda d: d["created_at"])
    # Records saved before these fields existed all came from the squat analyser.
    a, b = ({"sport": "fitness", "technique": "squat"} | d for d in (a, b))
    reasons = [f"Different {k}" for k in ("sport", "technique") if a.get(k) != b.get(k)]
    cautions = ["Each result comes from one photo; camera position changes 2D angles."]
    if min(a.get("confidence") or 0, b.get("confidence") or 0) < 0.5:
        cautions.append("Landmark confidence is low in at least one assessment.")
    x, y = a.get("angles") or {}, b.get("angles") or {}
    angles = [] if reasons else [dict(name=k, earlier=x.get(k), later=y.get(k),
        change=None if x.get(k) is None or y.get(k) is None else round(y[k] - x[k], 1)) for k in sorted(x.keys() | y.keys())]
    if not reasons:
        if any(d.get("status") not in (None, "assessed") for d in (a, b)):
            cautions.append("At least one photo was not assessed as a squat, so its angles may describe a different position.")
        if any((x.get(k) is None) != (y.get(k) is None) for k in x.keys() | y.keys()):
            cautions.append("Some joints were measured in only one photo, which can mean the camera position differed.")
        if any((d.get("image") or {}).get("warnings") for d in (a, b)):
            cautions.append("Image quality warnings were recorded for at least one photo.")
    side = lambda d: {k: d.get(k) for k in ("assessment_id", "created_at", "confidence", "positives", "concerns")}
    return dict(comparable=not reasons, reasons=reasons, cautions=cautions, angles=angles, earlier=side(a), later=side(b))
