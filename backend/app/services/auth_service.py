"""Authentication, session, refresh-token rotation/reuse detection, email verification, password recovery, and security audit service."""
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pymongo.errors import DuplicateKeyError
from app.core import security
from app.core.config import get_settings
from app.repositories import auth_repository as repo
from app.services import email_service


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now() -> datetime:
    return datetime.now(timezone.utc)


def public_user(u: dict) -> dict:
    return {
        "id": u["_id"],
        "full_name": u["full_name"],
        "email": u["email"],
        "username": u.get("username"),
        "role": u["role"],
        "status": u.get("status", "active"),
        "email_verified": bool(u.get("email_verified", False)),
        "created_at": u["created_at"].isoformat() if hasattr(u.get("created_at"), "isoformat") else u.get("created_at"),
    }


async def log_audit(event_type: str, user_id: str | None = None, actor_id: str | None = None, details: dict | None = None) -> None:
    safe_details = {k: v for k, v in (details or {}).items() if k not in ("password", "token", "refresh_token", "access_token", "password_hash")}
    await repo.db().audit_events.insert_one({
        "_id": str(uuid.uuid4()),
        "event_type": event_type,
        "user_id": user_id,
        "actor_id": actor_id or user_id,
        "details": safe_details,
        "created_at": now(),
    })


async def _issue_email_token(collection_name: str, user_id: str, email: str, ttl: timedelta) -> str:
    raw = security.generate_opaque_token(32)
    ts = now()
    await repo.db()[collection_name].insert_one({
        "_id": str(uuid.uuid4()),
        "token_hash": security.hash_token(raw),
        "user_id": user_id,
        "email": email,
        "used": False,
        "created_at": ts,
        "expires_at": ts + ttl,
    })
    return raw


async def register(
    *,
    full_name: str,
    email: str,
    password: str,
    role: str = "athlete",
    username: str | None = None,
    accepted_terms: bool = True,
    admin_verification_token: str | None = None,
) -> dict:
    if not accepted_terms:
        raise AuthError("You must accept the terms and privacy policy", 422)
    try:
        norm_email = security.normalize_email(email)
        security.validate_password(password)
    except ValueError as e:
        raise AuthError(str(e), 422) from e

    if role not in ("athlete", "coach", "admin"):
        raise AuthError("Invalid account role", 422)

    if role == "admin":
        expected = get_settings().admin_registration_token
        if not expected:
            raise AuthError("Admin registration is not configured on this server (ADMIN_REGISTRATION_TOKEN missing)", 503)
        supplied = (admin_verification_token or "").strip()
        if not supplied or not secrets.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
            raise AuthError("Invalid or missing Admin Verification Token", 403)

    norm_username = (username or "").strip().lower() or None
    ts = now()
    user_id = str(uuid.uuid4())
    user_doc = {
        "_id": user_id,
        "full_name": full_name.strip(),
        "email": norm_email,
        "username": norm_username,
        "password_hash": security.hash_password(password),
        "role": role,
        "status": "active",
        "email_verified": False,
        "terms_accepted_at": ts,
        "created_at": ts,
        "updated_at": ts,
    }
    d = repo.db()
    try:
        await d.users.insert_one(user_doc)
    except DuplicateKeyError:
        # Generic message to prevent email/username enumeration
        raise AuthError("Unable to create account with the provided details", 409)

    try:
        if role == "athlete":
            await d.athlete_profiles.insert_one({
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
            })
        else:
            await d.coach_profiles.insert_one({
                "user_id": user_id,
                "full_name": user_doc["full_name"],
                "bio": "",
                "specializations": [],
                "certifications": [],
                "years_experience": 0,
                "timezone": "UTC",
                "created_at": ts,
                "updated_at": ts,
            })

        await d.privacy_consents.insert_one({
            "user_id": user_id,
            "consent_type": "terms_and_privacy",
            "granted": True,
            "recorded_at": ts,
        })

        token = await _issue_email_token(
            "email_verification_tokens",
            user_id,
            norm_email,
            timedelta(hours=get_settings().email_verification_hours),
        )
    except Exception:
        await d.email_verification_tokens.delete_many({"user_id": user_id}) if hasattr(d.email_verification_tokens, "delete_many") else None
        await d.privacy_consents.delete_many({"user_id": user_id}) if hasattr(d.privacy_consents, "delete_many") else None
        await d.athlete_profiles.delete_one({"user_id": user_id})
        await d.coach_profiles.delete_one({"user_id": user_id})
        await d.users.delete_one({"_id": user_id})
        raise
    verify_url = f"{get_settings().frontend_base_url}/verify-email?token={token}"
    email_service.send_email(
        norm_email,
        "Verify your ATHLETIX AI email",
        f"Welcome to ATHLETIX AI! Verify your email: {verify_url}",
        meta={"type": "email_verification", "token": token},
    )
    await log_audit("auth.register", user_id=user_id, details={"role": role})
    return {
        "message": "Account created. Please check your email to verify your address.",
        "user": public_user(user_doc),
    }


async def _check_lockout(key: str) -> None:
    rec = await repo.db().login_attempts.find_one({"key": key})
    if not rec:
        return
    locked_until = rec.get("locked_until")
    if locked_until and locked_until > now():
        raise AuthError("Too many failed login attempts. Please try again later.", 429)


async def _record_login_failure(key: str) -> None:
    s = get_settings()
    ts = now()
    rec = await repo.db().login_attempts.find_one({"key": key})
    count = (rec.get("count", 0) if rec else 0) + 1
    locked_until = None
    if count >= s.login_max_attempts:
        # Progressive temporary lockout (never permanent!)
        multiplier = min(2 ** (count - s.login_max_attempts), 8)
        locked_until = ts + timedelta(seconds=s.login_lockout_seconds * multiplier)
    await repo.db().login_attempts.update_one(
        {"key": key},
        {
            "$set": {
                "count": count,
                "locked_until": locked_until,
                "updated_at": ts,
                "expires_at": ts + timedelta(hours=1),
            }
        },
        upsert=True,
    )


async def _clear_login_failures(key: str) -> None:
    await repo.db().login_attempts.delete_one({"key": key})


async def _create_session_and_tokens(user: dict, user_agent: str = "", ip: str = "") -> dict:
    s = get_settings()
    ts = now()
    session_id = str(uuid.uuid4())
    family_id = str(uuid.uuid4())
    raw_refresh = security.generate_opaque_token(48)
    csrf_token = security.generate_opaque_token(24)
    expires_at = ts + timedelta(days=s.refresh_token_days)

    await repo.db().sessions.insert_one({
        "session_id": session_id,
        "user_id": user["_id"],
        "family_id": family_id,
        "csrf_hash": security.hash_token(csrf_token),
        "user_agent": (user_agent or "")[:200],
        "ip_address": (ip or "")[:64],
        "revoked": False,
        "created_at": ts,
        "last_used_at": ts,
        "expires_at": expires_at,
    })
    await repo.db().refresh_tokens.insert_one({
        "token_hash": security.hash_token(raw_refresh),
        "session_id": session_id,
        "family_id": family_id,
        "user_id": user["_id"],
        "used": False,
        "revoked": False,
        "created_at": ts,
        "expires_at": expires_at,
    })
    access_token, expires_in = security.create_access_token(
        user_id=user["_id"], session_id=session_id, role=user["role"], email=user["email"]
    )
    return {
        "access_token": access_token,
        "expires_in": expires_in,
        "refresh_token": raw_refresh,
        "csrf_token": csrf_token,
        "session_id": session_id,
        "user": public_user(user),
    }


async def login(*, email: str, password: str, user_agent: str = "", ip: str = "") -> dict:
    try:
        norm_email = security.normalize_email(email)
    except ValueError:
        raise AuthError("Invalid email or password", 401)

    lock_key = f"email:{norm_email}"
    await _check_lockout(lock_key)

    user = await repo.db().users.find_one({"email": norm_email})
    if not user or not security.verify_password(user.get("password_hash", ""), password):
        await _record_login_failure(lock_key)
        await log_audit("auth.login_failed", user_id=user["_id"] if user else None, details={"reason": "invalid_credentials"})
        raise AuthError("Invalid email or password", 401)

    if user.get("status") == "suspended":
        raise AuthError("Account is suspended. Please contact an administrator.", 403)
    if user.get("status") == "pending_deletion":
        raise AuthError("Account is scheduled for deletion.", 403)
    if get_settings().require_email_verification and not user.get("email_verified"):
        raise AuthError("Please verify your email address before signing in.", 403)

    await _clear_login_failures(lock_key)
    tokens = await _create_session_and_tokens(user, user_agent=user_agent, ip=ip)
    await log_audit("auth.login", user_id=user["_id"], details={"session_id": tokens["session_id"]})
    return tokens


async def refresh_session(raw_refresh: str, csrf_cookie: str = "", csrf_header: str = "", *, require_csrf: bool = False) -> dict:
    if not raw_refresh:
        raise AuthError("Refresh token missing", 401)
    if require_csrf and not security.verify_csrf(csrf_cookie, csrf_header):
        raise AuthError("Invalid CSRF token", 403)

    tok_hash = security.hash_token(raw_refresh)
    d = repo.db()
    rec = await d.refresh_tokens.find_one({"token_hash": tok_hash})
    if not rec:
        raise AuthError("Invalid refresh token", 401)

    ts = now()
    if rec.get("used") or rec.get("revoked"):
        # REUSE DETECTION: revoke the entire session and refresh family!
        await d.refresh_tokens.update_many({"family_id": rec["family_id"]}, {"$set": {"revoked": True}})
        await d.sessions.update_one({"session_id": rec["session_id"]}, {"$set": {"revoked": True, "revoked_at": ts}})
        await log_audit("auth.refresh_reuse_detected", user_id=rec["user_id"], details={"session_id": rec["session_id"]})
        raise AuthError("Refresh token reuse detected; session revoked", 401)

    if rec["expires_at"] < ts:
        raise AuthError("Refresh token expired", 401)

    session = await d.sessions.find_one({"session_id": rec["session_id"]})
    if not session or session.get("revoked") or session["expires_at"] < ts:
        raise AuthError("Session revoked or expired", 401)

    user = await d.users.find_one({"_id": rec["user_id"]})
    if not user or user.get("status") != "active":
        raise AuthError("Account inactive", 403)
    if get_settings().require_email_verification and not user.get("email_verified"):
        raise AuthError("Email verification required", 403)

    # Atomically mark old token used (prevents double-rotation race)
    mark = await d.refresh_tokens.update_one(
        {"token_hash": tok_hash, "used": False, "revoked": False},
        {"$set": {"used": True, "used_at": ts}},
    )
    if not getattr(mark, "matched_count", 0):
        raise AuthError("Refresh token already used", 401)

    new_raw = security.generate_opaque_token(48)
    new_csrf = security.generate_opaque_token(24)
    new_exp = ts + timedelta(days=get_settings().refresh_token_days)
    await d.refresh_tokens.insert_one({
        "token_hash": security.hash_token(new_raw),
        "session_id": session["session_id"],
        "family_id": rec["family_id"],
        "user_id": user["_id"],
        "used": False,
        "revoked": False,
        "created_at": ts,
        "expires_at": new_exp,
    })
    await d.sessions.update_one(
        {"session_id": session["session_id"]},
        {"$set": {"last_used_at": ts, "expires_at": new_exp, "csrf_hash": security.hash_token(new_csrf)}},
    )
    access_token, expires_in = security.create_access_token(
        user_id=user["_id"], session_id=session["session_id"], role=user["role"], email=user["email"]
    )
    return {
        "access_token": access_token,
        "expires_in": expires_in,
        "refresh_token": new_raw,
        "csrf_token": new_csrf,
        "session_id": session["session_id"],
        "user": public_user(user),
    }


async def revoke_session(user_id: str, session_id: str) -> bool:
    ts = now()
    d = repo.db()
    res = await d.sessions.update_one(
        {"session_id": session_id, "user_id": user_id},
        {"$set": {"revoked": True, "revoked_at": ts}},
    )
    await d.refresh_tokens.update_many(
        {"session_id": session_id, "user_id": user_id},
        {"$set": {"revoked": True}},
    )
    ok = bool(getattr(res, "matched_count", 0))
    if ok:
        await log_audit("auth.session_revoked", user_id=user_id, details={"session_id": session_id})
    return ok


async def revoke_all_sessions(user_id: str, *, except_session_id: str | None = None) -> int:
    ts = now()
    d = repo.db()
    sq: dict = {"user_id": user_id, "revoked": False}
    if except_session_id:
        sq["session_id"] = {"$ne": except_session_id}
    res = await d.sessions.update_many(sq, {"$set": {"revoked": True, "revoked_at": ts}})
    tq: dict = {"user_id": user_id, "revoked": False}
    if except_session_id:
        tq["session_id"] = {"$ne": except_session_id}
    await d.refresh_tokens.update_many(tq, {"$set": {"revoked": True}})
    await log_audit("auth.logout_all", user_id=user_id, details={"kept_session": bool(except_session_id)})
    return int(getattr(res, "matched_count", 0))


async def list_sessions(user_id: str) -> list[dict]:
    rows = await repo.db().sessions.find(
        {"user_id": user_id, "revoked": False},
        {"_id": 0, "csrf_hash": 0},
    ).sort("last_used_at", -1).to_list(100)
    return [
        {
            **r,
            "created_at": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at"),
            "last_used_at": r["last_used_at"].isoformat() if hasattr(r.get("last_used_at"), "isoformat") else r.get("last_used_at"),
            "expires_at": r["expires_at"].isoformat() if hasattr(r.get("expires_at"), "isoformat") else r.get("expires_at"),
        }
        for r in rows
    ]


async def verify_email(raw_token: str) -> dict:
    tok_hash = security.hash_token(raw_token)
    d = repo.db()
    ts = now()
    rec = await d.email_verification_tokens.find_one({"token_hash": tok_hash})
    if not rec or rec.get("used") or rec["expires_at"] < ts:
        raise AuthError("Invalid or expired verification token", 400)
    mark = await d.email_verification_tokens.update_one(
        {"token_hash": tok_hash, "used": False},
        {"$set": {"used": True, "used_at": ts}},
    )
    if not getattr(mark, "matched_count", 0):
        raise AuthError("Verification token already used", 400)
    await d.users.update_one({"_id": rec["user_id"]}, {"$set": {"email_verified": True, "updated_at": ts}})
    await log_audit("auth.email_verified", user_id=rec["user_id"])
    return {"verified": True, "message": "Email verified successfully."}


async def resend_verification(email: str) -> dict:
    try:
        norm = security.normalize_email(email)
    except ValueError:
        return {"message": "If an unverified account exists for that email, a verification link has been sent."}
    user = await repo.db().users.find_one({"email": norm})
    if user and not user.get("email_verified"):
        tok = await _issue_email_token(
            "email_verification_tokens",
            user["_id"],
            norm,
            timedelta(hours=get_settings().email_verification_hours),
        )
        url = f"{get_settings().frontend_base_url}/verify-email?token={tok}"
        email_service.send_email(
            norm,
            "Verify your ATHLETIX AI email",
            f"Verify your email: {url}",
            meta={"type": "email_verification", "token": tok},
        )
    return {"message": "If an unverified account exists for that email, a verification link has been sent."}


async def forgot_password(email: str) -> dict:
    try:
        norm = security.normalize_email(email)
    except ValueError:
        return {"message": "If an account exists for that email, a password reset link has been sent."}
    user = await repo.db().users.find_one({"email": norm})
    if user and user.get("status") == "active":
        tok = await _issue_email_token(
            "password_reset_tokens",
            user["_id"],
            norm,
            timedelta(minutes=get_settings().password_reset_minutes),
        )
        url = f"{get_settings().frontend_base_url}/reset-password?token={tok}"
        email_service.send_email(
            norm,
            "Reset your ATHLETIX AI password",
            f"Reset your password: {url}",
            meta={"type": "password_reset", "token": tok},
        )
        await log_audit("auth.password_reset_requested", user_id=user["_id"])
    return {"message": "If an account exists for that email, a password reset link has been sent."}


async def reset_password(raw_token: str, new_password: str) -> dict:
    try:
        security.validate_password(new_password)
    except ValueError as e:
        raise AuthError(str(e), 422) from e
    tok_hash = security.hash_token(raw_token)
    d = repo.db()
    ts = now()
    rec = await d.password_reset_tokens.find_one({"token_hash": tok_hash})
    if not rec or rec.get("used") or rec["expires_at"] < ts:
        raise AuthError("Invalid or expired password reset token", 400)
    mark = await d.password_reset_tokens.update_one(
        {"token_hash": tok_hash, "used": False},
        {"$set": {"used": True, "used_at": ts}},
    )
    if not getattr(mark, "matched_count", 0):
        raise AuthError("Password reset token already used", 400)
    await d.users.update_one(
        {"_id": rec["user_id"]},
        {"$set": {"password_hash": security.hash_password(new_password), "updated_at": ts}},
    )
    # Revoke ALL active sessions on password reset
    await revoke_all_sessions(rec["user_id"])
    await log_audit("auth.password_reset_completed", user_id=rec["user_id"])
    return {"message": "Password reset successfully. Please sign in again."}


async def change_password(user_id: str, current_password: str, new_password: str, current_session_id: str) -> dict:
    try:
        security.validate_password(new_password)
    except ValueError as e:
        raise AuthError(str(e), 422) from e
    user = await repo.db().users.find_one({"_id": user_id})
    if not user or not security.verify_password(user.get("password_hash", ""), current_password):
        raise AuthError("Current password is incorrect", 400)
    await repo.db().users.update_one(
        {"_id": user_id},
        {"$set": {"password_hash": security.hash_password(new_password), "updated_at": now()}},
    )
    await revoke_all_sessions(user_id, except_session_id=current_session_id)
    email_service.send_email(
        user["email"],
        "Your ATHLETIX AI password was changed",
        "Your password was changed. If this was not you, reset it immediately.",
        meta={"type": "password_changed"},
    )
    await log_audit("auth.password_changed", user_id=user_id)
    return {"message": "Password updated successfully. Other sessions have been revoked."}
