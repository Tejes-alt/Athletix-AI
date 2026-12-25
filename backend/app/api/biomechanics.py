"""Stage 5 Video Analysis, Biomechanics & Multi-Sport Intelligence FastAPI router."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from app.api.deps import CurrentUser, require_user
from app.biomechanics import sports_registry
from app.repositories import biomechanics_repository as repo
from app.schemas.biomechanics import AnalyzeVideoRequest, AssessmentCompareRequest, TechniqueNoteCreate
from app.services import video_biomechanics_service as svc
from app.vision import detector

router = APIRouter(prefix="/api/v1", tags=["biomechanics-stage5"])


# ---------- Video Analysis (Async Queue) ----------

@router.get("/video-analysis/detector/status")
async def get_detector_status(user: CurrentUser = Depends(require_user)):
    return detector.detector_status()


@router.post("/video-analysis/upload", status_code=201)
async def upload_video(file: UploadFile = File(...), user: CurrentUser = Depends(require_user)):
    return await svc.upload_video(user, file)


@router.get("/video-analysis/assets/{asset_id}/stream")
async def stream_video_asset(asset_id: str, user: CurrentUser = Depends(require_user)):
    path, mime = await svc.get_asset_file_path(user, asset_id)
    return FileResponse(path, media_type=mime)


@router.post("/video-analysis/analyze", status_code=202)
async def analyze_video(body: AnalyzeVideoRequest, user: CurrentUser = Depends(require_user)):
    return await svc.enqueue_video_analysis(user, body)


@router.get("/video-analysis/jobs/{job_id}")
async def get_job(job_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_job(user, job_id)


@router.post("/video-analysis/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.cancel_job(user, job_id)


@router.post("/video-analysis/jobs/{job_id}/retry")
async def retry_job(job_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.retry_job(user, job_id)


@router.get("/video-analysis/history")
async def video_history(
    athlete_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_assessments(user, athlete_id=athlete_id, page=page, page_size=page_size)


@router.get("/video-analysis/{assessment_id}")
async def get_video_assessment(assessment_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_assessment(user, assessment_id)


# ---------- Multi-Sport Registry (static paths before /{assessment_id}) ----------

@router.get("/biomechanics/sports")
async def list_sports(user: CurrentUser = Depends(require_user)):
    return {"items": sports_registry.list_sports()}


@router.get("/biomechanics/sports/{sport_id}/movements")
async def sport_movements(sport_id: str, user: CurrentUser = Depends(require_user)):
    sp = sports_registry.get_sport(sport_id)
    if not sp:
        raise HTTPException(404, "Sport not found")
    return {"sport_id": sport_id, "name": sp["name"], "supported_movements": sp["supported_movements"], "limitations": sp["limitations"]}


@router.get("/biomechanics/sports/{sport_id}/recording-guidance")
async def sport_recording_guidance(sport_id: str, user: CurrentUser = Depends(require_user)):
    sp = sports_registry.get_sport(sport_id)
    if not sp:
        raise HTTPException(404, "Sport not found")
    return {"sport_id": sport_id, "name": sp["name"], "recommended_camera_views": sp["recommended_camera_views"], "recording_guidance": sp["recording_guidance"]}


# ---------- Biomechanics ----------

@router.get("/biomechanics/history")
async def biomechanics_history(
    athlete_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_assessments(user, athlete_id=athlete_id, page=page, page_size=page_size)


@router.post("/biomechanics/compare", status_code=201)
async def compare_assessments(body: AssessmentCompareRequest, user: CurrentUser = Depends(require_user)):
    return await svc.compare_assessments(user, body)


@router.get("/biomechanics/comparisons/{comparison_id}")
async def get_comparison(comparison_id: str, user: CurrentUser = Depends(require_user)):
    doc = await repo.db().assessment_comparisons.find_one({"comparison_id": comparison_id})
    if not doc:
        raise HTTPException(404, "Comparison not found")
    if doc["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized")
    return svc._clean(doc)


@router.get("/biomechanics/{assessment_id}")
async def get_biomechanics(assessment_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_assessment(user, assessment_id)


@router.get("/biomechanics/{assessment_id}/timeline")
async def get_timeline(assessment_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_timeline(user, assessment_id)


@router.get("/biomechanics/{assessment_id}/observations")
async def get_observations(assessment_id: str, user: CurrentUser = Depends(require_user)):
    va = await svc.get_assessment(user, assessment_id)
    return {"assessment_id": assessment_id, "items": va.get("movement_patterns", [])}


@router.post("/biomechanics/{assessment_id}/explain")
async def explain_biomechanics(assessment_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.explain_assessment(user, assessment_id)


@router.post("/biomechanics/{assessment_id}/recommendations")
async def biomechanics_recommendations(assessment_id: str, user: CurrentUser = Depends(require_user)):
    exp = await svc.explain_assessment(user, assessment_id)
    return {"assessment_id": assessment_id, "recommendations": exp["recommendations"], "limitations": exp["limitations"]}


# ---------- Coach Biomechanics Workspace ----------

@router.get("/coaches/athletes/{athlete_id}/biomechanics")
async def coach_athlete_biomechanics(athlete_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.list_assessments(user, athlete_id=athlete_id)


@router.get("/coaches/athletes/{athlete_id}/video-assessments")
async def coach_athlete_video_assessments(athlete_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.list_assessments(user, athlete_id=athlete_id)


@router.post("/coaches/athletes/{athlete_id}/technique-notes", status_code=201)
async def coach_add_technique_note(athlete_id: str, body: TechniqueNoteCreate, user: CurrentUser = Depends(require_user)):
    return await svc.add_technique_note(user, athlete_id, body)
