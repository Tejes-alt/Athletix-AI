"""Stage 6 Research Lab service layer with project-level RBAC, protocol freeze/deviations, CSV import, SciPy stats, and reports."""
from datetime import datetime, timezone
import hashlib
import json
import uuid
from fastapi import HTTPException
from app.api.deps import CurrentUser
from app.repositories import research_repository as repo
from app.research import assistant, data_quality, statistics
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
from app.services import auth_service


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(doc: dict | None) -> dict | None:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k != "_id"}
    for k, v in list(out.items()):
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
    return out


async def _log_activity(project_id: str, user_id: str, action: str, details: dict | None = None) -> None:
    await repo.db().research_activity.insert_one({
        "activity_id": f"ract-{uuid.uuid4().hex[:10]}",
        "project_id": project_id,
        "user_id": user_id,
        "action": action,
        "details": details or {},
        "created_at": _now_iso(),
    })


async def _require_project_access(user: CurrentUser, project_id: str, write: bool = False) -> dict:
    d = repo.db()
    proj = await d.research_projects.find_one({"project_id": project_id})
    if not proj:
        raise HTTPException(404, "Research project not found")
    if proj["owner_id"] == user.id:
        return proj
    collab = await d.research_collaborators.find_one({"project_id": project_id, "user_id": user.id})
    if collab:
        if write and collab.get("role") == "observer":
            raise HTTPException(403, "Read-only observer cannot modify this project")
        return proj
    if not write and proj.get("visibility") == "internal_readonly":
        return proj
    raise HTTPException(403, "Not authorized to access this research project")


# ---------- Projects & Dashboard ----------

async def get_dashboard(user: CurrentUser) -> dict:
    d = repo.db()
    projects = await d.research_projects.find({"owner_id": user.id}).to_list(200)
    proj_ids = [p["project_id"] for p in projects]
    exps = await d.research_experiments.find({}).to_list(500)
    my_exps = [e for e in exps if e.get("project_id") in proj_ids]
    findings = await d.research_findings.find({}).to_list(500)
    my_findings = [f for f in findings if f.get("project_id") in proj_ids]
    datasets = await d.research_datasets.find({}).to_list(500)
    my_ds = [ds for ds in datasets if ds.get("project_id") in proj_ids]
    return {
        "total_projects": len(projects),
        "active_projects": sum(1 for p in projects if p.get("status") == "active"),
        "completed_experiments": sum(1 for e in my_exps if e.get("status") == "completed"),
        "experiments_awaiting_analysis": sum(1 for e in my_exps if e.get("status") in ("collecting", "analysis")),
        "datasets_count": len(my_ds),
        "findings_count": len(my_findings),
        "recent_findings": [_clean(f) for f in sorted(my_findings, key=lambda x: str(x.get("created_at") or ""), reverse=True)[:5]],
    }


async def create_project(user: CurrentUser, data: ProjectCreate) -> dict:
    ts = _now_iso()
    pid = f"rproj-{uuid.uuid4().hex[:10]}"
    doc = {"project_id": pid, "owner_id": user.id, "status": "draft", **data.model_dump(), "created_at": ts, "updated_at": ts}
    await repo.db().research_projects.insert_one(doc)
    await _log_activity(pid, user.id, "project_created")
    return _clean(doc)


async def list_projects(user: CurrentUser) -> list[dict]:
    d = repo.db()
    rows = await d.research_projects.find({}).to_list(300)
    collabs = await d.research_collaborators.find({"user_id": user.id}).to_list(200)
    collab_pids = {c["project_id"] for c in collabs}
    visible = [
        _clean(r) for r in rows
        if r.get("owner_id") == user.id or r.get("project_id") in collab_pids or r.get("visibility") == "internal_readonly"
    ]
    visible.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return visible


async def get_project(user: CurrentUser, project_id: str) -> dict:
    return _clean(await _require_project_access(user, project_id))


async def update_project(user: CurrentUser, project_id: str, data: ProjectUpdate) -> dict:
    await _require_project_access(user, project_id, write=True)
    updates = {**data.model_dump(exclude_unset=True), "updated_at": _now_iso()}
    await repo.db().research_projects.update_one({"project_id": project_id}, {"$set": updates})
    await _log_activity(project_id, user.id, "project_updated", {"fields": list(updates.keys())})
    return _clean(await repo.db().research_projects.find_one({"project_id": project_id}))


# ---------- Hypotheses ----------

async def create_hypothesis(user: CurrentUser, data: HypothesisCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    ts = _now_iso()
    hid = f"rhyp-{uuid.uuid4().hex[:10]}"
    doc = {"hypothesis_id": hid, "owner_id": user.id, "status": "draft", **data.model_dump(), "review_notes": None, "linked_analysis_id": None, "created_at": ts, "updated_at": ts}
    await repo.db().research_hypotheses.insert_one(doc)
    await _log_activity(data.project_id, user.id, "hypothesis_created", {"hypothesis_id": hid})
    return _clean(doc)


async def list_hypotheses(user: CurrentUser, project_id: str) -> list[dict]:
    await _require_project_access(user, project_id)
    rows = await repo.db().research_hypotheses.find({"project_id": project_id}).to_list(200)
    return [_clean(r) for r in rows]


async def update_hypothesis_status(user: CurrentUser, hypothesis_id: str, data: HypothesisStatusUpdate) -> dict:
    d = repo.db()
    h = await d.research_hypotheses.find_one({"hypothesis_id": hypothesis_id})
    if not h:
        raise HTTPException(404, "Hypothesis not found")
    await _require_project_access(user, h["project_id"], write=True)
    if data.status in ("supported", "not_supported"):
        if not data.linked_analysis_id:
            raise HTTPException(400, "Marking a hypothesis supported/not_supported requires a linked statistical analysis_id")
        ana = await d.research_analyses.find_one({"analysis_id": data.linked_analysis_id})
        if not ana:
            raise HTTPException(404, f"Referenced analysis '{data.linked_analysis_id}' does not exist")
        if ana.get("project_id") != h["project_id"]:
            raise HTTPException(403, "Referenced analysis belongs to a different research project")
        if (ana.get("result") or {}).get("status") != "ok":
            raise HTTPException(400, "Referenced analysis did not complete with sufficient data (status != 'ok')")
    await d.research_hypotheses.update_one(
        {"hypothesis_id": hypothesis_id},
        {"$set": {**data.model_dump(), "updated_at": _now_iso()}},
    )
    return _clean(await d.research_hypotheses.find_one({"hypothesis_id": hypothesis_id}))


# ---------- Experiments & Versioned Protocols ----------

async def create_experiment(user: CurrentUser, data: ExperimentCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    ts = _now_iso()
    eid = f"rexp-{uuid.uuid4().hex[:10]}"
    doc = {
        "experiment_id": eid,
        "owner_id": user.id,
        "status": "draft",
        "protocol_version": 1,
        "protocol_frozen": False,
        "deviations": [],
        **data.model_dump(),
        "variables": [v.model_dump() for v in data.variables],
        "created_at": ts,
        "updated_at": ts,
    }
    await repo.db().research_experiments.insert_one(doc)
    await repo.db().research_protocols.insert_one({
        "experiment_id": eid, "version_number": 1, "protocol_text": data.protocol_text,
        "changed_by": user.id, "change_reason": "Initial protocol", "frozen": False, "created_at": ts,
    })
    await _log_activity(data.project_id, user.id, "experiment_created", {"experiment_id": eid})
    return _clean(doc)


async def list_experiments(user: CurrentUser, project_id: str) -> list[dict]:
    await _require_project_access(user, project_id)
    rows = await repo.db().research_experiments.find({"project_id": project_id}).to_list(200)
    return [_clean(r) for r in rows]


async def update_experiment(user: CurrentUser, experiment_id: str, data: ExperimentUpdate) -> dict:
    d = repo.db()
    exp = await d.research_experiments.find_one({"experiment_id": experiment_id})
    if not exp:
        raise HTTPException(404, "Experiment not found")
    await _require_project_access(user, exp["project_id"], write=True)
    ts = _now_iso()
    updates: dict = {"updated_at": ts}
    if data.name is not None:
        updates["name"] = data.name
    if data.status is not None:
        updates["status"] = data.status
        if data.status == "preregistered":
            updates["protocol_frozen"] = True
    if data.protocol_text is not None:
        if exp.get("protocol_frozen") and not data.deviation_reason:
            raise HTTPException(400, "Changing a preregistered protocol requires a deviation_reason for the audit trail")
        next_ver = int(exp.get("protocol_version") or 1) + 1
        updates["protocol_version"] = next_ver
        updates["protocol_text"] = data.protocol_text
        if exp.get("protocol_frozen"):
            devs = list(exp.get("deviations") or [])
            devs.append({"version": next_ver, "reason": data.deviation_reason, "recorded_by": user.id, "recorded_at": ts})
            updates["deviations"] = devs
        await d.research_protocols.insert_one({
            "experiment_id": experiment_id, "version_number": next_ver, "protocol_text": data.protocol_text,
            "changed_by": user.id, "change_reason": data.deviation_reason or "Protocol edit",
            "frozen": bool(exp.get("protocol_frozen")), "created_at": ts,
        })
    await d.research_experiments.update_one({"experiment_id": experiment_id}, {"$set": updates})
    return _clean(await d.research_experiments.find_one({"experiment_id": experiment_id}))


# ---------- Cohorts & Participants ----------

async def create_cohort(user: CurrentUser, data: CohortCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    doc = {"cohort_id": f"rcoh-{uuid.uuid4().hex[:10]}", "owner_id": user.id, **data.model_dump(), "created_at": _now_iso()}
    await repo.db().research_cohorts.insert_one(doc)
    return _clean(doc)


async def create_participant(user: CurrentUser, data: ParticipantCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    ts = _now_iso()
    pid = f"rpar-{uuid.uuid4().hex[:10]}"
    doc = {"participant_id": pid, "owner_id": user.id, "status": "enrolled", **data.model_dump(), "created_at": ts, "updated_at": ts}
    await repo.db().research_participants.insert_one(doc)
    return _clean(doc)


# ---------- Datasets & CSV Import ----------

async def create_dataset(user: CurrentUser, data: DatasetCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    quality = data_quality.assess_data_quality(data.rows)
    ts = _now_iso()
    did = f"rds-{uuid.uuid4().hex[:10]}"
    doc = {
        "dataset_id": did,
        "owner_id": user.id,
        "project_id": data.project_id,
        "experiment_id": data.experiment_id,
        "name": data.name,
        "source": data.source,
        "units": data.units,
        "rows": data.rows,
        "quality": quality,
        "dataset_checksum_sha256": hashlib.sha256(json.dumps(data.rows, sort_keys=True, default=str).encode("utf-8")).hexdigest(),
        "version": 1,
        "immutable_raw": True,
        "created_at": ts,
    }
    await repo.db().research_datasets.insert_one(doc)
    await _log_activity(data.project_id, user.id, "dataset_created", {"dataset_id": did, "rows": len(data.rows)})
    return _clean(doc)


async def list_datasets(user: CurrentUser, project_id: str) -> list[dict]:
    await _require_project_access(user, project_id)
    rows = await repo.db().research_datasets.find({"project_id": project_id}, {"rows": 0}).to_list(200)
    return [_clean(r) for r in rows]


# ---------- Statistical Analysis & Power ----------

async def execute_analysis(user: CurrentUser, req: AnalysisRequest) -> dict:
    await _require_project_access(user, req.project_id, write=True)
    ds = await repo.db().research_datasets.find_one({"dataset_id": req.dataset_id, "project_id": req.project_id})
    if not ds:
        raise HTTPException(404, "Dataset not found in this project")
    rows_to_analyze = list(ds.get("rows") or [])
    excluded_revoked = 0
    if rows_to_analyze and "pseudonym_id" in rows_to_analyze[0]:
        parts = await repo.db().research_participants.find({"project_id": req.project_id}).to_list(1000)
        revoked_ids = {
            pt["pseudonym_id"] for pt in parts
            if not pt.get("consent_research", False) or pt.get("status") == "withdrawn"
        }
        if revoked_ids:
            kept = [r for r in rows_to_analyze if r.get("pseudonym_id") not in revoked_ids]
            excluded_revoked = len(rows_to_analyze) - len(kept)
            rows_to_analyze = kept

    try:
        result = statistics.run_analysis(
            rows_to_analyze, req.method, req.x_column, req.y_column, req.group_column, req.alpha, req.correction
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    result["excluded_revoked_participants"] = excluded_revoked
    result["dataset_checksum_sha256"] = ds.get("dataset_checksum_sha256")
    raw_p = result.get("p_value")
    if raw_p is not None and req.correction != "none":
        prior = await repo.db().research_analyses.find({"project_id": req.project_id}).to_list(200)
        family_p = [
            float((a.get("result") or {}).get("raw_p_value", (a.get("result") or {})["p_value"]))
            for a in prior
            if (a.get("result") or {}).get("p_value") is not None
        ]
        family_p.append(float(raw_p))
        adj_list = statistics.apply_multiple_comparison_correction(family_p, req.correction)
        adj_p = adj_list[-1]
        result["raw_p_value"] = round(float(raw_p), 6)
        result["adjusted_p_value"] = adj_p
        result["multiple_comparison_family_size"] = len(family_p)
        result["significant_after_correction"] = bool(adj_p < req.alpha)
    elif raw_p is not None:
        result["raw_p_value"] = round(float(raw_p), 6)
        result["adjusted_p_value"] = None
        result["multiple_comparison_family_size"] = 1
        result["significant_after_correction"] = bool(float(raw_p) < req.alpha)
    aid = f"rana-{uuid.uuid4().hex[:10]}"
    doc = {
        "analysis_id": aid,
        "owner_id": user.id,
        "project_id": req.project_id,
        "experiment_id": req.experiment_id,
        "dataset_id": req.dataset_id,
        "dataset_version": ds.get("version", 1),
        "method": req.method,
        "parameters": req.model_dump(),
        "result": result,
        "created_at": _now_iso(),
    }
    await repo.db().research_analyses.insert_one(doc)
    await _log_activity(req.project_id, user.id, "analysis_executed", {"analysis_id": aid, "method": req.method})
    return _clean(doc)


async def list_analyses(user: CurrentUser, project_id: str) -> list[dict]:
    await _require_project_access(user, project_id)
    rows = await repo.db().research_analyses.find({"project_id": project_id}).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


# ---------- Findings, Collaborators, Reports & Assistant ----------

async def create_finding(user: CurrentUser, data: FindingCreate) -> dict:
    await _require_project_access(user, data.project_id, write=True)
    doc = {"finding_id": f"rfind-{uuid.uuid4().hex[:10]}", "owner_id": user.id, "status": "draft", **data.model_dump(), "created_at": _now_iso()}
    await repo.db().research_findings.insert_one(doc)
    return _clean(doc)


async def list_findings(user: CurrentUser, project_id: str) -> list[dict]:
    await _require_project_access(user, project_id)
    return [_clean(r) for r in await repo.db().research_findings.find({"project_id": project_id}).to_list(200)]


async def add_collaborator(user: CurrentUser, project_id: str, data: CollaboratorAdd) -> dict:
    proj = await _require_project_access(user, project_id, write=True)
    if proj["owner_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Only the project owner can manage collaborators")
    doc = {"project_id": project_id, "user_id": data.user_id, "role": data.role, "added_by": user.id, "created_at": _now_iso()}
    await repo.db().research_collaborators.insert_one(doc)
    return _clean(doc)


async def generate_report(user: CurrentUser, project_id: str) -> dict:
    proj = await _require_project_access(user, project_id)
    d = repo.db()
    hyps = await d.research_hypotheses.find({"project_id": project_id}).to_list(50)
    exps = await d.research_experiments.find({"project_id": project_id}).to_list(50)
    dss = await d.research_datasets.find({"project_id": project_id}, {"rows": 0}).to_list(50)
    anas = await d.research_analyses.find({"project_id": project_id}).to_list(50)
    finds = await d.research_findings.find({"project_id": project_id}).to_list(50)
    rid = f"rrep-{uuid.uuid4().hex[:10]}"
    ts = _now_iso()
    doc = {
        "report_id": rid,
        "owner_id": user.id,
        "project_id": project_id,
        "title": proj["title"],
        "project_status": proj["status"],
        "research_question": proj["research_question"],
        "hypotheses": [_clean(h) for h in hyps],
        "experiments": [_clean(e) for e in exps],
        "datasets": [_clean(ds) for ds in dss],
        "analyses": [_clean(a) for a in anas],
        "findings": [_clean(f) for f in finds],
        "version": 1,
        "created_at": ts,
    }
    await d.research_reports.insert_one(doc)
    return _clean(doc)


async def ask_research_assistant(user: CurrentUser, req: ResearchAssistantRequest) -> dict:
    proj = await _require_project_access(user, req.project_id)
    latest_analysis = None
    if req.analysis_id:
        latest_analysis = _clean(await repo.db().research_analyses.find_one({"analysis_id": req.analysis_id, "project_id": req.project_id}))
    res = await assistant.ask_assistant(req.prompt, {"project_title": proj["title"], "research_question": proj["research_question"], "latest_analysis": latest_analysis})
    await repo.db().research_assistant_conversations.insert_one({
        "conversation_id": f"rconv-{uuid.uuid4().hex[:10]}",
        "project_id": req.project_id,
        "user_id": user.id,
        "prompt": req.prompt,
        "response": res,
        "created_at": _now_iso(),
    })
    return res


async def revoke_participant_consent(user: CurrentUser, participant_id: str) -> dict:
    d = repo.db()
    pt = await d.research_participants.find_one({"participant_id": participant_id})
    if not pt:
        raise HTTPException(404, "Participant not found")
    await _require_project_access(user, pt["project_id"], write=True)
    ts = _now_iso()
    await d.research_participants.update_one(
        {"participant_id": participant_id},
        {
            "$set": {
                "consent_research": False,
                "consent_data_collection": False,
                "consent_video_biomechanics": False,
                "consent_ai_analysis": False,
                "status": "withdrawn",
                "consent_revoked_at": ts,
                "updated_at": ts,
            }
        },
    )
    await _log_activity(pt["project_id"], user.id, "participant_consent_revoked", {"participant_id": participant_id})
    return _clean(await d.research_participants.find_one({"participant_id": participant_id}))
