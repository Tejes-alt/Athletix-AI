"""Stage 6 Research Lab test suite:
- Numerical statistical correctness verified against SciPy reference outputs
- Multiple comparison corrections & power analysis
- Safe CSV parsing, injection protection & data quality
- End-to-end API workflow: project, hypothesis, preregistered protocol freeze + deviation, CSV import,
  statistical analysis, linked hypothesis status, PDF/JSON reports, AI assistant, RBAC & isolation
"""
import asyncio
import json
from scipy import stats as sp_stats
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError
from app.main import app
from app.repositories import auth_repository, training_repository
from app.research import data_quality, statistics
from app.services import email_service, export_service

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


def _reg_login(memdb, email: str, name: str):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": STRONG_PW, "password_confirm": STRONG_PW,
        "full_name": name, "role": "athlete", "accepted_terms": True,
    })
    assert r.status_code in (200, 201), r.text
    asyncio.run(memdb.users.update_one({"email": email}, {"$set": {"email_verified": True, "status": "active"}}))
    lg = client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW}).json()
    return lg["access_token"], lg["user"]["id"]


def _hdr(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


# ---------- Statistical Correctness vs SciPy ----------

def test_statistical_correctness_against_scipy():
    pre = [80, 85, 90, 95, 100, 105]
    post = [88, 92, 99, 101, 108, 114]
    rows = [{"pre": a, "post": b} for a, b in zip(pre, post)]

    res = statistics.run_analysis(rows, "paired_ttest", x_column="pre", y_column="post")
    ref_t, ref_p = sp_stats.ttest_rel(post, pre)
    assert res["status"] == "ok"
    assert abs(res["statistic"] - float(ref_t)) < 1e-4
    assert abs(res["p_value"] - float(ref_p)) < 1e-4
    assert res["effect_size"]["name"] == "cohens_dz"

    # Pearson correlation vs SciPy
    corr = statistics.run_analysis(rows, "pearson", x_column="pre", y_column="post")
    ref_r, ref_cp = sp_stats.pearsonr(pre, post)
    assert abs(corr["statistic"] - float(ref_r)) < 1e-4
    assert abs(corr["p_value"] - float(ref_cp)) < 1e-4

    # Linear regression vs SciPy
    lr = statistics.run_analysis(rows, "linear_regression", x_column="pre", y_column="post")
    ref_lr = sp_stats.linregress(pre, post)
    assert abs(lr["slope"] - float(ref_lr.slope)) < 1e-4
    assert abs(lr["r_squared"] - float(ref_lr.rvalue ** 2)) < 1e-4

    # Multiple comparison corrections
    raw_p = [0.01, 0.04, 0.20]
    assert statistics.apply_multiple_comparison_correction(raw_p, "bonferroni") == [0.03, 0.12, 0.6]
    assert statistics.apply_multiple_comparison_correction(raw_p, "holm")[0] == 0.03
    assert statistics.apply_multiple_comparison_correction(raw_p, "fdr_bh")[0] == 0.03

    # Power analysis
    pw = statistics.estimate_sample_size("paired_ttest", 0.5, 0.05, 0.80)
    assert pw["estimated_sample_size"] >= 30


def test_csv_injection_neutralization_and_quality():
    assert data_quality.sanitize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert data_quality.sanitize_csv_cell("+cmd|' /C calc'!A0").startswith("'")
    rows, cols = data_quality.parse_csv_bytes(b"pre,post\n80,88\n80,88\n,95\n100,110\n")
    assert cols == ["pre", "post"] and len(rows) == 4
    q = data_quality.assess_data_quality(rows)
    assert q["duplicate_rows"] == 1
    assert q["missing_by_column"]["pre"] == 1


# ---------- End-to-End Stage 6 API & Isolation ----------

def test_end_to_end_research_lab_workflow_and_isolation(memdb):
    tok_a, uid_a = _reg_login(memdb, "res_a@example.com", "Researcher A")
    tok_b, uid_b = _reg_login(memdb, "res_b@example.com", "Observer B")
    tok_c, _ = _reg_login(memdb, "res_c@example.com", "Outsider C")

    # 1. Create project
    p = client.post("/api/v1/research/projects", headers=_hdr(tok_a), json={
        "title": "Squat Progression Study",
        "research_question": "Does 8-week progressive loading improve squat 1RM?",
    })
    assert p.status_code == 201
    pid = p.json()["project_id"]

    # Outsider cannot access private project
    assert client.get(f"/api/v1/research/projects/{pid}", headers=_hdr(tok_c)).status_code == 403

    # Add read-only observer -> can GET, denied POST
    assert client.post(f"/api/v1/research/collaboration/{pid}", headers=_hdr(tok_a), json={"user_id": uid_b, "role": "observer"}).status_code == 201
    assert client.get(f"/api/v1/research/projects/{pid}", headers=_hdr(tok_b)).status_code == 200
    assert client.post("/api/v1/research/hypotheses", headers=_hdr(tok_b), json={
        "project_id": pid, "title": "Nope", "research_question": "Nope?", "null_hypothesis": "No effect.",
        "alternative_hypothesis": "Effect.", "independent_variable": "x", "dependent_variable": "y",
    }).status_code == 403

    # 2. Create hypothesis
    h = client.post("/api/v1/research/hypotheses", headers=_hdr(tok_a), json={
        "project_id": pid, "title": "H1 Squat Gain", "research_question": "Does loading improve squat?",
        "null_hypothesis": "No difference in squat 1RM.", "alternative_hypothesis": "Mean squat 1RM increases.",
        "independent_variable": "training_block", "dependent_variable": "squat_1rm_kg",
    })
    assert h.status_code == 201
    hid = h.json()["hypothesis_id"]

    # Cannot mark hypothesis supported without a linked statistical analysis
    assert client.patch(f"/api/v1/research/hypotheses/{hid}/status", headers=_hdr(tok_a), json={"status": "supported"}).status_code == 400

    # 3. Create experiment, preregister (freeze protocol), enforce deviation_reason on edit
    e = client.post("/api/v1/research/experiments", headers=_hdr(tok_a), json={
        "project_id": pid, "hypothesis_id": hid, "name": "8-Week Block", "study_design": "pre_post",
        "protocol_text": "Measure 1RM at Week 0 and Week 8.",
    })
    assert e.status_code == 201
    eid = e.json()["experiment_id"]
    assert client.patch(f"/api/v1/research/experiments/{eid}", headers=_hdr(tok_a), json={"status": "preregistered"}).json()["protocol_frozen"] is True
    assert client.patch(f"/api/v1/research/experiments/{eid}", headers=_hdr(tok_a), json={"protocol_text": "Change quietly"}).status_code == 400
    dev = client.patch(f"/api/v1/research/experiments/{eid}", headers=_hdr(tok_a), json={
        "protocol_text": "Measure at Week 0, 4, and 8.", "deviation_reason": "Added mid-point check",
    })
    assert dev.status_code == 200 and dev.json()["protocol_version"] == 2 and len(dev.json()["deviations"]) == 1

    # 4. Import CSV dataset & execute paired t-test
    csv_bytes = b"pre,post\n80,88\n85,92\n90,99\n95,101\n100,108\n105,114\n"
    ds = client.post("/api/v1/research/datasets/import-csv", headers=_hdr(tok_a), data={"project_id": pid, "name": "Squat Cohort CSV"}, files={"file": ("data.csv", csv_bytes, "text/csv")})
    assert ds.status_code == 201
    did = ds.json()["dataset_id"]

    ana = client.post("/api/v1/research/analyses", headers=_hdr(tok_a), json={
        "project_id": pid, "experiment_id": eid, "dataset_id": did, "method": "paired_ttest", "x_column": "pre", "y_column": "post",
    })
    assert ana.status_code == 201 and ana.json()["result"]["p_value"] < 0.01
    aid = ana.json()["analysis_id"]

    # Now marking hypothesis supported WITH analysis_id succeeds
    assert client.patch(f"/api/v1/research/hypotheses/{hid}/status", headers=_hdr(tok_a), json={"status": "supported", "linked_analysis_id": aid}).status_code == 200

    # 5. Report PDF & JSON download + AI assistant
    rep = client.post(f"/api/v1/research/reports/{pid}", headers=_hdr(tok_a))
    assert rep.status_code == 201
    rid = rep.json()["report_id"]
    assert client.get(f"/api/v1/research/reports/{rid}/download?format=pdf", headers=_hdr(tok_a)).content.startswith(b"%PDF-1.4")
    assert client.get(f"/api/v1/research/reports/{rid}/download?format=json", headers=_hdr(tok_a)).json()["report_id"] == rid

    ai = client.post("/api/v1/research/assistant", headers=_hdr(tok_a), json={"project_id": pid, "prompt": "Interpret this t-test result.", "analysis_id": aid})
    assert ai.status_code == 200 and ai.json()["medical_diagnosis"] is False

    # Export includes Stage 6 research collections
    async def _collect():
        return json.loads("".join([c async for c in export_service.stream_account_export(uid_a)]))
    exp_out = asyncio.run(_collect())
    assert len(exp_out["research_projects"]) == 1 and len(exp_out["research_analyses"]) == 1


def test_hypothesis_project_safety_bonferroni_and_consent_revocation(memdb):
    tok_a, _ = _reg_login(memdb, "s6f_a@example.com", "Lead A")
    p1 = client.post("/api/v1/research/projects", headers=_hdr(tok_a), json={"title": "Proj 1", "research_question": "Question 1?"}).json()["project_id"]
    p2 = client.post("/api/v1/research/projects", headers=_hdr(tok_a), json={"title": "Proj 2", "research_question": "Question 2?"}).json()["project_id"]

    h1 = client.post("/api/v1/research/hypotheses", headers=_hdr(tok_a), json={
        "project_id": p1, "title": "H1", "research_question": "Question 1?", "null_hypothesis": "No difference expected.",
        "alternative_hypothesis": "Measurable difference expected.", "independent_variable": "x", "dependent_variable": "y",
    }).json()["hypothesis_id"]

    # Arbitrary non-existent analysis_id -> 404
    assert client.patch(f"/api/v1/research/hypotheses/{h1}/status", headers=_hdr(tok_a), json={"status": "supported", "linked_analysis_id": "fake-id-999"}).status_code == 404

    # Create dataset in p2 & run analysis in p2
    ds2 = client.post("/api/v1/research/datasets", headers=_hdr(tok_a), json={
        "project_id": p2, "name": "P2 DS", "rows": [{"pre": 10, "post": 20}, {"pre": 12, "post": 22}, {"pre": 14, "post": 25}],
    }).json()
    a2 = client.post("/api/v1/research/analyses", headers=_hdr(tok_a), json={
        "project_id": p2, "dataset_id": ds2["dataset_id"], "method": "paired_ttest", "x_column": "pre", "y_column": "post",
    }).json()["analysis_id"]

    # Cross-project analysis_id rejected -> 403
    assert client.patch(f"/api/v1/research/hypotheses/{h1}/status", headers=_hdr(tok_a), json={"status": "supported", "linked_analysis_id": a2}).status_code == 403

    # Participant consent revocation excludes revoked participant from future analyses
    pt1 = client.post("/api/v1/research/participants", headers=_hdr(tok_a), json={"project_id": p1, "pseudonym_id": "P001", "consent_research": True}).json()["participant_id"]
    for pid_code in ("P002", "P003", "P004"):
        client.post("/api/v1/research/participants", headers=_hdr(tok_a), json={"project_id": p1, "pseudonym_id": pid_code, "consent_research": True})
    ds1 = client.post("/api/v1/research/datasets", headers=_hdr(tok_a), json={
        "project_id": p1, "name": "P1 DS",
        "rows": [
            {"pseudonym_id": "P001", "pre": 80, "post": 90},
            {"pseudonym_id": "P002", "pre": 82, "post": 91},
            {"pseudonym_id": "P003", "pre": 85, "post": 95},
            {"pseudonym_id": "P004", "pre": 88, "post": 98},
        ],
    }).json()
    assert ds1["dataset_checksum_sha256"]

    # Revoke P001 consent
    rev = client.post(f"/api/v1/research/participants/{pt1}/revoke-consent", headers=_hdr(tok_a))
    assert rev.status_code == 200 and rev.json()["status"] == "withdrawn"

    # Run first analysis (uncorrected) then second analysis (Bonferroni)
    ana1 = client.post("/api/v1/research/analyses", headers=_hdr(tok_a), json={
        "project_id": p1, "dataset_id": ds1["dataset_id"], "method": "paired_ttest", "x_column": "pre", "y_column": "post", "correction": "none",
    }).json()
    assert ana1["result"]["excluded_revoked_participants"] == 1
    assert ana1["result"]["sample_size"] == 3
    assert ana1["result"]["dataset_checksum_sha256"] == ds1["dataset_checksum_sha256"]

    ana2 = client.post("/api/v1/research/analyses", headers=_hdr(tok_a), json={
        "project_id": p1, "dataset_id": ds1["dataset_id"], "method": "pearson", "x_column": "pre", "y_column": "post", "correction": "bonferroni",
    }).json()
    r2 = ana2["result"]
    assert r2["multiple_comparison_family_size"] == 2
    assert r2["raw_p_value"] is not None and r2["adjusted_p_value"] is not None
    assert r2["adjusted_p_value"] >= r2["raw_p_value"]
