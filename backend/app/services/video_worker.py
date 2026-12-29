"""Persistent asynchronous background worker for Stage 5 video-to-biomechanics jobs.

Features:
- Atomic job claiming (`queued` / `retrying` / expired lease -> `claimed` -> `processing`)
- Checkpoint-based cancellation (`cancellation_requested` -> `cancelled`)
- Configurable retry limits with failure classification
- Uses the UNIFIED app.vision.detector + app.vision.landmark_extractor pipeline
- NEVER fabricates landmarks or marks failed pose detection as completed
- Runnable standalone as: `python -m app.services.video_worker`
"""
import asyncio
import logging
import os
import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import cv2
from app.biomechanics import analyzers, engine, sports_registry
from app.repositories import biomechanics_repository as repo
from app.vision import detector, landmark_extractor, video_pipeline

log = logging.getLogger(__name__)
DEFAULT_LEASE_SECONDS = 120
DEFAULT_MAX_RETRIES = 2


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


async def claim_next_job(worker_id: str, lease_seconds: int = DEFAULT_LEASE_SECONDS) -> dict | None:
    """Atomically claim one queued, retrying, or stale-lease video processing job."""
    d = repo.db()
    ts = _now()
    lease_until = (ts + timedelta(seconds=lease_seconds)).isoformat()
    token = uuid.uuid4().hex
    candidates = await d.video_processing_jobs.find({}).to_list(100)
    eligible = []
    for j in candidates:
        st = j.get("status")
        if st in ("queued", "retrying"):
            eligible.append(j)
        elif st in ("claimed", "processing"):
            exp = j.get("lease_expires_at")
            if exp and str(exp) < ts.isoformat():
                eligible.append(j)
    eligible.sort(key=lambda x: str(x.get("created_at") or ""))

    for row in eligible:
        prev_gen = int(row.get("claim_generation") or 0)
        next_gen = prev_gen + 1
        res = await d.video_processing_jobs.update_one(
            {
                "job_id": row["job_id"],
                "status": row["status"],
                "claim_generation": prev_gen,
                "lease_token": row.get("lease_token"),
                "lease_expires_at": row.get("lease_expires_at"),
            },
            {
                "$set": {
                    "status": "claimed",
                    "worker_id": worker_id,
                    "claim_generation": next_gen,
                    "lease_token": token,
                    "lease_expires_at": lease_until,
                    "claimed_at": ts.isoformat(),
                    "updated_at": ts.isoformat(),
                }
            },
        )
        if getattr(res, "matched_count", 0):
            return await d.video_processing_jobs.find_one(
                {"job_id": row["job_id"], "lease_token": token, "claim_generation": next_gen}
            )
    return None


async def _check_cancelled(job_id: str, token: str) -> bool:
    cur = await repo.db().video_processing_jobs.find_one({"job_id": job_id})
    if not cur:
        return True
    if cur.get("status") == "cancellation_requested":
        await repo.db().video_processing_jobs.update_one(
            {"job_id": job_id},
            {"$set": {"status": "cancelled", "stage": "cancelled", "lease_token": None, "lease_expires_at": None, "updated_at": _now_iso()}},
        )
        return True
    if cur.get("lease_token") and cur["lease_token"] != token:
        return True
    return False


async def _set_progress(job_id: str, token: str, claim_generation: int, stage: str, progress_pct: int, lease_seconds: int = DEFAULT_LEASE_SECONDS) -> None:
    lease_until = (_now() + timedelta(seconds=lease_seconds)).isoformat()
    await repo.db().video_processing_jobs.update_one(
        {"job_id": job_id, "lease_token": token, "claim_generation": claim_generation},
        {
            "$set": {
                "status": "processing",
                "stage": stage,
                "progress_pct": progress_pct,
                "lease_expires_at": lease_until,
                "updated_at": _now_iso(),
            }
        },
    )


async def process_job(job: dict, worker_id: str) -> dict[str, Any]:
    """Process one claimed video-analysis job end-to-end with genuine progress & honest failure handling."""
    d = repo.db()
    job_id = job["job_id"]
    token = job["lease_token"]
    claim_gen = int(job.get("claim_generation") or 0)
    assessment_id = job["assessment_id"]
    athlete_id = job["athlete_id"]
    asset_id = job["asset_id"]
    started_at = _now()

    async def _fail(error_code: str, message: str, retryable: bool = False) -> dict:
        retries = int(job.get("retries") or 0)
        max_retries = int(job.get("max_retries") or DEFAULT_MAX_RETRIES)
        if retryable and retries < max_retries:
            await d.video_processing_jobs.update_one(
                {"job_id": job_id, "lease_token": token, "claim_generation": int(job.get("claim_generation") or 0)},
                {
                    "$set": {
                        "status": "retrying",
                        "retries": retries + 1,
                        "error_code": error_code,
                        "error": message[:400],
                        "lease_token": None,
                        "lease_expires_at": None,
                        "updated_at": _now_iso(),
                    }
                },
            )
            return {"job_id": job_id, "status": "retrying", "error_code": error_code}
        await d.video_processing_jobs.update_one(
            {"job_id": job_id, "worker_id": worker_id, "lease_token": token, "claim_generation": claim_gen},
            {
                "$set": {
                    "status": "failed",
                    "error_code": error_code,
                    "error": message[:400],
                    "completed_at": _now_iso(),
                    "duration_seconds": round((_now() - started_at).total_seconds(), 3),
                    "lease_token": None,
                    "lease_expires_at": None,
                    "updated_at": _now_iso(),
                }
            },
        )
        return {"job_id": job_id, "status": "failed", "error_code": error_code, "error": message}

    try:
        # Stage 1: Validate exercise & asset
        if await _check_cancelled(job_id, token):
            return {"job_id": job_id, "status": "cancelled"}
        await _set_progress(job_id, token, int(job.get("claim_generation") or 0), "validating", 10)
        if job.get("exercise") not in analyzers.EXERCISE_ANALYZERS:
            return await _fail("unsupported_exercise", f"Exercise '{job.get('exercise')}' is not supported by an active analyzer.", retryable=False)
        asset = await d.video_assets.find_one({"asset_id": asset_id})
        if not asset:
            return await _fail("asset_not_found", f"Video asset '{asset_id}' not found.", retryable=False)
        file_path = Path(asset.get("storage_path") or "")
        if not file_path.is_file():
            return await _fail("file_missing", "Stored video file is missing from persistent storage.", retryable=False)

        # Stage 2: Frame extraction
        if await _check_cancelled(job_id, token):
            return {"job_id": job_id, "status": "cancelled"}
        await _set_progress(job_id, token, int(job.get("claim_generation") or 0), "frame_extraction", 25)
        frames = video_pipeline.sample_video_frames(file_path, target_fps=float(job.get("target_fps") or 10.0), max_frames=120)
        if not frames:
            return await _fail("no_frames_decoded", "No frames could be decoded from the video file.", retryable=False)

        # Stage 3: Pose detection via UNIFIED detector (MediaPipe Tasks PoseLandmarker)
        if await _check_cancelled(job_id, token):
            return {"job_id": job_id, "status": "cancelled"}
        await _set_progress(job_id, token, int(job.get("claim_generation") or 0), "pose_detection", 45)
        det_info = detector.detector_status()
        timeline: list[dict[str, Any]] = []
        frames_with_pose = 0
        multi_person_frames = 0

        for idx, fr in enumerate(frames):
            if idx % 10 == 0 and await _check_cancelled(job_id, token):
                return {"job_id": job_id, "status": "cancelled"}
            rgb = cv2.cvtColor(fr["frame"], cv2.COLOR_BGR2RGB)
            try:
                poses = detector.detect(rgb)
            except detector.DetectorUnavailable as exc:
                return await _fail("pose_model_unavailable", str(exc), retryable=False)
            primary, count = detector.select_primary_pose(poses or [])
            if count > 1:
                multi_person_frames += 1
            if not primary:
                timeline.append({"frame_index": fr["frame_index"], "timestamp_s": fr["timestamp_s"], "pose_detected": False, "angles": {}})
                continue
            frames_with_pose += 1
            lms = landmark_extractor.extract(primary)
            angles = engine.compute_frame_angles(lms, fr["frame_index"], fr["timestamp_s"])
            timeline.append({
                "frame_index": fr["frame_index"],
                "timestamp_s": fr["timestamp_s"],
                "pose_detected": True,
                "landmarks": lms,
                "angles": angles,
            })

        # Honest failure: NEVER return success when no human pose was detected
        if frames_with_pose == 0:
            return await _fail(
                "no_human_pose_detected",
                "No human body pose could be detected reliably in the sampled frames. Check framing, lighting, and full-body visibility.",
                retryable=False,
            )

        # Stage 4: Landmark processing & Biomechanics calculation
        if await _check_cancelled(job_id, token):
            return {"job_id": job_id, "status": "cancelled"}
        await _set_progress(job_id, token, int(job.get("claim_generation") or 0), "biomechanics_calculation", 75)
        analysis = analyzers.analyze_exercise_sequence(job["exercise"], job.get("camera_view", "side"), timeline)
        sport = sports_registry.get_sport(job.get("sport_id", "gym_strength")) or {}
        limitations = list(analysis["limitations"]) + list(sport.get("limitations") or [])
        if multi_person_frames > 0:
            limitations.append(f"Multiple people appeared in {multi_person_frames} frame(s); selected the highest-visibility pose conservatively.")
        for w in (asset.get("quality") or {}).get("warnings") or []:
            limitations.append(w)

        pose_ratio = round(frames_with_pose / len(frames), 3)
        confidence = "high" if pose_ratio >= 0.8 else ("medium" if pose_ratio >= 0.5 else "low")

        # Stage 5: Fenced atomic commit transition BEFORE persisting assessment
        claim_gen = int(job.get("claim_generation") or 0)
        commit_gate = await d.video_processing_jobs.update_one(
            {
                "job_id": job_id,
                "worker_id": worker_id,
                "lease_token": token,
                "claim_generation": claim_gen,
            },
            {
                "$set": {
                    "status": "committing",
                    "stage": "assessment_generation",
                    "progress_pct": 90,
                    "updated_at": _now_iso(),
                }
            },
        )
        if not getattr(commit_gate, "matched_count", 0):
            return {"job_id": job_id, "status": "lease_lost"}
        ts = _now_iso()
        assessment = {
            "assessment_id": assessment_id,
            "job_id": job_id,
            "asset_id": asset_id,
            "athlete_id": athlete_id,
            "sport_id": job.get("sport_id", "gym_strength"),
            "exercise": analysis["exercise"],
            "camera_view": job.get("camera_view", "side"),
            "camera_view_optimal": analysis["camera_view_optimal"],
            "model_name": det_info["model_name"],
            "model_version": det_info["mediapipe_version"],
            "analyzer_version": analysis["analyzer_version"],
            "model_status": "ok",
            "frames_sampled": len(frames),
            "frames_with_pose": frames_with_pose,
            "pose_detection_ratio": pose_ratio,
            "multi_person_frames": multi_person_frames,
            "video_duration_seconds": asset.get("duration_seconds"),
            "video_resolution": f"{asset.get('width')}x{asset.get('height')}",
            "rep_analysis": analysis["rep_analysis"],
            "joint_summary": analysis["joint_summary"],
            "movement_patterns": analysis["movement_patterns"],
            "confidence": confidence,
            "provenance": "measured",
            "limitations": limitations,
            "medical_diagnosis": False,
            "created_at": ts,
            "updated_at": ts,
        }
        await d.video_assessments.replace_one(
            {"assessment_id": assessment_id},
            assessment,
            upsert=True,
        )
        await d.pose_landmark_sequences.replace_one(
            {"assessment_id": assessment_id},
            {
                "assessment_id": assessment_id,
                "athlete_id": athlete_id,
                "timeline": timeline,
                "created_at": ts,
            },
            upsert=True,
        )

        duration_s = round((_now() - started_at).total_seconds(), 3)
        await d.video_processing_jobs.update_one(
            {"job_id": job_id, "worker_id": worker_id, "lease_token": token, "claim_generation": claim_gen},
            {
                "$set": {
                    "status": "completed",
                    "stage": "completed",
                    "progress_pct": 100,
                    "completed_at": ts,
                    "duration_seconds": duration_s,
                    "lease_token": None,
                    "lease_expires_at": None,
                    "updated_at": ts,
                }
            },
        )
        return {"job_id": job_id, "assessment_id": assessment_id, "status": "completed", "frames_with_pose": frames_with_pose}
    except Exception as exc:
        log.exception("Video processing job %s failed", job_id)
        return await _fail("processing_error", f"{type(exc).__name__}: {exc}", retryable=True)


class VideoProcessingWorker:
    def __init__(self, worker_id: str | None = None, poll_interval: float = 2.0):
        self.worker_id = worker_id or f"{socket.gethostname()[:12]}-vid-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.poll_interval = poll_interval
        self._stop = asyncio.Event()
        self.processed_count = 0

    async def run_once(self) -> bool:
        job = await claim_next_job(self.worker_id)
        if not job:
            return False
        res = await process_job(job, self.worker_id)
        if res.get("status") == "completed":
            self.processed_count += 1
        return True

    async def run_forever(self) -> None:
        log.info("VideoProcessingWorker started: %s", self.worker_id)
        while not self._stop.is_set():
            try:
                if await self.run_once():
                    continue
            except Exception as exc:
                log.warning("Worker loop error: %s", type(exc).__name__)
            await asyncio.sleep(self.poll_interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(VideoProcessingWorker().run_forever())
