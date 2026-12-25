"""Athlete profile, measurement history (metric/imperial + BMI), completion, coach relationships, AI context, export, and account deletion service."""
import uuid
from datetime import datetime, timedelta, timezone
from app.core import security
from app.core.config import get_settings
from app.repositories import auth_repository as repo
from app.services import auth_service


def now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if hasattr(dt, "isoformat") else dt


def _clean_doc(doc: dict | None) -> dict | None:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k not in ("_id", "password_hash")}
    for k in ("created_at", "updated_at", "measured_at", "expires_at", "accepted_at", "revoked_at", "rejected_at"):
        if k in out:
            out[k] = _iso(out[k])
    return out


# ---------- Athlete Profile & Completion ----------

COMPLETION_FIELDS = [
    ("full_name", "Full name"),
    ("date_of_birth", "Date of birth"),
    ("country", "Country"),
    ("primary_sport", "Primary sport"),
    ("experience_level", "Experience level"),
    ("training_frequency_per_week", "Training frequency"),
    ("athletic_goals", "Athletic goals"),
]


async def get_athlete_profile(user_id: str) -> dict | None:
    doc = await repo.db().athlete_profiles.find_one({"user_id": user_id})
    return _clean_doc(doc)


async def update_athlete_profile(user_id: str, updates: dict) -> dict:
    clean = {k: v for k, v in updates.items() if v is not None}
    ts = now()
    if "coach_data_sharing_consent" in clean:
        await repo.db().privacy_consents.insert_one({
            "user_id": user_id,
            "consent_type": "coach_data_sharing",
            "granted": bool(clean["coach_data_sharing_consent"]),
            "recorded_at": ts,
        })
    await repo.db().athlete_profiles.update_one(
        {"user_id": user_id},
        {"$set": {**clean, "updated_at": ts}},
        upsert=True,
    )
    if "full_name" in clean:
        await repo.db().users.update_one({"_id": user_id}, {"$set": {"full_name": clean["full_name"], "updated_at": ts}})
    await auth_service.log_audit("athlete.profile_updated", user_id=user_id, details={"fields": sorted(clean.keys())})
    return await get_athlete_profile(user_id)


async def update_preferences(user_id: str, prefs: dict) -> dict:
    ts = now()
    await repo.db().athlete_profiles.update_one(
        {"user_id": user_id},
        {"$set": {"preferences": prefs, "updated_at": ts}},
        upsert=True,
    )
    await auth_service.log_audit("athlete.preferences_updated", user_id=user_id)
    return await get_athlete_profile(user_id)


async def profile_completion(user_id: str) -> dict:
    prof = await repo.db().athlete_profiles.find_one({"user_id": user_id}) or {}
    has_measurement = (await repo.db().athlete_measurements.count_documents({"user_id": user_id})) > 0
    prefs = prof.get("preferences") or {}

    checks: list[tuple[str, str, bool]] = []
    for key, label in COMPLETION_FIELDS:
        val = prof.get(key)
        present = bool(val) if not isinstance(val, (int, float)) else val > 0
        checks.append((key, label, present))
    checks.append(("measurements", "Physical measurements", has_measurement))
    checks.append(("training_preferences", "Training preferences", bool(prefs.get("training_days") or prefs.get("preferred_session_minutes"))))

    done = sum(1 for _, _, ok in checks if ok)
    total = len(checks)
    missing = [{"field": k, "label": lbl} for k, lbl, ok in checks if not ok]
    return {
        "percentage": round((done / total) * 100) if total else 0,
        "completed_fields": done,
        "total_fields": total,
        "missing_fields": missing,
    }


# ---------- Physical Measurements (Metric/Imperial + BMI) ----------

def to_canonical_metric(height: float | None, weight: float | None, unit_system: str) -> tuple[float | None, float | None]:
    height_cm = None
    weight_kg = None
    if height is not None:
        height_cm = round(height * 2.54, 2) if unit_system == "imperial" else round(height, 2)
        if not (50.0 <= height_cm <= 280.0):
            raise ValueError("Height must be between 50 cm and 280 cm (approx. 19.7 in – 110.2 in)")
    if weight is not None:
        weight_kg = round(weight * 0.45359237, 2) if unit_system == "imperial" else round(weight, 2)
        if not (20.0 <= weight_kg <= 350.0):
            raise ValueError("Weight must be between 20 kg and 350 kg (approx. 44 lb – 771 lb)")
    return height_cm, weight_kg


async def add_measurement(user_id: str, data: dict) -> dict:
    height_cm, weight_kg = to_canonical_metric(data.get("height"), data.get("weight"), data.get("unit_system", "metric"))
    bmi = None
    if height_cm and weight_kg:
        h_m = height_cm / 100.0
        bmi = round(weight_kg / (h_m * h_m), 1)
    ts = now()
    record = {
        "measurement_id": str(uuid.uuid4()),
        "user_id": user_id,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "bmi": bmi,
        "bmi_note": "BMI is a general screening ratio, not a complete measure of athletic health." if bmi is not None else None,
        "input_unit_system": data.get("unit_system", "metric"),
        "chest_cm": data.get("chest_cm"),
        "waist_cm": data.get("waist_cm"),
        "hip_cm": data.get("hip_cm"),
        "body_fat_percent": data.get("body_fat_percent"),
        "notes": (data.get("notes") or "")[:300],
        "measured_at": data.get("measured_at") or ts,
        "created_at": ts,
    }
    await repo.db().athlete_measurements.insert_one(record)
    return _clean_doc(record)


async def list_measurements(user_id: str, limit: int = 50, skip: int = 0) -> list[dict]:
    rows = await repo.db().athlete_measurements.find({"user_id": user_id}).sort("measured_at", -1).skip(skip).limit(limit).to_list(limit)
    return [_clean_doc(r) for r in rows]


# ---------- Coach Profile & Relationships ----------

async def get_coach_profile(user_id: str) -> dict | None:
    doc = await repo.db().coach_profiles.find_one({"user_id": user_id})
    return _clean_doc(doc)


async def update_coach_profile(user_id: str, updates: dict) -> dict:
    clean = {k: v for k, v in updates.items() if v is not None}
    ts = now()
    await repo.db().coach_profiles.update_one(
        {"user_id": user_id},
        {"$set": {**clean, "updated_at": ts}},
        upsert=True,
    )
    if "full_name" in clean:
        await repo.db().users.update_one({"_id": user_id}, {"$set": {"full_name": clean["full_name"], "updated_at": ts}})
    return await get_coach_profile(user_id)


async def create_invitation(coach_id: str, athlete_email: str, message: str = "") -> dict:
    norm = security.normalize_email(athlete_email)
    d = repo.db()
    athlete = await d.users.find_one({"email": norm, "role": "athlete"})
    athlete_id = athlete["_id"] if athlete else None

    # Prevent duplicate active or pending invitation
    dup_q = {"coach_id": coach_id, "status": {"$in": ["invited", "active"]}}
    if athlete_id:
        dup_q["athlete_id"] = athlete_id
    else:
        dup_q["athlete_email"] = norm
    if await d.relationships.find_one(dup_q):
        raise auth_service.AuthError("An active or pending relationship already exists with this athlete", 409)

    ts = now()
    rel = {
        "relationship_id": str(uuid.uuid4()),
        "coach_id": coach_id,
        "athlete_id": athlete_id,
        "athlete_email": norm,
        "status": "invited",
        "message": (message or "")[:400],
        "created_by": coach_id,
        "approved_by": None,
        "revoked_by": None,
        "created_at": ts,
        "updated_at": ts,
        "expires_at": ts + timedelta(days=get_settings().invitation_expiry_days),
    }
    await d.relationships.insert_one(rel)
    await auth_service.log_audit("relationship.invited", user_id=athlete_id, actor_id=coach_id, details={"relationship_id": rel["relationship_id"]})
    return _clean_doc(rel)


async def list_coach_invitations(coach_id: str) -> list[dict]:
    rows = await repo.db().relationships.find({"coach_id": coach_id}).sort("created_at", -1).to_list(100)
    return [_clean_doc(r) for r in rows]


async def is_coach_assigned(coach_id: str, athlete_id: str) -> bool:
    rel = await repo.db().relationships.find_one(
        {"coach_id": coach_id, "athlete_id": athlete_id, "status": "active"}
    )
    return rel is not None


async def list_assigned_athletes(coach_id: str) -> list[dict]:
    rels = await repo.db().relationships.find({"coach_id": coach_id, "status": "active"}).to_list(200)
    out = []
    for r in rels:
        aid = r.get("athlete_id")
        if not aid:
            continue
        prof = await get_athlete_profile(aid)
        comp = await profile_completion(aid)
        consented = bool((prof or {}).get("coach_data_sharing_consent"))
        out.append({
            "athlete_id": aid,
            "relationship_id": r["relationship_id"],
            "full_name": (prof or {}).get("full_name", "Athlete") if consented else "Athlete (consent not granted)",
            "consent_granted": consented,
            "primary_sport": (prof or {}).get("primary_sport") if consented else None,
            "experience_level": (prof or {}).get("experience_level") if consented else None,
            "completion_percentage": comp["percentage"] if consented else None,
        })
    return out


async def list_athlete_coaches(athlete_id: str, athlete_email: str) -> list[dict]:
    rows = await repo.db().relationships.find({
        "$or": [{"athlete_id": athlete_id}, {"athlete_email": athlete_email}],
    }).sort("created_at", -1).to_list(100)
    out = []
    for r in rows:
        item = _clean_doc(r)
        coach = await repo.db().coach_profiles.find_one({"user_id": r["coach_id"]})
        if coach:
            item["coach_name"] = coach.get("full_name")
            item["coach_bio"] = coach.get("bio", "")
        out.append(item)
    return out


async def respond_relationship(rel_id: str, actor_id: str, actor_email: str, accept: bool) -> dict:
    d = repo.db()
    rel = await d.relationships.find_one({"relationship_id": rel_id})
    if not rel:
        raise auth_service.AuthError("Relationship not found", 404)
    # Only the invited athlete may accept or reject
    if rel.get("athlete_id") != actor_id and rel.get("athlete_email") != actor_email:
        raise auth_service.AuthError("Not authorized to respond to this invitation", 403)
    if rel.get("status") != "invited":
        raise auth_service.AuthError("Invitation is no longer pending", 409)
    ts = now()
    if rel.get("expires_at") and rel["expires_at"] < ts:
        await d.relationships.update_one({"relationship_id": rel_id}, {"$set": {"status": "expired", "updated_at": ts}})
        raise auth_service.AuthError("Invitation has expired", 410)
    new_status = "active" if accept else "rejected"
    await d.relationships.update_one(
        {"relationship_id": rel_id},
        {
            "$set": {
                "athlete_id": actor_id,
                "status": new_status,
                "approved_by": actor_id if accept else None,
                "accepted_at" if accept else "rejected_at": ts,
                "updated_at": ts,
            }
        },
    )
    await auth_service.log_audit(f"relationship.{new_status}", user_id=actor_id, actor_id=actor_id, details={"relationship_id": rel_id})
    return _clean_doc(await d.relationships.find_one({"relationship_id": rel_id}))


async def revoke_relationship(rel_id: str, actor_id: str, actor_role: str) -> dict:
    d = repo.db()
    rel = await d.relationships.find_one({"relationship_id": rel_id})
    if not rel:
        raise auth_service.AuthError("Relationship not found", 404)
    if actor_role != "admin" and actor_id not in (rel.get("coach_id"), rel.get("athlete_id")):
        raise auth_service.AuthError("Not authorized to revoke this relationship", 403)
    ts = now()
    await d.relationships.update_one(
        {"relationship_id": rel_id},
        {"$set": {"status": "revoked", "revoked_by": actor_id, "revoked_at": ts, "updated_at": ts}},
    )
    await auth_service.log_audit("relationship.revoked", user_id=rel.get("athlete_id"), actor_id=actor_id, details={"relationship_id": rel_id})
    return _clean_doc(await d.relationships.find_one({"relationship_id": rel_id}))


# ---------- AI Coach Authorized Context ----------

async def build_athlete_context(athlete_id: str) -> dict | None:
    """Build strictly scoped, user-reported athlete context for AI Coach personalization."""
    prof = await repo.db().athlete_profiles.find_one({"user_id": athlete_id})
    if not prof:
        return None
    prefs = prof.get("preferences") or {}
    return {
        "source": "user_reported_profile",
        "primary_sport": prof.get("primary_sport"),
        "experience_level": prof.get("experience_level"),
        "years_of_experience": prof.get("years_of_experience"),
        "athletic_goals": prof.get("athletic_goals") or [],
        "training_frequency_per_week": prof.get("training_frequency_per_week"),
        "available_equipment": prefs.get("available_equipment") or [],
        "training_intensity": prefs.get("training_intensity") or None,
        "exercise_restrictions": prefs.get("exercise_restrictions") or [],
    }


# ---------- Account Export & Safe Deletion ----------

async def _fetch_all_batched(col, query: dict, proj: dict | None = None, batch_size: int = 100) -> list[dict]:
    """Read all matching records in fixed-size batches without fixed-limit truncation."""
    items: list[dict] = []
    skip = 0
    while True:
        cur = col.find(query, proj)
        if hasattr(cur, "skip"):
            cur = cur.skip(skip)
        if hasattr(cur, "limit"):
            cur = cur.limit(batch_size)
        batch = await cur.to_list(batch_size)
        if not batch:
            break
        items.extend(_clean_doc(r) for r in batch)
        if len(batch) < batch_size:
            break
        skip += batch_size
    return items


async def export_account(user_id: str) -> dict:
    d = repo.db()
    user = await d.users.find_one({"_id": user_id}, {"password_hash": 0})
    profile = await get_athlete_profile(user_id)
    coach_profile = await get_coach_profile(user_id)
    measurements = await _fetch_all_batched(d.athlete_measurements, {"user_id": user_id})
    consents = await _fetch_all_batched(d.privacy_consents, {"user_id": user_id})
    rels = await _fetch_all_batched(d.relationships, {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}]})
    assessments = await _fetch_all_batched(d.assessments, {"athlete_id": user_id}, {"_id": 0})
    conversations = await _fetch_all_batched(d.conversations, {"athlete_id": user_id}, {"_id": 0})
    return {
        "export_format": "athletix.account.v2",
        "exported_at": now().isoformat(),
        "user": auth_service.public_user(user) if user else None,
        "athlete_profile": profile,
        "coach_profile": coach_profile,
        "measurements": measurements,
        "privacy_consents": consents,
        "relationships": rels,
        "assessments": assessments,
        "conversations": conversations,
    }


async def cancel_account_deletion(user_id: str) -> dict:
    d = repo.db()
    user = await d.users.find_one({"_id": user_id})
    if user and (user.get("deletion_progress") or user.get("deletion_retries")):
        raise auth_service.AuthError("Permanent deletion has already started and cannot be cancelled", 409)
    res = await d.users.update_one(
        {"_id": user_id, "status": "pending_deletion"},
        {"$set": {"status": "active", "deletion_requested_at": None, "delete_after": None, "updated_at": now()}},
    )
    if not getattr(res, "matched_count", 0):
        raise auth_service.AuthError("No pending deletion found for this account", 409)
    await auth_service.log_audit("account.deletion_cancelled", user_id=user_id)
    return {"status": "active", "message": "Account deletion has been cancelled."}


async def execute_account_deletion(user_id: str) -> dict:
    """Claim one pending account and run the same cleanup the background worker runs."""
    from app.services import deletion_worker
    token, worker_id, ts = str(uuid.uuid4()), "direct", now()
    claimed = await repo.db().users.update_one(
        {"_id": user_id, "status": "pending_deletion"},
        {"$set": {"status": "deletion_processing", "deletion_token": token, "deletion_worker_id": worker_id,
                  "deletion_lease_expires_at": ts + timedelta(seconds=deletion_worker.DELETION_LEASE_SECONDS),
                  "updated_at": ts}},
    )
    if not getattr(claimed, "matched_count", 0):
        return {"user_id": user_id, "status": "skipped_or_already_processing"}
    user = await repo.db().users.find_one({"_id": user_id})
    return await deletion_worker.process_deletion_job(user, worker_id, token)


async def cancel_deletion_with_password(email: str, password: str) -> dict:
    """Deletion revokes every session and blocks sign-in, so cancelling must re-prove the password."""
    try:
        norm = security.normalize_email(email)
    except ValueError:
        raise auth_service.AuthError("Invalid email or password", 401)
    key = f"email:{norm}"
    await auth_service._check_lockout(key)
    user = await repo.db().users.find_one({"email": norm})
    if not user or not security.verify_password(user.get("password_hash", ""), password):
        await auth_service._record_login_failure(key)
        raise auth_service.AuthError("Invalid email or password", 401)
    await auth_service._clear_login_failures(key)
    return await cancel_account_deletion(user["_id"])


async def delete_account(user_id: str, password: str) -> dict:
    d = repo.db()
    user = await d.users.find_one({"_id": user_id})
    if not user or not security.verify_password(user.get("password_hash", ""), password):
        raise auth_service.AuthError("Password verification failed", 400)
    ts = now()
    delete_after = ts + timedelta(days=get_settings().account_deletion_grace_days)
    await d.users.update_one(
        {"_id": user_id},
        {"$set": {"status": "pending_deletion", "deletion_requested_at": ts, "delete_after": delete_after, "updated_at": ts}},
    )
    await auth_service.revoke_all_sessions(user_id)
    # Deactivate active relationships cleanly without deleting shared platform Knowledge Base
    await d.relationships.update_many(
        {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}], "status": {"$in": ["invited", "active"]}},
        {"$set": {"status": "revoked", "revoked_by": user_id, "revoked_at": ts, "updated_at": ts}},
    )
    await auth_service.log_audit("account.deletion_requested", user_id=user_id, details={"delete_after": delete_after.isoformat()})
    return {
        "status": "pending_deletion",
        "delete_after": delete_after.isoformat(),
        "message": "Your account has been scheduled for deletion and all sessions have been revoked.",
    }
