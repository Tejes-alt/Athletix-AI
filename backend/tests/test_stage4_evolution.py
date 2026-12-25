"""Comprehensive Stage 4 Athlete Evolution, Performance Intelligence & Digital Twin test suite."""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError
from app.main import app
from app.repositories import auth_repository, training_repository
from app.services import deletion_worker, email_service, export_service
from app.evolution import analytics_engine as engine

client = TestClient(app)
STRONG_PW = "Athletix!2026#Safe"


class _Res:
    def __init__(self, n: int):
        self.matched_count = n
        self.deleted_count = n


class _Cur:
    def __init__(self, rows):
        self._rows = list(rows)

    def sort(self, key, direction=1):
        self._rows.sort(key=lambda r: str(r.get(key) or ""), reverse=(direction < 0))
        return self

    def skip(self, n):
        self._rows = self._rows[n:]
        return self

    def limit(self, n):
        self._rows = self._rows[:n]
        return self

    async def to_list(self, limit=None):
        return self._rows[:limit] if limit is not None else list(self._rows)


class _MemCol:
    def __init__(self, unique_fields=()):
        self.rows: list[dict] = []
        self.unique_fields = unique_fields

    def _match(self, r: dict, q: dict) -> bool:
        for k, v in q.items():
            if k == "$or":
                if not any(self._match(r, b) for b in v):
                    return False
            elif isinstance(v, dict):
                val = r.get(k)
                if "$ne" in v and val == v["$ne"]:
                    return False
                if "$in" in v and val not in v["$in"]:
                    return False
            else:
                if r.get(k) != v:
                    return False
        return True

    async def create_index(self, *_, **__):
        return None

    async def insert_one(self, doc):
        d = dict(doc)
        d.setdefault("_id", str(len(self.rows) + 1))
        for uf in self.unique_fields:
            if d.get(uf) is not None and any(r.get(uf) == d[uf] for r in self.rows):
                raise DuplicateKeyError(f"Duplicate {uf}")
        self.rows.append(d)

    async def find_one(self, q, proj=None):
        for r in self.rows:
            if self._match(r, q):
                out = dict(r)
                if proj:
                    for k, v in proj.items():
                        if v == 0:
                            out.pop(k, None)
                return out
        return None

    def find(self, q, proj=None):
        out = []
        for r in self.rows:
            if self._match(r, q):
                d = dict(r)
                if proj:
                    for k, v in proj.items():
                        if v == 0:
                            d.pop(k, None)
                out.append(d)
        return _Cur(out)

    async def update_one(self, q, u, upsert=False):
        for r in self.rows:
            if self._match(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                return _Res(1)
        if upsert:
            doc = dict(q)
            if "$set" in u:
                doc.update(u["$set"])
            doc.setdefault("_id", str(len(self.rows) + 1))
            self.rows.append(doc)
            return _Res(1)
        return _Res(0)

    async def update_many(self, q, u):
        n = 0
        for r in self.rows:
            if self._match(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                n += 1
        return _Res(n)

    async def delete_one(self, q):
        for i, r in enumerate(self.rows):
            if self._match(r, q):
                self.rows.pop(i)
                return _Res(1)
        return _Res(0)

    async def delete_many(self, q):
        before = len(self.rows)
        self.rows = [r for r in self.rows if not self._match(r, q)]
        return _Res(before - len(self.rows))

    async def count_documents(self, q):
        return sum(1 for r in self.rows if self._match(r, q))


class _MemDB:
    def __init__(self):
        self._cols = {}

    def __getitem__(self, name):
        return getattr(self, name)

    def __getattr__(self, name):
        if name not in self._cols:
            uniq = ("email",) if name == "users" else ()
            self._cols[name] = _MemCol(unique_fields=uniq)
        return self._cols[name]


@pytest.fixture()
def memdb(monkeypatch):
    mdb = _MemDB()
    monkeypatch.setattr(auth_repository, "db", lambda: mdb)
    monkeypatch.setattr(email_service, "send_email", lambda *a, **kw: True)
    asyncio.run(training_repository.seed_exercises(mdb))
    return mdb


def _reg_login(memdb, email: str, name: str, role: str = "athlete"):
    reg_role = role if role in ("athlete", "coach") else "athlete"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": STRONG_PW, "password_confirm": STRONG_PW,
        "full_name": name, "role": reg_role, "accepted_terms": True,
    })
    assert r.status_code in (200, 201), r.text
    asyncio.run(memdb.users.update_one({"email": email}, {"$set": {"email_verified": True, "status": "active", "role": role}}))
    lg = client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW}).json()
    return lg["access_token"], lg["user"]["id"]


def _hdr(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


# ---------- Unit Tests: Intelligence, Forecasting & Readiness ----------

def test_intelligence_progression_plateau_and_regression():
    now = datetime.now(timezone.utc)
    def mk_sets(ex_id, pairs):
        return [
            {"exercise_id": ex_id, "actual_weight_kg": w, "completed": True, "skipped": False, "recorded_at": (now - timedelta(days=d)).isoformat()}
            for d, w in pairs
        ]
    # Single unchanged set must NOT flag a plateau
    sets_short = mk_sets("ex-1", [(1, 80)])
    assert len(engine.detect_intelligence("u", [], sets_short, [])["plateaus"]) == 0

    # Progression (+25%)
    sets_prog = mk_sets("ex-squat", [(14, 80), (7, 90), (1, 100)])
    # Plateau (within ±2% over 14 days)
    sets_plat = mk_sets("ex-bench", [(14, 60), (7, 60), (1, 61)])
    # Regression (-15%)
    sets_reg = mk_sets("ex-deadlift", [(14, 100), (7, 92), (1, 85)])

    res = engine.detect_intelligence("u", [], sets_prog + sets_plat + sets_reg, [])
    assert any(p["exercise_id"] == "ex-squat" for p in res["progressions"])
    assert any(p["exercise_id"] == "ex-bench" for p in res["plateaus"])
    assert any(r["exercise_id"] == "ex-deadlift" for r in res["regressions"])


def test_forecasting_uncertainty_and_insufficient_data():
    # Insufficient data (< 3 points)
    low = engine.generate_forecast([("2026-01-01", 100.0), ("2026-01-08", 110.0)], "weekly_volume_kg", "kg", 4)
    assert low["status"] == "insufficient_data" and low["prediction"] is None

    # Valid linear forecast with 95% confidence interval
    pts = [("2026-01-01", 1000.0), ("2026-01-08", 1100.0), ("2026-01-15", 1200.0), ("2026-01-22", 1300.0)]
    ok = engine.generate_forecast(pts, "weekly_volume_kg", "kg", 4, method="linear")
    assert ok["status"] == "ok"
    assert ok["prediction"] > 1300.0
    assert ok["confidence_interval"]["lower_95"] <= ok["prediction"] <= ok["confidence_interval"]["upper_95"]
    assert len(ok["projections"]) == 4


def test_readiness_transparency_and_missing_inputs():
    empty = engine.compute_readiness([])
    assert empty["status"] == "insufficient_data" and empty["score_0_100"] is None

    obs = [{"observed_at": datetime.now(timezone.utc).isoformat(), "sleep_duration_hours": 8.0, "perceived_recovery": 4}]
    r = engine.compute_readiness(obs)
    assert r["status"] == "ok" and r["score_0_100"] is not None
    assert "sleep_duration_hours" in r["contributing_inputs"]
    assert "fatigue" in r["missing_inputs"]
    assert r["data_freshness"] == "fresh"


# ---------- End-to-End Stage 4 API, Coach Auth, Export & Deletion ----------

def test_end_to_end_stage4_evolution_workflow(memdb):
    tok, uid = _reg_login(memdb, "evo@example.com", "Evo Athlete", "athlete")
    tok_adm, _ = _reg_login(memdb, "evoadm@example.com", "Evo Admin", "admin")

    # 1. Initial Digital Twin created automatically with low confidence & zero fake metrics
    dt1 = client.get("/api/v1/digital-twin", headers=_hdr(tok))
    assert dt1.status_code == 200 and dt1.json()["version_number"] == 1

    # Idempotent recalculate replay does not duplicate snapshots
    rec1 = client.post("/api/v1/digital-twin/recalculate", headers=_hdr(tok), json={"event_type": "test", "idempotency_key": "ev-1"})
    rec2 = client.post("/api/v1/digital-twin/recalculate", headers=_hdr(tok), json={"event_type": "test", "idempotency_key": "ev-1"})
    assert rec1.status_code == 200 and rec2.json()["idempotent_replay"] is True

    # 2. Record recovery observation -> creates new Digital Twin snapshot v2
    r_ob = client.post("/api/v1/recovery/observations", headers=_hdr(tok), json={
        "sleep_duration_hours": 7.5, "perceived_recovery": 4, "fatigue": 2, "soreness": 2, "readiness_score": 4,
    })
    assert r_ob.status_code == 201 and r_ob.json()["source"] == "self_reported"
    readiness = client.get("/api/v1/recovery/readiness", headers=_hdr(tok)).json()
    assert readiness["status"] == "ok" and readiness["score_0_100"] > 60

    # Snapshot history & comparison
    hist = client.get("/api/v1/digital-twin/history", headers=_hdr(tok)).json()
    assert hist["total"] >= 2
    cmp_res = client.get("/api/v1/digital-twin/compare", headers=_hdr(tok)).json()
    assert cmp_res["status"] == "ok"

    # Non-admin cannot restore snapshots; admin can
    snap_id = hist["items"][-1]["snapshot_id"]
    assert client.post(f"/api/v1/digital-twin/snapshots/{snap_id}/restore", headers=_hdr(tok)).status_code == 403
    assert client.post(f"/api/v1/digital-twin/snapshots/{snap_id}/restore", headers=_hdr(tok_adm)).status_code == 200

    # 3. Goals create, update to completion, notification emitted
    g = client.post("/api/v1/evolution/goals", headers=_hdr(tok), json={
        "title": "Squat 100kg", "category": "strength", "exercise_id": "ex-back-squat",
        "baseline_value": 80, "target_value": 100, "unit": "kg", "target_date": "2027-06-01",
    })
    assert g.status_code == 201
    gid = g.json()["goal_id"]
    upd = client.patch(f"/api/v1/evolution/goals/{gid}", headers=_hdr(tok), json={"current_value": 100})
    assert upd.status_code == 200 and upd.json()["status"] == "completed" and upd.json()["progress_percentage"] == 100.0
    notifs = client.get("/api/v1/evolution/notifications", headers=_hdr(tok)).json()["items"]
    assert any(n["type"] == "goal_completed" for n in notifs)

    # 4. Forecasts (returns explicit insufficient_data cleanly)
    fc = client.post("/api/v1/evolution/forecasts/generate", headers=_hdr(tok), json={"metric_name": "weekly_volume_kg", "horizon_weeks": 4})
    assert fc.status_code == 201 and fc.json()["status"] == "insufficient_data"

    # 5. Overview, Trends, Period Comparison, Biomechanics Evolution & AI Insight
    assert client.get("/api/v1/evolution/overview?range=30d", headers=_hdr(tok)).status_code == 200
    assert client.get("/api/v1/evolution/trends?range=90d", headers=_hdr(tok)).status_code == 200
    assert client.get("/api/v1/evolution/compare?days=30", headers=_hdr(tok)).status_code == 200
    assert client.get("/api/v1/evolution/biomechanics", headers=_hdr(tok)).json()["medical_diagnosis"] is False
    ins = client.post("/api/v1/evolution/insights/generate", headers=_hdr(tok), json={"focus": "weekly_review"})
    assert ins.status_code == 200 and ins.json()["medical_diagnosis"] is False

    # 6. Report generation + JSON & PDF download
    rep = client.post("/api/v1/evolution/reports/generate", headers=_hdr(tok), json={"report_type": "weekly"})
    assert rep.status_code == 201
    rid = rep.json()["report_id"]
    pdf_r = client.get(f"/api/v1/evolution/reports/{rid}/download?format=pdf", headers=_hdr(tok))
    assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF-1.4")
    json_r = client.get(f"/api/v1/evolution/reports/{rid}/download?format=json", headers=_hdr(tok))
    assert json_r.status_code == 200 and json_r.json()["report_id"] == rid


def test_stage4_coach_consent_export_and_deletion(memdb):
    tok_a, uid_a = _reg_login(memdb, "s4ath@example.com", "S4 Athlete", "athlete")
    tok_b, _ = _reg_login(memdb, "s4other@example.com", "Other Athlete", "athlete")
    tok_c, uid_c = _reg_login(memdb, "s4coach@example.com", "Coach Lee", "coach")

    # Cross-athlete isolation
    assert client.get(f"/api/v1/digital-twin?athlete_id={uid_a}", headers=_hdr(tok_b)).status_code == 403

    # Coach without relationship/consent -> 403
    assert client.get(f"/api/v1/coaches/athletes/{uid_a}/evolution", headers=_hdr(tok_c)).status_code == 403
    asyncio.run(memdb.relationships.insert_one({"relationship_id": "rel-s4", "coach_id": uid_c, "athlete_id": uid_a, "status": "active"}))
    asyncio.run(memdb.athlete_profiles.update_one({"user_id": uid_a}, {"$set": {"user_id": uid_a, "full_name": "S4 Athlete", "coach_data_sharing_consent": True}}, upsert=True))

    # Coach with active relationship + consent -> 200 & can add development note
    assert client.get(f"/api/v1/coaches/athletes/{uid_a}/digital-twin", headers=_hdr(tok_c)).status_code == 200
    note = client.post(f"/api/v1/coaches/athletes/{uid_a}/development-notes", headers=_hdr(tok_c), json={"note": "Great consistency!", "category": "evolution"})
    assert note.status_code == 201

    # Coach export includes coach_development_notes
    async def _collect(uid):
        return json.loads("".join([c async for c in export_service.stream_account_export(uid)]))
    c_exp = asyncio.run(_collect(uid_c))
    assert any(n["note"] == "Great consistency!" for n in c_exp["coach_development_notes"])

    # Deleting coach anonymizes coach_development_notes PII while preserving athlete note text
    past = datetime.now(timezone.utc) - timedelta(seconds=10)
    asyncio.run(memdb.users.update_one({"_id": uid_c}, {"$set": {"status": "pending_deletion", "delete_after": past}}))
    with patch("app.rag.kb.delete_user_vectors", return_value=None):
        job = asyncio.run(deletion_worker.claim_due_deletion("w1"))
        res = asyncio.run(deletion_worker.process_deletion_job(job, "w1", job["deletion_token"]))
    assert res["status"] == "deleted"
    surviving = asyncio.run(memdb.coach_development_notes.find({"athlete_id": uid_a}).to_list(10))
    assert len(surviving) == 1 and surviving[0]["note"] == "Great consistency!" and surviving[0]["coach_id"] is None and surviving[0]["coach_name"] == "Deleted Coach"
