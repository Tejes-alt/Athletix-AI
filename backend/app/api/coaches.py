"""Coach dashboard, invitations, authorized assigned athlete access, and relationship management routes."""
from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError
from app.api.deps import CurrentUser, require_roles, require_user
from app.schemas.auth import CoachProfileUpdate, InvitationCreate
from app.services import access_control, auth_service, profile_service
from app.repositories import auth_repository

router = APIRouter(prefix="/api/v1/coaches", tags=["coaches"])
rel_router = APIRouter(prefix="/api/v1/relationships", tags=["relationships"])


async def _run(coro):
    try:
        return await coro
    except ValueError as e:
        raise HTTPException(422, str(e))
    except auth_service.AuthError as e:
        raise HTTPException(e.status, str(e))
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.get("/me")
async def get_my_coach_profile(user: CurrentUser = Depends(require_roles("coach", "admin"))):
    prof = await _run(profile_service.get_coach_profile(user.id))
    return prof or {"user_id": user.id, "full_name": user.full_name}


@router.put("/me")
async def update_my_coach_profile(body: CoachProfileUpdate, user: CurrentUser = Depends(require_roles("coach", "admin"))):
    return await _run(profile_service.update_coach_profile(user.id, body.model_dump(exclude_none=True)))


@router.get("/me/athletes")
async def assigned_athletes(user: CurrentUser = Depends(require_roles("coach", "admin"))):
    return await _run(profile_service.list_assigned_athletes(user.id))


@router.get("/me/athletes/{athlete_id}")
async def assigned_athlete_detail(athlete_id: str, user: CurrentUser = Depends(require_roles("coach", "admin"))):
    prof = await access_control.require_coach_athlete_access(user, athlete_id)
    return {
        "profile": prof,
        "completion": await _run(profile_service.profile_completion(athlete_id)),
    }


@router.get("/me/athletes/{athlete_id}/measurements")
async def assigned_athlete_measurements(athlete_id: str, user: CurrentUser = Depends(require_roles("coach", "admin"))):
    await access_control.require_coach_athlete_access(user, athlete_id)
    return await _run(profile_service.list_measurements(athlete_id, limit=50))


@router.get("/me/athletes/{athlete_id}/assessments")
async def assigned_athlete_assessments(athlete_id: str, user: CurrentUser = Depends(require_roles("coach", "admin"))):
    await access_control.require_coach_athlete_access(user, athlete_id)
    rows = await auth_repository.db().assessments.find({"athlete_id": athlete_id}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    return [profile_service._clean_doc(r) for r in rows]


@router.post("/me/invitations", status_code=201)
async def create_invitation(body: InvitationCreate, user: CurrentUser = Depends(require_roles("coach", "admin"))):
    return await _run(profile_service.create_invitation(user.id, body.athlete_email, body.message))


@router.get("/me/invitations")
async def list_invitations(user: CurrentUser = Depends(require_roles("coach", "admin"))):
    return await _run(profile_service.list_coach_invitations(user.id))


@rel_router.post("/{rel_id}/accept")
async def accept_relationship(rel_id: str, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.respond_relationship(rel_id, user.id, user.email, accept=True))


@rel_router.post("/{rel_id}/reject")
async def reject_relationship(rel_id: str, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.respond_relationship(rel_id, user.id, user.email, accept=False))


@rel_router.delete("/{rel_id}")
async def revoke_relationship(rel_id: str, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.revoke_relationship(rel_id, user.id, user.role))
