from fastapi import APIRouter, HTTPException
from app.core.config import get_settings
from app.schemas.models import Athlete, Sport
from app.services.catalog import list_sports

router = APIRouter(prefix="/api/v1")


@router.get("/sports", response_model=list[Sport])
def sports():
    return list_sports()


@router.get("/athletes/me", response_model=Athlete)
def me():
    if get_settings().app_env != "development":
        raise HTTPException(401, "Authentication is not implemented yet")
    return Athlete(id="dev-athlete", display_name="Development athlete", mode="development")
