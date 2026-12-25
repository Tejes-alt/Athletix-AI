"""Administrator-only user, role, status, coach-athlete assignment, stats, and audit event management routes."""
import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError, PyMongoError
from app.api.deps import CurrentUser, require_roles
from app.core import security
from app.repositories import auth_repository as repo
from app.schemas.auth import AdminCoachAssign, AdminRoleUpdate, AdminStatusUpdate, AdminUserCreate
from app.services import auth_service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


async def _ensure_not_last_active_admin(target_user_id: str) -> None:
    """Prevent demoting or suspending the last active administrator account."""
    d = repo.db()
    target = await d.users.find_one({"_id": target_user_id}, {"role": 1, "status": 1})
    if not target:
        raise HTTPException(404, "User not found")
    if target.get("role") == "admin" and target.get("status", "active") == "active":
        active_admins = await d.users.count_documents({"role": "admin", "status": "active"})
        if active_admins <= 1:
            raise HTTPException(400, "Cannot deactivate or demote the last active administrator account")


@router.get("/stats")
async def admin_stats():
    """Real platform account and relationship statistics for the Admin dashboard."""
    try:
        d = repo.db()
        users = d.users
        rels = d.coach_athlete_relationships
        audits = d.audit_events
        return {
            "total_users": await users.count_documents({}),
            "active_users": await users.count_documents({"status": "active"}),
            "suspended_users": await users.count_documents({"status": "suspended"}),
            "athletes": await users.count_documents({"role": "athlete"}),
            "coaches": await users.count_documents({"role": "coach"}),
            "admins": await users.count_documents({"role": "admin"}),
            "active_relationships": await rels.count_documents({"status": "active"}),
            "pending_invitations": await rels.count_documents({"status": "invited"}),
            "audit_events": await audits.count_documents({}),
        }
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.get("/users")
async def list_users(
    role: str = Query("", max_length=20),
    status: str = Query("", max_length=30),
    q: str = Query("", max_length=120),
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
):
    flt: dict = {}
    if role:
        flt["role"] = role
    if status:
        flt["status"] = status
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"email": rx}, {"full_name": rx}, {"username": rx}]
    try:
        col = repo.db().users
        total = await col.count_documents(flt)
        rows = await col.find(flt, {"password_hash": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
        return {"items": [auth_service.public_user(u) for u in rows], "total": total, "limit": limit, "skip": skip}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.post("/users", status_code=201)
async def create_user(body: AdminUserCreate, admin: CurrentUser = Depends(require_roles("admin"))):
    """Admin-only account creation for athlete, coach, or admin accounts."""
    try:
        norm_email = security.normalize_email(body.email)
        security.validate_password(body.password)
    except ValueError as e:
        raise HTTPException(422, str(e))

    norm_username = (body.username or "").strip().lower() or None
    ts = auth_service.now()
    user_id = str(uuid.uuid4())
    user_doc = {
        "_id": user_id,
        "full_name": body.full_name.strip(),
        "email": norm_email,
        "username": norm_username,
        "password_hash": security.hash_password(body.password),
        "role": body.role,
        "status": "active",
        "email_verified": body.email_verified,
        "terms_accepted_at": ts,
        "created_at": ts,
        "updated_at": ts,
    }
    d = repo.db()
    try:
        await d.users.insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email or username already exists")
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")

    if body.role == "athlete":
        await d.athlete_profiles.update_one(
            {"user_id": user_id},
            {
                "$setOnInsert": {
                    "user_id": user_id,
                    "full_name": user_doc["full_name"],
                    "unit_system": "metric",
                    "preferred_language": "en",
                    "timezone": "UTC",
                    "secondary_sports": [],
                    "athletic_goals": [],
                    "coach_data_sharing_consent": False,
                    "preferences": {
                        "training_days": [],
                        "preferred_session_minutes": None,
                        "training_location": "",
                        "available_equipment": [],
                        "training_intensity": "",
                        "fitness_goals": [],
                        "preferred_styles": [],
                        "exercise_restrictions": [],
                        "share_restrictions_with_coach": False,
                    },
                    "created_at": ts,
                    "updated_at": ts,
                }
            },
            upsert=True,
        )
    elif body.role == "coach":
        await d.coach_profiles.update_one(
            {"user_id": user_id},
            {
                "$setOnInsert": {
                    "user_id": user_id,
                    "full_name": user_doc["full_name"],
                    "bio": "",
                    "specializations": [],
                    "certifications": [],
                    "years_experience": 0,
                    "timezone": "UTC",
                    "created_at": ts,
                    "updated_at": ts,
                }
            },
            upsert=True,
        )

    await auth_service.log_audit(
        "admin.user_created",
        user_id=user_id,
        actor_id=admin.id,
        details={"role": body.role, "email_verified": body.email_verified},
    )
    return auth_service.public_user(user_doc)


@router.get("/users/{user_id}")
async def get_user(user_id: str):
    try:
        u = await repo.db().users.find_one({"_id": user_id}, {"password_hash": 0})
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")
    if not u:
        raise HTTPException(404, "User not found")
    return auth_service.public_user(u)


@router.patch("/users/{user_id}/status")
async def update_user_status(user_id: str, body: AdminStatusUpdate, admin: CurrentUser = Depends(require_roles("admin"))):
    if user_id == admin.id and body.status == "suspended":
        raise HTTPException(400, "Administrators cannot suspend their own account")
    try:
        if body.status == "suspended":
            await _ensure_not_last_active_admin(user_id)
        res = await repo.db().users.update_one(
            {"_id": user_id}, {"$set": {"status": body.status, "updated_at": auth_service.now()}}
        )
        if not getattr(res, "matched_count", 0):
            raise HTTPException(404, "User not found")
        if body.status == "suspended":
            await auth_service.revoke_all_sessions(user_id)
        await auth_service.log_audit(
            "admin.user_status_changed",
            user_id=user_id,
            actor_id=admin.id,
            details={"status": body.status, "reason": body.reason},
        )
        return {"user_id": user_id, "status": body.status}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.patch("/users/{user_id}/role")
async def update_user_role(user_id: str, body: AdminRoleUpdate, admin: CurrentUser = Depends(require_roles("admin"))):
    if user_id == admin.id:
        raise HTTPException(400, "Administrators cannot change their own role")
    try:
        d = repo.db()
        target = await d.users.find_one({"_id": user_id}, {"role": 1, "status": 1, "full_name": 1})
        if not target:
            raise HTTPException(404, "User not found")
        previous_role = target.get("role")
        if previous_role == "admin" and body.role != "admin":
            await _ensure_not_last_active_admin(user_id)

        ts = auth_service.now()
        await d.users.update_one({"_id": user_id}, {"$set": {"role": body.role, "updated_at": ts}})

        # Ensure role-specific profile document exists safely without overwriting existing data
        if body.role == "coach":
            await d.coach_profiles.update_one(
                {"user_id": user_id},
                {
                    "$setOnInsert": {
                        "user_id": user_id,
                        "full_name": target.get("full_name") or "",
                        "bio": "",
                        "specializations": [],
                        "certifications": [],
                        "years_experience": 0,
                        "timezone": "UTC",
                        "created_at": ts,
                        "updated_at": ts,
                    }
                },
                upsert=True,
            )
        elif body.role == "athlete":
            await d.athlete_profiles.update_one(
                {"user_id": user_id},
                {
                    "$setOnInsert": {
                        "user_id": user_id,
                        "full_name": target.get("full_name") or "",
                        "unit_system": "metric",
                        "preferred_language": "en",
                        "timezone": "UTC",
                        "secondary_sports": [],
                        "athletic_goals": [],
                        "coach_data_sharing_consent": False,
                        "created_at": ts,
                        "updated_at": ts,
                    }
                },
                upsert=True,
            )

        await auth_service.log_audit(
            "admin.user_role_changed",
            user_id=user_id,
            actor_id=admin.id,
            details={"previous_role": previous_role, "role": body.role, "reason": body.reason},
        )
        return {"user_id": user_id, "previous_role": previous_role, "role": body.role}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.get("/relationships")
async def list_relationships(
    status: str = Query("", max_length=30),
    limit: int = Query(100, ge=1, le=200),
):
    """List coach-athlete assignments and invitations with user metadata."""
    try:
        d = repo.db()
        flt = {"status": status} if status else {}
        rows = await d.coach_athlete_relationships.find(flt).sort("created_at", -1).limit(limit).to_list(limit)
        user_ids = {r.get("coach_id") for r in rows if r.get("coach_id")} | {
            r.get("athlete_id") for r in rows if r.get("athlete_id")
        }
        users = await d.users.find({"_id": {"$in": list(user_ids)}}, {"full_name": 1, "email": 1, "role": 1}).to_list(
            len(user_ids) or 1
        )
        by_id = {u["_id"]: u for u in users}
        items = []
        for r in rows:
            coach = by_id.get(r.get("coach_id")) or {}
            athlete = by_id.get(r.get("athlete_id")) or {}
            items.append({
                "relationship_id": r.get("_id") or r.get("relationship_id"),
                "coach_id": r.get("coach_id"),
                "coach_name": coach.get("full_name") or "",
                "coach_email": coach.get("email") or "",
                "athlete_id": r.get("athlete_id"),
                "athlete_name": athlete.get("full_name") or "",
                "athlete_email": r.get("athlete_email") or athlete.get("email") or "",
                "status": r.get("status"),
                "created_at": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at"),
            })
        return {"items": items, "total": len(items)}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.post("/relationships", status_code=201)
async def assign_coach_to_athlete(body: AdminCoachAssign, admin: CurrentUser = Depends(require_roles("admin"))):
    """Directly assign a coach to an athlete (creates or reactivates active relationship)."""
    try:
        d = repo.db()
        coach = await d.users.find_one({"_id": body.coach_id}, {"role": 1, "full_name": 1, "email": 1, "status": 1})
        athlete = await d.users.find_one({"_id": body.athlete_id}, {"role": 1, "full_name": 1, "email": 1, "status": 1})
        if not coach or coach.get("role") not in ("coach", "admin"):
            raise HTTPException(404, "Coach account not found or does not have coach/admin role")
        if not athlete:
            raise HTTPException(404, "Athlete account not found")
        if body.coach_id == body.athlete_id:
            raise HTTPException(400, "Cannot assign a user as their own coach")

        existing = await d.coach_athlete_relationships.find_one(
            {"coach_id": body.coach_id, "athlete_id": body.athlete_id, "status": "active"}
        )
        if existing:
            return {"relationship_id": existing.get("_id"), "status": "active", "already_assigned": True}

        ts = auth_service.now()
        rel_id = str(uuid.uuid4())
        doc = {
            "_id": rel_id,
            "coach_id": body.coach_id,
            "athlete_id": body.athlete_id,
            "athlete_email": athlete.get("email"),
            "status": "active",
            "message": body.reason or "Assigned by administrator",
            "assigned_by": admin.id,
            "created_at": ts,
            "updated_at": ts,
            "responded_at": ts,
        }
        await d.coach_athlete_relationships.insert_one(doc)
        if body.grant_consent:
            await d.athlete_profiles.update_one(
                {"user_id": body.athlete_id},
                {"$set": {"coach_data_sharing_consent": True, "updated_at": ts}},
            )
        await auth_service.log_audit(
            "admin.coach_assigned",
            user_id=body.athlete_id,
            actor_id=admin.id,
            details={"coach_id": body.coach_id, "relationship_id": rel_id, "reason": body.reason},
        )
        return {"relationship_id": rel_id, "status": "active", "coach_id": body.coach_id, "athlete_id": body.athlete_id}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.delete("/relationships/{rel_id}")
async def revoke_relationship_admin(rel_id: str, admin: CurrentUser = Depends(require_roles("admin"))):
    try:
        d = repo.db()
        res = await d.coach_athlete_relationships.find_one_and_update(
            {"_id": rel_id},
            {"$set": {"status": "revoked", "updated_at": auth_service.now()}},
        )
        if not res:
            raise HTTPException(404, "Relationship not found")
        await auth_service.log_audit(
            "admin.coach_unassigned",
            user_id=res.get("athlete_id"),
            actor_id=admin.id,
            details={"coach_id": res.get("coach_id"), "relationship_id": rel_id},
        )
        return {"relationship_id": rel_id, "status": "revoked"}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.get("/audit-events")
async def audit_events(
    event_type: str = Query("", max_length=80),
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
):
    try:
        col = repo.db().audit_events
        flt = {"event_type": event_type} if event_type else {}
        total = await col.count_documents(flt)
        rows = await col.find(flt, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
        items = [
            {**r, "created_at": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at")}
            for r in rows
        ]
        return {"items": items, "total": total, "limit": limit, "skip": skip}
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")
