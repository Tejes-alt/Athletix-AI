"""Stage 4 Athlete Evolution, Performance Intelligence & Digital Twin FastAPI router."""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from app.api.deps import CurrentUser, require_user
from app.evolution import report_builder
from app.repositories import evolution_repository as repo
from app.schemas.evolution import (
    AIInsightRequest,
    DevelopmentNoteCreate,
    DigitalTwinRecalculateRequest,
    ForecastGenerateRequest,
    GoalCreate,
    GoalUpdate,
    RecoveryObservationCreate,
    ReportGenerateRequest,
)
from app.services import evolution_service as svc

router = APIRouter(prefix="/api/v1", tags=["evolution"])


# ---------- Digital Twin ----------

@router.get("/digital-twin")
async def get_digital_twin(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_digital_twin(user, athlete_id=athlete_id)


@router.get("/digital-twin/history")
async def digital_twin_history(
    athlete_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_snapshots(user, athlete_id=athlete_id, page=page, page_size=page_size)


@router.get("/digital-twin/compare")
async def digital_twin_compare(
    from_version: int | None = None,
    to_version: int | None = None,
    athlete_id: str | None = None,
    user: CurrentUser = Depends(require_user),
):
    return await svc.compare_snapshots(user, from_version=from_version, to_version=to_version, athlete_id=athlete_id)


@router.post("/digital-twin/recalculate")
async def digital_twin_recalculate(
    body: DigitalTwinRecalculateRequest = DigitalTwinRecalculateRequest(),
    athlete_id: str | None = None,
    user: CurrentUser = Depends(require_user),
):
    return await svc.recalculate_digital_twin(user, body, athlete_id=athlete_id)


@router.post("/digital-twin/snapshots/{snapshot_id}/restore")
async def digital_twin_restore(snapshot_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.restore_snapshot(user, snapshot_id)


# ---------- Baselines ----------

@router.get("/evolution/baselines")
async def get_baselines(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_baselines(user, athlete_id=athlete_id)


@router.post("/evolution/baselines/recalculate")
async def recalculate_baselines(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.recalculate_baselines(user, athlete_id=athlete_id)


# ---------- Overview, Trends & Intelligence ----------

@router.get("/evolution/overview")
async def evolution_overview(range: str = "30d", athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_overview(user, range_key=range, athlete_id=athlete_id)


@router.get("/evolution/trends")
async def evolution_trends(range: str = "90d", athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_trends(user, range_key=range, athlete_id=athlete_id)


@router.get("/evolution/insights")
async def evolution_insights(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_intelligence(user, athlete_id=athlete_id)


@router.post("/evolution/insights/generate")
async def evolution_insights_generate(
    body: AIInsightRequest = AIInsightRequest(),
    athlete_id: str | None = None,
    user: CurrentUser = Depends(require_user),
):
    return await svc.generate_ai_insight(user, body, athlete_id=athlete_id)


@router.get("/evolution/plateaus")
async def evolution_plateaus(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    intel = await svc.get_intelligence(user, athlete_id=athlete_id)
    return {"items": intel["plateaus"]}


@router.get("/evolution/regressions")
async def evolution_regressions(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    intel = await svc.get_intelligence(user, athlete_id=athlete_id)
    return {"items": intel["regressions"]}


@router.get("/evolution/compare")
async def evolution_compare(days: int = Query(30, ge=7, le=365), athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.compare_periods(user, days=days, athlete_id=athlete_id)


# ---------- Forecasts ----------

@router.get("/evolution/forecasts")
async def list_forecasts(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_forecasts(user, athlete_id=athlete_id)}


@router.post("/evolution/forecasts/generate", status_code=201)
async def generate_forecast(body: ForecastGenerateRequest, athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.generate_forecast(user, body, athlete_id=athlete_id)


# ---------- Goals ----------

@router.get("/evolution/goals")
async def list_goals(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_goals(user, athlete_id=athlete_id)}


@router.post("/evolution/goals", status_code=201)
async def create_goal(body: GoalCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_goal(user, body)


@router.patch("/evolution/goals/{goal_id}")
async def update_goal(goal_id: str, body: GoalUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_goal(user, goal_id, body)


@router.get("/evolution/goals/{goal_id}/progress")
async def goal_progress(goal_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_goal_progress(user, goal_id)


# ---------- Recovery & Biomechanics ----------

@router.post("/recovery/observations", status_code=201)
async def record_recovery(body: RecoveryObservationCreate, user: CurrentUser = Depends(require_user)):
    return await svc.record_recovery(user, body)


@router.get("/recovery/history")
async def recovery_history(athlete_id: str | None = None, limit: int = Query(30, ge=1, le=200), user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_recovery_history(user, athlete_id=athlete_id, limit=limit)}


@router.get("/recovery/readiness")
async def recovery_readiness(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_readiness(user, athlete_id=athlete_id)


@router.get("/evolution/biomechanics")
async def biomechanics_evolution(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.get_biomechanics_evolution(user, athlete_id=athlete_id)


# ---------- Reports, Milestones & Notifications ----------

@router.post("/evolution/reports/generate", status_code=201)
async def generate_report(body: ReportGenerateRequest, athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return await svc.generate_report(user, body, athlete_id=athlete_id)


@router.get("/evolution/reports")
async def list_reports(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_reports(user, athlete_id=athlete_id)}


@router.get("/evolution/reports/{report_id}")
async def get_report(report_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_report(user, report_id)


@router.get("/evolution/reports/{report_id}/download")
async def download_report(report_id: str, format: str = Query("pdf", pattern="^(pdf|json)$"), user: CurrentUser = Depends(require_user)):
    rep = await svc.get_report(user, report_id)
    if format == "json":
        import json
        return Response(
            content=json.dumps(rep, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{report_id}.json"'},
        )
    pdf_bytes = report_builder.render_report_pdf(rep)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'},
    )


@router.get("/evolution/milestones")
async def list_milestones(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    target = await svc._resolve_target(user, athlete_id)
    rows = await repo.db().athlete_milestones.find({"athlete_id": target}).to_list(100)
    rows.sort(key=lambda r: str(r.get("achieved_at") or ""), reverse=True)
    return {"items": [svc._clean(r) for r in rows]}


@router.get("/evolution/notifications")
async def list_notifications(user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_notifications(user)}


@router.post("/evolution/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.mark_notification_read(user, notification_id)


# ---------- Coach Performance Intelligence ----------

@router.get("/coaches/athletes/{athlete_id}/evolution")
async def coach_athlete_evolution(athlete_id: str, range: str = "30d", user: CurrentUser = Depends(require_user)):
    return await svc.get_overview(user, range_key=range, athlete_id=athlete_id)


@router.get("/coaches/athletes/{athlete_id}/digital-twin")
async def coach_athlete_digital_twin(athlete_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_digital_twin(user, athlete_id=athlete_id)


@router.post("/coaches/athletes/{athlete_id}/development-notes", status_code=201)
async def coach_add_development_note(athlete_id: str, body: DevelopmentNoteCreate, user: CurrentUser = Depends(require_user)):
    return await svc.add_development_note(user, athlete_id, body)
