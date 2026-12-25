from fastapi import APIRouter, Header, HTTPException
from app.api.deps import require_user
from app.core.config import get_settings
from app.schemas.models import Athlete, Sport
from app.services.catalog import list_sports

router = APIRouter(prefix="/api/v1")


@router.get("/sports", response_model=list[Sport])
def sports():
    return list_sports()


@router.get("/athletes/me", response_model=Athlete)
async def me(authorization: str = Header("")):
    """Authenticate Bearer JWT when supplied; otherwise allow dev-athlete only in development mode."""
    if authorization:
        user = await require_user(authorization)
        return Athlete(id=user.id, display_name=user.full_name, mode="development" if get_settings().app_env == "development" else "authenticated")
    if get_settings().app_env != "development":
        raise HTTPException(401, "Authentication required")
    return Athlete(id="dev-athlete", display_name="Development athlete", mode="development")
