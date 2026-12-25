"""Reusable FastAPI authentication and RBAC authorization dependencies."""
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel
from pymongo.errors import PyMongoError
from app.core import security
from app.core.config import get_settings
from app.repositories import auth_repository as repo
from app.services.auth_service import now


class CurrentUser(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    session_id: str
    email_verified: bool = False


async def require_user(authorization: str = Header("")) -> CurrentUser:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Authentication required")
    raw_token = authorization[7:].strip()
    if not raw_token:
        raise HTTPException(401, "Authentication required")
    try:
        payload = security.decode_access_token(raw_token)
    except ValueError as e:
        raise HTTPException(401, str(e))

    try:
        d = repo.db()
        session = await d.sessions.find_one({"session_id": payload["sid"], "user_id": payload["sub"]})
        if not session or session.get("revoked") or session["expires_at"] < now():
            raise HTTPException(401, "Session expired or revoked")
        user = await d.users.find_one({"_id": payload["sub"]})
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")

    if not user or user.get("status") != "active":
        raise HTTPException(403, "Account is not active")
    if get_settings().require_email_verification and not user.get("email_verified"):
        raise HTTPException(403, "Email verification required")

    return CurrentUser(
        id=user["_id"],
        email=user["email"],
        full_name=user["full_name"],
        role=user["role"],
        session_id=session["session_id"],
        email_verified=bool(user.get("email_verified", False)),
    )


def require_roles(*allowed_roles: str):
    async def _checker(user: CurrentUser = Depends(require_user)) -> CurrentUser:
        if user.role not in allowed_roles:
            raise HTTPException(403, "Insufficient permissions")
        return user
    return _checker
