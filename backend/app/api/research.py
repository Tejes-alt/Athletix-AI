"""Stage 6 Research Lab FastAPI router."""
import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from app.api.deps import CurrentUser, require_user
from app.repositories import research_repository as repo
from app.research import data_quality, reports, statistics
from app.research.schemas import (
    AnalysisRequest,
    CohortCreate,
    CollaboratorAdd,
    DatasetCreate,
    ExperimentCreate,
    ExperimentUpdate,
    FindingCreate,
    HypothesisCreate,
    HypothesisStatusUpdate,
    ParticipantCreate,
    PowerAnalysisRequest,
    ProjectCreate,
    ProjectUpdate,
    ResearchAssistantRequest,
)
from app.services import research_service as svc

router = APIRouter(prefix="/api/v1/research", tags=["research-lab"])


@router.get("/dashboard")
async def research_dashboard(user: CurrentUser = Depends(require_user)):
    return await svc.get_dashboard(user)


# ---------- Projects ----------

@router.get("/projects")
async def list_projects(user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_projects(user)}


@router.post("/projects", status_code=201)
async def create_project(body: ProjectCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_project(user, body)


@router.get("/projects/{project_id}")
async def get_project(project_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_project(user, project_id)


@router.patch("/projects/{project_id}")
async def update_project(project_id: str, body: ProjectUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_project(user, project_id, body)


# ---------- Hypotheses ----------

@router.get("/hypotheses")
async def list_hypotheses(project_id: str, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_hypotheses(user, project_id)}


@router.post("/hypotheses", status_code=201)
async def create_hypothesis(body: HypothesisCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_hypothesis(user, body)


@router.patch("/hypotheses/{hypothesis_id}/status")
async def update_hypothesis_status(hypothesis_id: str, body: HypothesisStatusUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_hypothesis_status(user, hypothesis_id, body)


# ---------- Experiments ----------

@router.get("/experiments")
async def list_experiments(project_id: str, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_experiments(user, project_id)}


@router.post("/experiments", status_code=201)
async def create_experiment(body: ExperimentCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_experiment(user, body)


@router.patch("/experiments/{experiment_id}")
async def update_experiment(experiment_id: str, body: ExperimentUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_experiment(user, experiment_id, body)


# ---------- Cohorts & Participants ----------

@router.post("/cohorts", status_code=201)
async def create_cohort(body: CohortCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_cohort(user, body)


@router.post("/participants", status_code=201)
async def create_participant(body: ParticipantCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_participant(user, body)


@router.post("/participants/{participant_id}/revoke-consent")
async def revoke_consent(participant_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.revoke_participant_consent(user, participant_id)


# ---------- Datasets & CSV Import ----------

@router.get("/datasets")
async def list_datasets(project_id: str, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_datasets(user, project_id)}


@router.post("/datasets", status_code=201)
async def create_dataset(body: DatasetCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_dataset(user, body)


@router.post("/datasets/import-csv", status_code=201)
async def import_csv_dataset(
    project_id: str = Form(...),
    name: str = Form(...),
    experiment_id: str | None = Form(None),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_user),
):
    raw = await file.read()
    try:
        rows, _cols = data_quality.parse_csv_bytes(raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return await svc.create_dataset(user, DatasetCreate(project_id=project_id, experiment_id=experiment_id, name=name, source="csv_import", rows=rows))


# ---------- Analyses & Power ----------

@router.get("/analyses")
async def list_analyses(project_id: str, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_analyses(user, project_id)}


@router.post("/analyses", status_code=201)
async def run_analysis(body: AnalysisRequest, user: CurrentUser = Depends(require_user)):
    return await svc.execute_analysis(user, body)


@router.post("/power-analysis")
async def power_analysis(body: PowerAnalysisRequest, user: CurrentUser = Depends(require_user)):
    return statistics.estimate_sample_size(body.design, body.effect_size_d, body.alpha, body.power)


# ---------- Findings, Collaboration, Reports & Assistant ----------

@router.get("/findings")
async def list_findings(project_id: str, user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_findings(user, project_id)}


@router.post("/findings", status_code=201)
async def create_finding(body: FindingCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_finding(user, body)


@router.post("/collaboration/{project_id}", status_code=201)
async def add_collaborator(project_id: str, body: CollaboratorAdd, user: CurrentUser = Depends(require_user)):
    return await svc.add_collaborator(user, project_id, body)


@router.post("/reports/{project_id}", status_code=201)
async def generate_report(project_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.generate_report(user, project_id)


@router.get("/reports/{report_id}/download")
async def download_report(report_id: str, format: str = "pdf", user: CurrentUser = Depends(require_user)):
    rep = await repo.db().research_reports.find_one({"report_id": report_id})
    if not rep:
        raise HTTPException(404, "Research report not found")
    await svc._require_project_access(user, rep["project_id"])
    clean = svc._clean(rep)
    if format == "json":
        return Response(content=json.dumps(clean, indent=2, default=str), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{report_id}.json"'})
    return Response(content=reports.render_research_pdf(clean), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'})


@router.post("/assistant")
async def research_assistant(body: ResearchAssistantRequest, user: CurrentUser = Depends(require_user)):
    return await svc.ask_research_assistant(user, body)
