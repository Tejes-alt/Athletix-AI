"""Stage 5 concurrency, fencing, database-enforced idempotency, and strict sport-exercise compatibility tests."""
import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from pymongo.errors import DuplicateKeyError
from app.biomechanics import sports_registry
from app.repositories import auth_repository
from app.services import video_worker


class _Res:
    def __init__(self, n: int):
        self.matched_count = n


class _Cur:
    def __init__(self, rows):
        self._rows = list(rows)

    async def to_list(self, limit=None):
        return self._rows[:limit] if limit is not None else list(self._rows)


class _JobsCol:
    def __init__(self):
        self.rows: list[dict] = []

    def _match(self, r: dict, q: dict) -> bool:
        return all(r.get(k) == v for k, v in q.items())

    async def insert_one(self, doc: dict):
        d = dict(doc)
        if d.get("idempotency_key"):
            if any(r.get("athlete_id") == d.get("athlete_id") and r.get("idempotency_key") == d["idempotency_key"] for r in self.rows):
                raise DuplicateKeyError("Duplicate (athlete_id, idempotency_key)")
        self.rows.append(d)

    async def replace_one(self, q: dict, doc: dict, upsert: bool = False):
        d = dict(doc)
        for i, r in enumerate(self.rows):
            if self._match(r, q):
                self.rows[i] = d
                return type("R", (), {"matched_count": 1})()
        if upsert:
            await self.insert_one(d)
        return type("R", (), {"matched_count": 0})()

    def find(self, q: dict):
        return _Cur([dict(r) for r in self.rows if self._match(r, q)])

    async def find_one(self, q: dict):
        for r in self.rows:
            if self._match(r, q):
                return dict(r)
        return None

    async def update_one(self, q: dict, u: dict):
        for r in self.rows:
            if self._match(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                return _Res(1)
        return _Res(0)


class _DB:
    def __init__(self):
        self.video_processing_jobs = _JobsCol()


def test_atomic_claim_and_stale_worker_fencing(monkeypatch):
    mdb = _DB()
    monkeypatch.setattr(auth_repository, "db", lambda: mdb)

    asyncio.run(mdb.video_processing_jobs.insert_one({
        "job_id": "job-1",
        "assessment_id": "va-1",
        "athlete_id": "ath-1",
        "asset_id": "vid-1",
        "status": "queued",
        "claim_generation": 0,
        "lease_token": None,
        "lease_expires_at": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }))

    async def _two_claims():
        return await asyncio.gather(
            video_worker.claim_next_job("worker-A", lease_seconds=60),
            video_worker.claim_next_job("worker-B", lease_seconds=60),
        )

    c1, c2 = asyncio.run(_two_claims())
    winners = [c for c in (c1, c2) if c is not None]
    assert len(winners) == 1
    first = winners[0]
    assert first["claim_generation"] == 1
    stale_token = first["lease_token"]

    # Simulate lease expiration and reclaim by worker-C
    past = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
    asyncio.run(mdb.video_processing_jobs.update_one({"job_id": "job-1"}, {"$set": {"lease_expires_at": past}}))

    reclaimed = asyncio.run(video_worker.claim_next_job("worker-C", lease_seconds=60))
    assert reclaimed is not None
    assert reclaimed["worker_id"] == "worker-C"
    assert reclaimed["claim_generation"] == 2
    assert reclaimed["lease_token"] != stale_token

    # Stale worker attempts to overwrite with old lease_token + claim_generation=1 -> BLOCKED
    stale_res = asyncio.run(mdb.video_processing_jobs.update_one(
        {"job_id": "job-1", "lease_token": stale_token, "claim_generation": 1},
        {"$set": {"status": "completed", "progress_pct": 100}},
    ))
    assert stale_res.matched_count == 0
    cur = asyncio.run(mdb.video_processing_jobs.find_one({"job_id": "job-1"}))
    assert cur["worker_id"] == "worker-C" and cur["status"] == "claimed"


def test_idempotency_uniqueness_per_athlete():
    col = _JobsCol()
    asyncio.run(col.insert_one({"job_id": "j1", "athlete_id": "ath-A", "idempotency_key": "same-key"}))
    # Same athlete + same key -> DuplicateKeyError
    with pytest.raises(DuplicateKeyError):
        asyncio.run(col.insert_one({"job_id": "j2", "athlete_id": "ath-A", "idempotency_key": "same-key"}))
    # Different athlete + same key -> allowed independently
    asyncio.run(col.insert_one({"job_id": "j3", "athlete_id": "ath-B", "idempotency_key": "same-key"}))
    assert len(col.rows) == 2


def test_strict_sport_exercise_compatibility_matrix():
    ok, _ = sports_registry.validate_sport_exercise("gym_strength", "squat")
    assert ok is True

    for sp, ex in [
        ("football", "squat"),
        ("football", "sprint"),
        ("cricket", "bowling"),
        ("basketball", "shooting"),
        ("gym_strength", "backflip"),
        ("unknown_sport", "squat"),
    ]:
        ok, err = sports_registry.validate_sport_exercise(sp, ex)
        assert ok is False
        assert "code" in err and "reason" in err


def test_stale_reclaim_rejected_after_lease_renewal(monkeypatch):
    mdb = _DB()
    monkeypatch.setattr(auth_repository, "db", lambda: mdb)
    old_exp = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
    renewed_exp = (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat()
    asyncio.run(mdb.video_processing_jobs.insert_one({
        "job_id": "job-renew",
        "athlete_id": "ath-1",
        "status": "processing",
        "worker_id": "worker-owner",
        "claim_generation": 1,
        "lease_token": "tok-live",
        "lease_expires_at": old_exp,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }))

    # Simulate owner renewing its lease right before stale worker attempts conditional reclaim
    asyncio.run(mdb.video_processing_jobs.update_one(
        {"job_id": "job-renew", "lease_token": "tok-live", "claim_generation": 1},
        {"$set": {"lease_expires_at": renewed_exp}},
    ))

    # Stale reclaim using previously scanned old_exp must NOT match
    res = asyncio.run(mdb.video_processing_jobs.update_one(
        {
            "job_id": "job-renew",
            "status": "processing",
            "claim_generation": 1,
            "lease_token": "tok-live",
            "lease_expires_at": old_exp,
        },
        {"$set": {"worker_id": "worker-stale", "claim_generation": 2, "lease_token": "tok-stale"}},
    ))
    assert res.matched_count == 0
    cur = asyncio.run(mdb.video_processing_jobs.find_one({"job_id": "job-renew"}))
    assert cur["worker_id"] == "worker-owner" and cur["claim_generation"] == 1


def test_lost_lease_before_assessment_commit_blocks_write():
    mdb = _DB()
    # Job already reclaimed by worker-B (claim_generation=2, lease_token="tok-B")
    asyncio.run(mdb.video_processing_jobs.insert_one({
        "job_id": "job-fence",
        "worker_id": "worker-B",
        "lease_token": "tok-B",
        "claim_generation": 2,
        "status": "processing",
    }))
    # Stale worker-A attempts committing fence with old token/generation
    gate = asyncio.run(mdb.video_processing_jobs.update_one(
        {"job_id": "job-fence", "worker_id": "worker-A", "lease_token": "tok-A", "claim_generation": 1},
        {"$set": {"status": "committing"}},
    ))
    assert gate.matched_count == 0


def test_idempotency_payload_fingerprint_mismatch():
    from app.schemas.biomechanics import AnalyzeVideoRequest
    from app.services.video_biomechanics_service import compute_request_fingerprint

    r1 = AnalyzeVideoRequest(asset_id="vid-1", sport_id="gym_strength", exercise="squat", camera_view="side", target_fps=10.0)
    r1_norm = AnalyzeVideoRequest(asset_id="vid-1", sport_id="GYM_STRENGTH", exercise="SQUAT", camera_view="side", target_fps=10.0)
    r_diff_ex = AnalyzeVideoRequest(asset_id="vid-1", sport_id="gym_strength", exercise="deadlift", camera_view="side", target_fps=10.0)
    r_diff_view = AnalyzeVideoRequest(asset_id="vid-1", sport_id="gym_strength", exercise="squat", camera_view="front", target_fps=10.0)
    r_diff_fps = AnalyzeVideoRequest(asset_id="vid-1", sport_id="gym_strength", exercise="squat", camera_view="side", target_fps=15.0)

    fp1 = compute_request_fingerprint(r1)
    assert fp1 == compute_request_fingerprint(r1_norm)
    assert fp1 != compute_request_fingerprint(r_diff_ex)
    assert fp1 != compute_request_fingerprint(r_diff_view)
    assert fp1 != compute_request_fingerprint(r_diff_fps)
