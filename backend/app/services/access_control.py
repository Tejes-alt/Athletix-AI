"""Centralized coach-athlete authorization and privacy consent enforcement service."""
from fastapi import HTTPException
from app.api.deps import CurrentUser
from app.services import profile_service


async def require_coach_athlete_access(user: CurrentUser, athlete_id: str) -> dict:
    """Enforce RBAC + active relationship + athlete data-sharing consent consistently on every coach endpoint.

    Returns the athlete profile dict with sensitive exercise_restrictions stripped unless explicitly consented.
    """
    if user.role not in ("coach", "admin"):
        raise HTTPException(403, "Coach or administrator access required")
    if user.role != "admin":
        if not await profile_service.is_coach_assigned(user.id, athlete_id):
            raise HTTPException(403, "Athlete is not assigned to you")
    prof = await profile_service.get_athlete_profile(athlete_id)
    if not prof:
        raise HTTPException(404, "Athlete profile not found")
    if user.role != "admin" and not prof.get("coach_data_sharing_consent"):
        raise HTTPException(403, "Athlete has not granted consent for coach data sharing")
    prefs = dict(prof.get("preferences") or {})
    if user.role != "admin" and not prefs.get("share_restrictions_with_coach"):
        prefs["exercise_restrictions"] = []
    prof["preferences"] = prefs
    return prof
