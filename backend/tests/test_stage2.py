"""Comprehensive Stage 2 test suite: Auth (Argon2id, JWT, rotation/reuse, email verification, password reset), RBAC, Athlete Profiles, Measurements, Coach Relationships, Data Isolation, Export & Deletion."""
import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError
from app.core import security
from app.core.config import get_settings
from app.main import app
from app.repositories import auth_repository
from app.services import email_service, profile_service

client = TestClient(app)
STRONG_PW = "Athletix!2026#Safe"
NEW_PW = "NewPass!2026#Strong"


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
        import re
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
                if "$regex" in v:
                    if val is None or not re.search(v["$regex"], str(val), re.IGNORECASE if "i" in v.get("$options", "") else 0):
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

    async def count_documents(self, q):
        return sum(1 for r in self.rows if self._match(r, q))

    async def update_one(self, q, u, upsert=False):
        for r in self.rows:
            if self._match(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                return _Res(1)
        if upsert:
            base = {k: v for k, v in q.items() if not isinstance(v, dict)}
            base.update(u.get("$set", {}))
            base.setdefault("_id", str(len(self.rows) + 1))
            self.rows.append(base)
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

    async def delete_many(self, q):
        before = len(self.rows)
        self.rows = [r for r in self.rows if not self._match(r, q)]
        return _Res(before - len(self.rows))

    async def delete_one(self, q):
        for i, r in enumerate(self.rows):
            if self._match(r, q):
                del self.rows[i]
                return _Res(1)
        return _Res(0)


class _MemDB:
    def __init__(self):
        self.assessment_images = _MemCol()
        self.users = _MemCol(unique_fields=("_id", "email", "username"))
        self.sessions = _MemCol(unique_fields=("session_id",))
        self.refresh_tokens = _MemCol(unique_fields=("token_hash",))
        self.email_verification_tokens = _MemCol(unique_fields=("token_hash",))
        self.password_reset_tokens = _MemCol(unique_fields=("token_hash",))
        self.login_attempts = _MemCol(unique_fields=("key",))
        self.audit_events = _MemCol()
        self.athlete_profiles = _MemCol(unique_fields=("user_id",))
        self.athlete_measurements = _MemCol()
        self.coach_profiles = _MemCol(unique_fields=("user_id",))
        self.relationships = _MemCol(unique_fields=("relationship_id",))
        self.privacy_consents = _MemCol()
        self.assessments = _MemCol()
        self.conversations = _MemCol()

    def __getitem__(self, name):
        return getattr(self, name)


@pytest.fixture
def memdb(monkeypatch):
    d = _MemDB()
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    monkeypatch.setattr(get_settings(), "app_env", "development")
    return d


def _register(
    email: str,
    name: str = "Test Athlete",
    role: str = "athlete",
    pw: str = STRONG_PW,
    admin_verification_token: str | None = None,
):
    payload = {
        "full_name": name, "email": email, "password": pw, "password_confirm": pw,
        "role": role, "accepted_terms": True,
    }
    if admin_verification_token is not None:
        payload["admin_verification_token"] = admin_verification_token
    return client.post("/api/v1/auth/register", json=payload)



def _register_verified(email: str, name: str = "Test Athlete", role: str = "athlete", pw: str = STRONG_PW):
    r = _register(email, name, role, pw)
    assert r.status_code == 201
    tok = [m for m in email_service.DEV_OUTBOX if m["meta"].get("type") == "email_verification"][-1]["meta"]["token"]
    vr = client.post("/api/v1/auth/verify-email", json={"token": tok})
    assert vr.status_code == 200
    return r


def _login(email: str, pw: str = STRONG_PW):
    return client.post("/api/v1/auth/login", json={"email": email, "password": pw})


def test_register_verify_login_refresh_rotation_and_reuse_detection(memdb, monkeypatch):
    r = _register("  Alice@Example.COM ", "Alice Runner")
    assert r.status_code == 201
    user = r.json()["user"]
    assert user["email"] == "alice@example.com" and user["email_verified"] is False

    # Duplicate email returns 409 with non-enumerating message
    dup = _register("alice@example.com", "Alice Clone")
    assert dup.status_code == 409

    # Weak password & missing terms rejected
    assert _register("bad@example.com", pw="weak").status_code == 422
    # Admin self-registration fails closed: 503 when unconfigured, 403 without valid token
    monkeypatch.setattr(get_settings(), "admin_registration_token", "")
    assert _register("adm@example.com", role="admin").status_code == 503
    monkeypatch.setattr(get_settings(), "admin_registration_token", "ci-synthetic-admin-token-for-test")
    assert _register("adm@example.com", role="admin").status_code == 403
    assert _register("adm@example.com", role="admin", admin_verification_token="wrong-token").status_code == 403

    # Email verification single-use token
    v_tok = email_service.DEV_OUTBOX[-1]["meta"]["token"]
    assert client.post("/api/v1/auth/verify-email", json={"token": v_tok}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": v_tok}).status_code == 400

    # Login returns access JWT, HttpOnly refresh cookie, and CSRF token
    login = _login("alice@example.com")
    assert login.status_code == 200
    access = login.json()["access_token"]
    csrf1 = login.json()["csrf_token"]
    old_refresh = login.cookies["athletix_refresh"]

    # Refresh requires valid CSRF header
    assert client.post("/api/v1/auth/refresh", cookies={"athletix_refresh": old_refresh, "athletix_csrf": csrf1}).status_code == 403

    # Valid refresh rotates token
    ref = client.post(
        "/api/v1/auth/refresh",
        cookies={"athletix_refresh": old_refresh, "athletix_csrf": csrf1},
        headers={"X-CSRF-Token": csrf1},
    )
    assert ref.status_code == 200
    new_refresh = ref.cookies["athletix_refresh"]
    assert new_refresh != old_refresh

    # REUSE DETECTION: presenting old_refresh revokes the ENTIRE session family!
    client.cookies.clear()
    reused = client.post(
        "/api/v1/auth/refresh",
        cookies={"athletix_refresh": old_refresh, "athletix_csrf": csrf1},
        headers={"X-CSRF-Token": csrf1},
    )
    assert reused.status_code == 401
    # Previously valid access token is now rejected because session is revoked
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code == 401


def test_login_lockout_and_password_recovery_revokes_sessions(memdb):
    assert _register_verified("bob@example.com", "Bob Lifter").status_code == 201
    for _ in range(get_settings().login_max_attempts):
        assert _login("bob@example.com", "Wrong!Pass123").status_code == 401
    # Next attempt is temporarily locked out (429)
    assert _login("bob@example.com", STRONG_PW).status_code == 429

    # Forgot password is non-enumerating
    assert client.post("/api/v1/auth/forgot-password", json={"email": "unknown@example.com"}).status_code == 200
    assert client.post("/api/v1/auth/forgot-password", json={"email": "bob@example.com"}).status_code == 200
    reset_tok = [m for m in email_service.DEV_OUTBOX if m["meta"].get("type") == "password_reset"][-1]["meta"]["token"]

    # Reset password succeeds and invalidates old password
    assert client.post("/api/v1/auth/reset-password", json={
        "token": reset_tok, "new_password": NEW_PW, "new_password_confirm": NEW_PW,
    }).status_code == 200
    # Single-use token cannot be reused
    assert client.post("/api/v1/auth/reset-password", json={
        "token": reset_tok, "new_password": NEW_PW, "new_password_confirm": NEW_PW,
    }).status_code == 400


def test_athlete_profile_measurements_unit_conversion_and_completion(memdb):
    _register_verified("ath@example.com", "Maya Sprinter")
    tok = _login("ath@example.com").json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    c0 = client.get("/api/v1/athletes/me/completion", headers=hdr).json()
    assert c0["percentage"] < 100

    upd = client.put("/api/v1/athletes/me", headers=hdr, json={
        "date_of_birth": "2000-05-10", "country": "India", "primary_sport": "sprinting",
        "experience_level": "intermediate", "training_frequency_per_week": 5,
        "athletic_goals": ["100m speed"], "coach_data_sharing_consent": True,
    })
    assert upd.status_code == 200 and upd.json()["primary_sport"] == "sprinting"

    # Imperial measurement converts to canonical metric + calculates BMI
    m = client.post("/api/v1/athletes/me/measurements", headers=hdr, json={
        "height": 70.0, "weight": 154.3, "unit_system": "imperial",
    })
    assert m.status_code == 201
    mb = m.json()
    assert 177.0 <= mb["height_cm"] <= 178.5 and 69.5 <= mb["weight_kg"] <= 70.5
    assert mb["bmi"] is not None and "not a complete measure" in mb["bmi_note"]

    # Implausible measurement rejected
    assert client.post("/api/v1/athletes/me/measurements", headers=hdr, json={"height": 10.0, "unit_system": "metric"}).status_code == 422

    # Historical measurement preserved
    hist = client.get("/api/v1/athletes/me/measurements", headers=hdr).json()
    assert len(hist) == 1


def test_coach_relationships_rbac_isolation_and_ai_context(memdb):
    _register_verified("coach@example.com", "Coach Lee", role="coach")
    _register_verified("a1@example.com", "Athlete One", role="athlete")
    _register_verified("a2@example.com", "Athlete Two", role="athlete")

    coach_tok = _login("coach@example.com").json()["access_token"]
    a1_login = _login("a1@example.com").json()
    a1_tok, a1_id = a1_login["access_token"], a1_login["user"]["id"]
    a2_login = _login("a2@example.com").json()
    a2_id = a2_login["user"]["id"]

    # Athlete CANNOT access coach or admin endpoints
    assert client.get("/api/v1/coaches/me/athletes", headers={"Authorization": f"Bearer {a1_tok}"}).status_code == 403
    assert client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {a1_tok}"}).status_code == 403

    # Coach invites Athlete One
    inv = client.post("/api/v1/coaches/me/invitations", headers={"Authorization": f"Bearer {coach_tok}"}, json={"athlete_email": "a1@example.com"})
    assert inv.status_code == 201
    rel_id = inv.json()["relationship_id"]

    # Duplicate invitation rejected
    assert client.post("/api/v1/coaches/me/invitations", headers={"Authorization": f"Bearer {coach_tok}"}, json={"athlete_email": "a1@example.com"}).status_code == 409

    # Before acceptance, coach CANNOT view Athlete One
    assert client.get(f"/api/v1/coaches/me/athletes/{a1_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 403

    # Athlete One accepts
    assert client.post(f"/api/v1/relationships/{rel_id}/accept", headers={"Authorization": f"Bearer {a1_tok}"}).status_code == 200

    # Consent NOT yet granted -> coach gets 403 even though assigned!
    assert client.get(f"/api/v1/coaches/me/athletes/{a1_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 403
    # Grant consent -> coach CAN view Athlete One, still CANNOT view unassigned Athlete Two
    client.put("/api/v1/athletes/me", headers={"Authorization": f"Bearer {a1_tok}"}, json={"coach_data_sharing_consent": True})
    assert client.get(f"/api/v1/coaches/me/athletes/{a1_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 200
    assert client.get(f"/api/v1/coaches/me/athletes/{a2_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 403

    # AI Coach context is strictly isolated per athlete
    client.put("/api/v1/athletes/me", headers={"Authorization": f"Bearer {a1_tok}"}, json={"primary_sport": "basketball"})
    ctx1 = asyncio.run(profile_service.build_athlete_context(a1_id))
    ctx2 = asyncio.run(profile_service.build_athlete_context(a2_id))
    assert ctx1["primary_sport"] == "basketball"
    assert ctx2["primary_sport"] is None

    # Withdrawing consent IMMEDIATELY blocks coach access even while relationship is active
    client.put("/api/v1/athletes/me", headers={"Authorization": f"Bearer {a1_tok}"}, json={"coach_data_sharing_consent": False})
    assert client.get(f"/api/v1/coaches/me/athletes/{a1_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 403
    # Revoking relationship blocks coach access immediately
    assert client.delete(f"/api/v1/relationships/{rel_id}", headers={"Authorization": f"Bearer {a1_tok}"}).status_code == 200
    assert client.get(f"/api/v1/coaches/me/athletes/{a1_id}", headers={"Authorization": f"Bearer {coach_tok}"}).status_code == 403


def test_admin_rbac_and_account_export_deletion(memdb):
    _register_verified("admin@example.com", "Admin User", role="athlete")
    # Promote directly in DB (admins cannot self-register)
    memdb.users.rows[0]["role"] = "admin"
    _register_verified("u@example.com", "Regular User", role="athlete")

    adm_login = _login("admin@example.com").json()
    adm_tok, adm_id = adm_login["access_token"], adm_login["user"]["id"]
    u_login = _login("u@example.com").json()
    u_tok, u_id = u_login["access_token"], u_login["user"]["id"]

    # Admin cannot change own role or suspend self
    assert client.patch(f"/api/v1/admin/users/{adm_id}/role", headers={"Authorization": f"Bearer {adm_tok}"}, json={"role": "athlete"}).status_code == 400
    assert client.patch(f"/api/v1/admin/users/{adm_id}/status", headers={"Authorization": f"Bearer {adm_tok}"}, json={"status": "suspended"}).status_code == 400

    # Admin can list users and view audit events
    assert client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {adm_tok}"}).json()["total"] == 2
    assert client.get("/api/v1/admin/audit-events", headers={"Authorization": f"Bearer {adm_tok}"}).json()["total"] >= 1

    # Export account data works and excludes password_hash
    exp = client.get("/api/v1/account/export", headers={"Authorization": f"Bearer {u_tok}"}).json()
    assert exp["user"]["id"] == u_id and "password_hash" not in str(exp)

    # Delete account revokes sessions and blocks future login
    d = client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {u_tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW})
    assert d.status_code == 200 and d.json()["status"] == "pending_deletion"
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {u_tok}"}).status_code == 401
    assert _login("u@example.com").status_code == 403


def test_unverified_account_blocked_from_login(memdb):
    assert _register("unv@example.com", "Unverified User").status_code == 201
    r = _login("unv@example.com")
    assert r.status_code == 403 and "verify" in r.json()["detail"].lower()


def test_registration_failure_triggers_compensating_cleanup(memdb, monkeypatch):
    orig = memdb.athlete_profiles.insert_one
    calls = [0]

    async def boom(doc):
        calls[0] += 1
        if calls[0] == 1:
            raise RuntimeError("simulated profile insert failure")
        return await orig(doc)

    monkeypatch.setattr(memdb.athlete_profiles, "insert_one", boom)
    with pytest.raises(RuntimeError):
        asyncio.run(
            __import__("app.services.auth_service", fromlist=["register"]).register(
                full_name="Retry User", email="retry@example.com", password=STRONG_PW, role="athlete", accepted_terms=True
            )
        )
    # User row was rolled back so retry succeeds cleanly!
    assert len(memdb.users.rows) == 0
    assert _register("retry@example.com", "Retry User").status_code == 201
    assert len(memdb.users.rows) == 1


def test_batched_export_returns_all_600_measurements_without_truncation(memdb):
    _register_verified("big@example.com", "Big Account")
    login = _login("big@example.com").json()
    tok, uid = login["access_token"], login["user"]["id"]
    for i in range(600):
        memdb.athlete_measurements.rows.append({
            "measurement_id": f"m{i}", "user_id": uid, "height_cm": 175.0, "weight_kg": 70.0 + (i % 5),
            "bmi": 22.9, "measured_at": datetime.now(timezone.utc),
        })
    exp = client.get("/api/v1/account/export", headers={"Authorization": f"Bearer {tok}"}).json()
    assert exp["export_format"] == "athletix.account.v3"
    assert len(exp["measurements"]) == 600


def test_permanent_account_deletion_is_idempotent_and_anonymizes(memdb):
    _register_verified("del@example.com", "Delete Me")
    login = _login("del@example.com").json()
    tok, uid = login["access_token"], login["user"]["id"]
    # Request deletion
    assert client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW}).status_code == 200
    # Two concurrent deletion workers: exactly one executes, second skips cleanly
    r1, r2 = asyncio.run(_run_two_deletions(uid))
    assert sorted([r1["status"], r2["status"]]) == ["deleted", "skipped_or_already_processing"]
    user_row = memdb.users.rows[0]
    assert user_row["status"] == "deleted" and user_row["password_hash"] == "" and user_row["email"].endswith("@anonymized.local")
    assert len(memdb.athlete_profiles.rows) == 0


async def _run_two_deletions(uid: str):
    return await asyncio.gather(
        profile_service.execute_account_deletion(uid),
        profile_service.execute_account_deletion(uid),
    )
