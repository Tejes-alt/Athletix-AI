"""Stage 5 Video Analysis, Secure Media Storage, Async Job Enqueueing, Biomechanics Assessment, Comparison, and Coach Workspace service."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import uuid
from fastapi import HTTPException, UploadFile
from pymongo.errors import DuplicateKeyError
from app.api.deps import CurrentUser
from app.biomechanics import ai_coach, analyzers, sports_registry
from app.core.config import get_settings
from app.repositories import biomechanics_repository as repo
from app.services import access_control, auth_service
from app.schemas.biomechanics import AnalyzeVideoRequest, AssessmentCompareRequest, TechniqueNoteCreate
from app.vision import detector, video_pipeline


def compute_request_fingerprint(req: AnalyzeVideoRequest) -> str:
    """Canonical SHA-256 fingerprint of all semantically relevant video analysis request parameters."""
    canonical = {
        "asset_id": str(req.asset_id).strip(),
        "sport_id": str(req.sport_id).strip().lower(),
        "exercise": str(req.exercise).strip().lower(),
        "camera_view": str(req.camera_view).strip().lower(),
        "target_fps": round(float(req.target_fps), 2),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(doc: dict | None) -> dict | None:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k not in ("_id", "storage_path", "lease_token")}
    for k, v in list(out.items()):
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
    return out


def _video_root() -> Path:
    root = Path(get_settings().video_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_path(asset_id: str, ext: str) -> Path:
    root = _video_root()
    target = (root / f"{asset_id}{ext}").resolve()
    target.relative_to(root)  # blocks path traversal
    return target


async def _resolve_target(user: CurrentUser, athlete_id: str | None) -> str:
    if athlete_id and athlete_id != user.id:
        await access_control.require_coach_athlete_access(user, athlete_id)
        return athlete_id
    return user.id


async def upload_video(user: CurrentUser, file: UploadFile) -> dict:
    filename = file.filename or "upload.mp4"
    ext = Path(filename).suffix.lower()
    if ext not in video_pipeline.ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported video format '{ext}'. Allowed: {sorted(video_pipeline.ALLOWED_EXTENSIONS)}")

    asset_id = f"vid-{uuid.uuid4().hex[:12]}"
    dest = _safe_path(asset_id, ext)
    total = 0
    try:
        with open(dest, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > video_pipeline.MAX_VIDEO_BYTES:
                    raise HTTPException(413, "Video exceeds maximum allowed file size")
                out.write(chunk)
        meta = video_pipeline.inspect_video_file(dest)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except ValueError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(exc))

    ts = _now_iso()
    doc = {
        "asset_id": asset_id,
        "athlete_id": user.id,
        "original_filename": Path(filename).name[:120],
        "extension": ext,
        "storage_path": str(dest),
        "public": False,
        **meta,
        "created_at": ts,
    }
    await repo.db().video_assets.insert_one(doc)
    await auth_service.log_audit("biomechanics.video_uploaded", user_id=user.id, details={"asset_id": asset_id, "size_bytes": total})
    return _clean(doc)


async def get_asset_file_path(user: CurrentUser, asset_id: str) -> tuple[Path, str]:
    asset = await repo.db().video_assets.find_one({"asset_id": asset_id})
    if not asset:
        raise HTTPException(404, "Video asset not found")
    if asset["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, asset["athlete_id"])
    path = Path(asset.get("storage_path") or "").resolve()
    root = _video_root()
    try:
        path.relative_to(root)
    except ValueError:
        raise HTTPException(403, "Invalid storage reference")
    if not path.is_file():
        raise HTTPException(404, "Video file unavailable in storage")
    ext = asset.get("extension", ".mp4").lower()
    mime = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}.get(ext, "application/octet-stream")
    return path, mime


async def enqueue_video_analysis(user: CurrentUser, req: AnalyzeVideoRequest) -> dict:
    """Validate sport/exercise capability strictly and enqueue a durable background job (returns immediately)."""
    d = repo.db()
    fingerprint = compute_request_fingerprint(req)
    if req.idempotency_key:
        existing_job = await d.video_processing_jobs.find_one({"athlete_id": user.id, "idempotency_key": req.idempotency_key})
        if existing_job:
            if existing_job.get("request_fingerprint") and existing_job["request_fingerprint"] != fingerprint:
                raise HTTPException(
                    409,
                    {
                        "code": "idempotency_payload_mismatch",
                        "reason": "Idempotency key was already used with a different request payload.",
                        "idempotency_key": req.idempotency_key,
        "request_fingerprint": fingerprint,
                    },
                )
            return _clean(existing_job)

    asset = await d.video_assets.find_one({"asset_id": req.asset_id})
    if not asset:
        raise HTTPException(404, "Video asset not found")
    if asset["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to analyze this video asset")

    ok, detail = sports_registry.validate_sport_exercise(req.sport_id, req.exercise)
    if not ok:
        raise HTTPException(422, detail)

    if req.exercise.lower() not in analyzers.EXERCISE_ANALYZERS:
        raise HTTPException(
            422,
            {"code": "analyzer_unavailable", "exercise": req.exercise.lower(), "reason": "No active analyzer registered."},
        )

    ts = _now_iso()
    job_id = f"vjob-{uuid.uuid4().hex[:10]}"
    assessment_id = f"va-{uuid.uuid4().hex[:10]}"

    job = {
        "job_id": job_id,
        "assessment_id": assessment_id,
        "asset_id": req.asset_id,
        "athlete_id": user.id,
        "sport_id": req.sport_id,
        "exercise": req.exercise.lower(),
        "camera_view": req.camera_view,
        "target_fps": req.target_fps,
        "status": "queued",
        "progress_pct": 0,
        "stage": "queued",
        "retries": 0,
        "max_retries": get_settings().video_max_retries,
        "idempotency_key": req.idempotency_key,
        "request_fingerprint": fingerprint,
        "worker_id": None,
        "claim_generation": 0,
        "lease_token": None,
        "lease_expires_at": None,
        "error_code": None,
        "error": None,
        "detector_status_at_enqueue": detector.detector_status(),
        "created_at": ts,
        "updated_at": ts,
    }
    try:
        await d.video_processing_jobs.insert_one(job)
    except DuplicateKeyError:
        if req.idempotency_key:
            existing = await d.video_processing_jobs.find_one({"athlete_id": user.id, "idempotency_key": req.idempotency_key})
            if existing:
                if existing.get("request_fingerprint") and existing["request_fingerprint"] != fingerprint:
                    raise HTTPException(
                        409,
                        {
                            "code": "idempotency_payload_mismatch",
                            "reason": "Idempotency key was already used with a different request payload.",
                            "idempotency_key": req.idempotency_key,
                        },
                    )
                return _clean(existing)
        raise HTTPException(409, "Duplicate video processing job conflict")
    return _clean(job)


async def get_job(user: CurrentUser, job_id: str) -> dict:
    job = await repo.db().video_processing_jobs.find_one({"job_id": job_id})
    if not job:
        raise HTTPException(404, "Processing job not found")
    if job["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, job["athlete_id"])
    return _clean(job)


async def cancel_job(user: CurrentUser, job_id: str) -> dict:
    d = repo.db()
    job = await d.video_processing_jobs.find_one({"job_id": job_id})
    if not job:
        raise HTTPException(404, "Processing job not found")
    if job["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to cancel this job")
    st = job.get("status")
    if st in ("completed", "failed", "cancelled"):
        return _clean(job)
    next_status = "cancelled" if st in ("queued", "retrying") else "cancellation_requested"
    await d.video_processing_jobs.update_one(
        {"job_id": job_id},
        {"$set": {"status": next_status, "updated_at": _now_iso()}},
    )
    return _clean(await d.video_processing_jobs.find_one({"job_id": job_id}))


async def retry_job(user: CurrentUser, job_id: str) -> dict:
    d = repo.db()
    job = await d.video_processing_jobs.find_one({"job_id": job_id})
    if not job:
        raise HTTPException(404, "Processing job not found")
    if job["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to retry this job")
    if job.get("status") not in ("failed", "cancelled"):
        raise HTTPException(409, f"Cannot retry job in status '{job.get('status')}'")
    await d.video_processing_jobs.update_one(
        {"job_id": job_id},
        {
            "$set": {
                "status": "queued",
                "stage": "queued",
                "progress_pct": 0,
                "error_code": None,
                "error": None,
                "lease_token": None,
                "lease_expires_at": None,
                "updated_at": _now_iso(),
            }
        },
    )
    return _clean(await d.video_processing_jobs.find_one({"job_id": job_id}))


async def list_assessments(user: CurrentUser, athlete_id: str | None = None, page: int = 1, page_size: int = 20) -> dict:
    target = await _resolve_target(user, athlete_id)
    rows = await repo.db().video_assessments.find({"athlete_id": target}).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    total = len(rows)
    start = (max(1, page) - 1) * page_size
    return {"items": [_clean(r) for r in rows[start : start + page_size]], "total": total, "page": page, "page_size": page_size}


async def get_assessment(user: CurrentUser, assessment_id: str) -> dict:
    va = await repo.db().video_assessments.find_one({"assessment_id": assessment_id})
    if not va:
        raise HTTPException(404, "Video assessment not found")
    if va["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, va["athlete_id"])
    return _clean(va)


async def get_timeline(user: CurrentUser, assessment_id: str) -> dict:
    await get_assessment(user, assessment_id)
    seq = await repo.db().pose_landmark_sequences.find_one({"assessment_id": assessment_id})
    return _clean(seq) if seq else {"assessment_id": assessment_id, "timeline": []}


async def compare_assessments(user: CurrentUser, req: AssessmentCompareRequest) -> dict:
    items = [await get_assessment(user, aid) for aid in req.assessment_ids]
    exercises = {it["exercise"] for it in items}
    models = {it["model_version"] for it in items}
    views = {it["camera_view"] for it in items}
    warnings = []
    if len(exercises) > 1:
        warnings.append("Assessments cover different exercises; direct angle comparison is not valid.")
    if len(models) > 1:
        warnings.append("Assessments used different model versions; interpret differences cautiously.")
    if len(views) > 1:
        warnings.append("Different camera views can introduce perspective distortion.")
    cid = f"cmp-{uuid.uuid4().hex[:10]}"
    doc = {
        "comparison_id": cid,
        "athlete_id": user.id,
        "assessment_ids": req.assessment_ids,
        "compatible": len(exercises) == 1,
        "compatibility_warnings": warnings,
        "assessments": items,
        "created_at": _now_iso(),
    }
    await repo.db().assessment_comparisons.insert_one(doc)
    return _clean(doc)


async def explain_assessment(user: CurrentUser, assessment_id: str) -> dict:
    va = await get_assessment(user, assessment_id)
    return await ai_coach.explain_assessment(va)


async def add_technique_note(user: CurrentUser, athlete_id: str, data: TechniqueNoteCreate) -> dict:
    await access_control.require_coach_athlete_access(user, athlete_id)
    doc = {
        "note_id": f"tnote-{uuid.uuid4().hex[:10]}",
        "athlete_id": athlete_id,
        "coach_id": user.id,
        "coach_name": user.full_name,
        "assessment_id": data.assessment_id,
        "category": data.category,
        "note": data.note,
        "created_at": _now_iso(),
    }
    await repo.db().coach_technique_notes.insert_one(doc)
    await auth_service.log_audit("biomechanics.coach_note_added", user_id=user.id, details={"athlete_id": athlete_id, "note_id": doc["note_id"]})
    return _clean(doc)
