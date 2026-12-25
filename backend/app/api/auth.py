"""Authentication API routes with HttpOnly refresh cookies, CSRF protection, and session management."""
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pymongo.errors import PyMongoError
from app.api.deps import CurrentUser, require_user
from app.core.config import get_settings
from app.schemas.auth import (
    ChangePasswordRequest, EmailOnlyRequest, LoginRequest, RegisterRequest,
    ResetPasswordRequest, TokenResponse, VerifyEmailRequest,
)
from app.services import auth_service
from app.repositories import auth_repository as repo

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
REFRESH_COOKIE = "athletix_refresh"
CSRF_COOKIE = "athletix_csrf"


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    s = get_settings()
    max_age = s.refresh_token_days * 86400
    response.set_cookie(
        REFRESH_COOKIE, refresh_token, httponly=True, secure=s.cookie_secure,
        samesite=s.cookie_samesite, max_age=max_age, path="/api/v1/auth",
    )
    response.set_cookie(
        CSRF_COOKIE, csrf_token, httponly=False, secure=s.cookie_secure,
        samesite=s.cookie_samesite, max_age=max_age, path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE, path="/")


async def _run(coro):
    try:
        return await coro
    except auth_service.AuthError as e:
        raise HTTPException(e.status, str(e))
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")


@router.post("/register", status_code=201)
async def register(body: RegisterRequest):
    return await _run(auth_service.register(
        full_name=body.full_name,
        email=body.email,
        password=body.password,
        role=body.role,
        username=body.username,
        accepted_terms=body.accepted_terms,
        admin_verification_token=body.admin_verification_token,
    ))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, response: Response):
    tokens = await _run(auth_service.login(
        email=body.email, password=body.password,
        user_agent=request.headers.get("user-agent", ""),
        ip=request.client.host if request.client else "",
    ))
    _set_auth_cookies(response, tokens["refresh_token"], tokens["csrf_token"])
    return TokenResponse(
        access_token=tokens["access_token"],
        expires_in=tokens["expires_in"],
        csrf_token=tokens["csrf_token"],
        user=tokens["user"],
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    refresh_cookie: str = Cookie("", alias=REFRESH_COOKIE),
    csrf_cookie: str = Cookie("", alias=CSRF_COOKIE),
    x_csrf_token: str = Header(""),
):
    tokens = await _run(auth_service.refresh_session(
        refresh_cookie, csrf_cookie=csrf_cookie, csrf_header=x_csrf_token, require_csrf=True,
    ))
    _set_auth_cookies(response, tokens["refresh_token"], tokens["csrf_token"])
    return TokenResponse(
        access_token=tokens["access_token"],
        expires_in=tokens["expires_in"],
        csrf_token=tokens["csrf_token"],
        user=tokens["user"],
    )


@router.post("/logout")
async def logout(response: Response, user: CurrentUser = Depends(require_user)):
    await _run(auth_service.revoke_session(user.id, user.session_id))
    _clear_auth_cookies(response)
    return {"message": "Signed out."}


@router.post("/logout-all")
async def logout_all(response: Response, user: CurrentUser = Depends(require_user)):
    count = await _run(auth_service.revoke_all_sessions(user.id))
    _clear_auth_cookies(response)
    return {"message": f"Signed out of {count} session(s)."}


@router.post("/verify-email")
async def verify_email(body: VerifyEmailRequest):
    return await _run(auth_service.verify_email(body.token))


@router.post("/resend-verification")
async def resend_verification(body: EmailOnlyRequest):
    return await _run(auth_service.resend_verification(body.email))


@router.post("/forgot-password")
async def forgot_password(body: EmailOnlyRequest):
    return await _run(auth_service.forgot_password(body.email))


@router.post("/reset-password")
async def reset_password(body: ResetPasswordRequest):
    return await _run(auth_service.reset_password(body.token, body.new_password))


@router.post("/change-password")
async def change_password(body: ChangePasswordRequest, user: CurrentUser = Depends(require_user)):
    return await _run(auth_service.change_password(
        user.id, body.current_password, body.new_password, user.session_id
    ))


@router.get("/me")
async def me(user: CurrentUser = Depends(require_user)):
    return user.model_dump()


@router.get("/sessions")
async def sessions(user: CurrentUser = Depends(require_user)):
    return await _run(auth_service.list_sessions(user.id))


@router.delete("/sessions/{session_id}", status_code=204)
async def revoke_one_session(session_id: str, user: CurrentUser = Depends(require_user)):
    if not await _run(auth_service.revoke_session(user.id, session_id)):
        raise HTTPException(404, "Session not found")


@router.get("/audit-events")
async def my_audit_events(user: CurrentUser = Depends(require_user)):
    try:
        rows = await repo.db().audit_events.find(
            {"user_id": user.id}, {"_id": 0}
        ).sort("created_at", -1).limit(50).to_list(50)
        return [
            {**r, "created_at": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at")}
            for r in rows
        ]
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")
