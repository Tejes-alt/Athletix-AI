"""Athlete profile, measurements, preferences, coaches, account export, and deletion routes."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from pymongo.errors import PyMongoError
from app.api.deps import CurrentUser, require_user
from app.schemas.auth import AccountDeleteRequest, AthleteProfileUpdate, LoginRequest, MeasurementCreate, TrainingPreferences
from app.services import auth_service, export_service, profile_service

router = APIRouter(prefix="/api/v1/athletes", tags=["athletes"])
account_router = APIRouter(prefix="/api/v1/account", tags=["account"])


async def _run(coro):
    try:
        return await coro
    except ValueError as e:
        raise HTTPException(422, str(e))
    except auth_service.AuthError as e:
        raise HTTPException(e.status, str(e))
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.put("/me")
async def update_my_profile(body: AthleteProfileUpdate, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.update_athlete_profile(user.id, body.model_dump(exclude_none=True)))


@router.get("/me/profile")
async def get_my_profile(user: CurrentUser = Depends(require_user)):
    prof = await _run(profile_service.get_athlete_profile(user.id))
    return prof or {"user_id": user.id, "full_name": user.full_name}


@router.get("/me/completion")
async def my_completion(user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.profile_completion(user.id))


@router.get("/me/measurements")
async def list_my_measurements(
    limit: int = Query(50, ge=1, le=200), skip: int = Query(0, ge=0),
    user: CurrentUser = Depends(require_user),
):
    return await _run(profile_service.list_measurements(user.id, limit=limit, skip=skip))


@router.post("/me/measurements", status_code=201)
async def add_my_measurement(body: MeasurementCreate, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.add_measurement(user.id, body.model_dump()))


@router.put("/me/preferences")
async def update_my_preferences(body: TrainingPreferences, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.update_preferences(user.id, body.model_dump()))


@router.get("/me/coaches")
async def my_coaches(user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.list_athlete_coaches(user.id, user.email))


@account_router.get("/export")
async def export_my_account(user: CurrentUser = Depends(require_user)):
    return StreamingResponse(
        export_service.stream_account_export(user.id),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=athletix-account-export.json"},
    )


@account_router.delete("")
async def delete_my_account(body: AccountDeleteRequest, user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.delete_account(user.id, body.password))


@account_router.post("/cancel-deletion")
async def cancel_deletion(user: CurrentUser = Depends(require_user)):
    return await _run(profile_service.cancel_account_deletion(user.id))


@account_router.post("/cancel-deletion-with-password")
async def cancel_deletion_signed_out(body: LoginRequest):
    return await _run(profile_service.cancel_deletion_with_password(body.email, body.password))


@account_router.post("/exports", status_code=202)
async def create_export(user: CurrentUser = Depends(require_user)):
    return await _run(export_service.create_export_job(user.id))


@account_router.get("/exports")
async def list_exports(user: CurrentUser = Depends(require_user)):
    return await _run(export_service.list_export_jobs(user.id))


@account_router.get("/exports/{export_id}")
async def get_export(export_id: str, user: CurrentUser = Depends(require_user)):
    found = await _run(export_service.get_export_job(export_id, user.id))
    if not found:
        raise HTTPException(404, "Export job not found")
    return found


@account_router.get("/exports/{export_id}/download")
async def download_export(export_id: str, user: CurrentUser = Depends(require_user)):
    path = await _run(export_service.get_export_artifact_path(export_id, user.id))
    return FileResponse(path, media_type="application/json", filename=f"athletix-export-{export_id[:8]}.json")


@account_router.post("/exports/{export_id}/retry")
async def retry_export(export_id: str, user: CurrentUser = Depends(require_user)):
    return await _run(export_service.retry_export_job(export_id, user.id))
