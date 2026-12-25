import asyncio, hashlib, json, secrets
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from app.core import security
from app.core.config import get_settings
from app.rag import ingestion, kb
from app.repositories import auth_repository as auth_repo
from app.services.auth_service import now as auth_now


def _admin_map(s) -> dict[str, str]:
    """Return mapping of authenticated admin identity -> token."""
    out: dict[str, str] = {}
    if s.kb_admin_tokens:
        try:
            parsed = json.loads(s.kb_admin_tokens)
            if isinstance(parsed, dict):
                for name, tok in parsed.items():
                    if isinstance(name, str) and isinstance(tok, str) and name.strip() and tok:
                        out[name.strip()] = tok
        except json.JSONDecodeError:
            raise HTTPException(503, "Invalid administrator token map configuration")
    if s.kb_admin_token:
        out.setdefault(s.kb_admin_user.strip() or "admin", s.kb_admin_token)
    return out


async def admin(x_admin_token: str = Header(""), authorization: str = Header("")) -> str:
    """Authenticate an administrator via RBAC JWT session or configured service token."""
    s = get_settings()

    # 1. Check explicit X-Admin-Token header first (backward-compatible for CLI/tests)
    if x_admin_token:
        tokens = _admin_map(s)
        if not tokens:
            raise HTTPException(403, "Administrator access required")
        if s.app_env != "development" and any(len(t) < 24 for t in tokens.values()):
            raise HTTPException(503, "Administrator token configuration is insecure for non-development environments")
        for identity, expected in tokens.items():
            if secrets.compare_digest(x_admin_token.encode(), expected.encode()):
                return identity
        raise HTTPException(403, "Administrator access required")

    # 2. Check Authorization: Bearer <token> (RBAC JWT first, then service token fallback)
    if authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
        if not raw_token:
            raise HTTPException(401, "Authentication required")

        # Try RBAC JWT verification
        if raw_token.count(".") == 2:
            try:
                payload = security.decode_access_token(raw_token)
            except ValueError as e:
                raise HTTPException(401, str(e))
            try:
                d = auth_repo.db()
                session = await d.sessions.find_one({"session_id": payload["sid"], "user_id": payload["sub"]})
                if not session or session.get("revoked") or session["expires_at"] < auth_now():
                    raise HTTPException(401, "Session expired or revoked")
                user = await d.users.find_one({"_id": payload["sub"]})
            except PyMongoError:
                raise HTTPException(503, "Database unavailable")
            if not user or user.get("status") != "active":
                raise HTTPException(403, "Account is not active")
            if s.require_email_verification and not user.get("email_verified"):
                raise HTTPException(403, "Email verification required")
            if user.get("role") != "admin":
                raise HTTPException(403, "Administrator role required")
            return user["email"]

        # Fallback: Bearer <KB_ADMIN_TOKEN>
        tokens = _admin_map(s)
        if not tokens:
            raise HTTPException(403, "Administrator access required")
        if s.app_env != "development" and any(len(t) < 24 for t in tokens.values()):
            raise HTTPException(503, "Administrator token configuration is insecure for non-development environments")
        for identity, expected in tokens.items():
            if secrets.compare_digest(raw_token.encode(), expected.encode()):
                return identity
        raise HTTPException(403, "Administrator access required")

    raise HTTPException(403, "Administrator access required")


async def shared_only(request: Request):
    """Knowledge Base administration never reads or changes a user's personal document."""
    doc = request.path_params.get("doc")
    if not doc:
        return
    try:
        col = await asyncio.to_thread(kb.collection)
        personal = await asyncio.to_thread(col.get, where={"$and": [{"doc": doc}, {"is_shared": False}]}, limit=1)
    except Exception as e:
        raise HTTPException(503, ingestion.classify(e)[1])
    if personal["ids"]:
        raise HTTPException(404, "Document not found")


router = APIRouter(prefix="/api/v1/knowledge", dependencies=[Depends(admin), Depends(shared_only)])


async def safely(job):
    try:
        return await job
    except ValueError as e:
        raise HTTPException(422, ingestion.classify(e)[1])
    except PyMongoError:
        raise HTTPException(503, "Database unavailable")
    except Exception as e:
        raise HTTPException(503, ingestion.classify(e)[1])


@router.post("", status_code=202)
async def add(
    file: UploadFile = File(),
    title: str = Form(min_length=1),
    author: str = Form(min_length=1),
    url: str = Form(min_length=1),
    topic: str = Form(min_length=1),
    replaces: str = Form(""),
    sport: str = Form(""),
    source_type: str = Form(""),
    published: str = Form(""),
    doi: str = Form(""),
    admin_user: str = Depends(admin),
):
    max_bytes = get_settings().ingestion_max_file_bytes
    raw = await file.read(max_bytes + 1)
    result = await safely(
        ingestion.enqueue(
            file.filename or "",
            raw,
            dict(
                title=title,
                author=author,
                url=url,
                topic=topic,
                sport=sport,
                source_type=source_type,
                published=published,
                doi=doi,
                verified=False,
                review_status="pending",
                uploaded_by=admin_user,
                is_shared=True,
            ),
            replaces=replaces,
            content_type=file.content_type,
        )
    )
    status_code = 200 if result.get("duplicate") else 202
    return JSONResponse(result, status_code=status_code)


@router.get("/ingestions")
async def ingestions(
    q: str = Query("", max_length=200),
    status: str = Query("", max_length=40),
    sport: str = Query("", max_length=80),
    topic: str = Query("", max_length=120),
    source_type: str = Query("", max_length=80),
    author: str = Query("", max_length=120),
    limit: int | None = Query(None, ge=1, le=500),
    skip: int = Query(0, ge=0),
):
    if limit is None and not any((q, status, sport, topic, source_type, author, skip)):
        return await safely(ingestion.listing())
    return await safely(
        ingestion.query_jobs(
            q=q,
            ingestion_status=status,
            sport=sport,
            topic=topic,
            source_type=source_type,
            author=author,
            limit=limit or 50,
            skip=skip,
        )
    )


@router.get("/ingestions/{identifier}")
async def ingestion_detail(identifier: str):
    found = await safely(ingestion.get_job(identifier))
    if not found:
        raise HTTPException(404, "Ingestion job not found")
    return found


@router.post("/ingestions/{doc}/retry")
async def retry(doc: str):
    out = await safely(ingestion.retry(doc))
    if out is None:
        raise HTTPException(409, "Not eligible for retry: not failed, already running, or retry limit reached")
    return out


def _collect_docs(metadatas: list[dict]) -> list[dict]:
    docs: dict[str, dict] = {}
    for m in metadatas:
        entry = docs.setdefault(m["doc"], {**m, "chunks": 0})
        entry["chunks"] += 1
    return list(docs.values())


@router.get("")
async def listing(
    q: str = Query("", max_length=200),
    status: str = Query("", max_length=40),
    ingestion_status: str = Query("", max_length=40),
    sport: str = Query("", max_length=80),
    topic: str = Query("", max_length=120),
    source_type: str = Query("", max_length=80),
    author: str = Query("", max_length=120),
    include_jobs: bool = Query(False),
    limit: int | None = Query(None, ge=1, le=500),
    skip: int = Query(0, ge=0),
):
    if include_jobs:
        res = await safely(
            ingestion.query_jobs(
                q=q,
                ingestion_status=ingestion_status,
                review_status=status,
                sport=sport,
                topic=topic,
                source_type=source_type,
                author=author,
                limit=limit or 50,
                skip=skip,
            )
        )
        items = []
        for j in res["items"]:
            meta = j.get("meta") or {}
            uploaded = j.get("uploaded_at")
            reviewed = j.get("reviewed_at")
            items.append({
                "doc": j["id"],
                "job_id": j.get("job_id"),
                "filename": j.get("filename"),
                "title": meta.get("title") or j.get("filename") or j["id"],
                "author": meta.get("author") or "",
                "url": meta.get("url") or "",
                "topic": meta.get("topic") or "",
                "sport": meta.get("sport") or "",
                "source_type": meta.get("source_type") or "",
                "published": meta.get("published") or "",
                "doi": meta.get("doi") or "",
                "chunks": j.get("chunks", 0),
                "review_status": j.get("review_status") or meta.get("review_status") or "pending",
                "verified": bool(j.get("verified", False)),
                "reviewer": j.get("reviewer"),
                "reviewed_at": reviewed.isoformat() if hasattr(reviewed, "isoformat") else reviewed,
                "ingestion_status": j.get("status"),
                "stage": j.get("stage"),
                "progress": j.get("progress", 0),
                "total_chunks": j.get("total_chunks") or j.get("expected_chunks") or j.get("chunks", 0),
                "processed_chunks": j.get("processed_chunks", 0),
                "retries": j.get("retries", 0),
                "max_retries": j.get("max_retries", get_settings().ingestion_max_retries),
                "error_category": j.get("error_category"),
                "error_message": j.get("error_message"),
                "duration_ms": j.get("duration_ms"),
                "uploaded_at": uploaded.isoformat() if hasattr(uploaded, "isoformat") else uploaded,
                "added": (uploaded.date().isoformat() if hasattr(uploaded, "date") else str(uploaded or "")[:10]),
            })
        if limit is None:
            return items
        return {"items": items, "total": res["total"], "limit": res["limit"], "skip": res["skip"]}

    col = await asyncio.to_thread(kb.collection)
    metas = (await asyncio.to_thread(col.get, include=["metadatas"]))["metadatas"]
    all_docs = _collect_docs([m for m in metas if not m.get("owner_id")])

    term = q.strip().lower()

    def matches(d: dict) -> bool:
        if status and (d.get("review_status") or "pending") != status:
            return False
        if ingestion_status and (d.get("ingestion_status") or "") != ingestion_status:
            return False
        if sport and (d.get("sport") or "") != sport:
            return False
        if topic and (d.get("topic") or "") != topic:
            return False
        if source_type and (d.get("source_type") or "") != source_type:
            return False
        if author and (d.get("author") or "") != author:
            return False
        if term:
            hay = f"{d.get('title', '')} {d.get('author', '')} {d.get('topic', '')} {d.get('doi', '')} {d.get('filename', '')}".lower()
            if term not in hay:
                return False
        return True

    filtered = [d for d in all_docs if matches(d)]
    filtered.sort(key=lambda d: str(d.get("uploaded_at") or d.get("added") or ""), reverse=True)
    if limit is None:
        return filtered[skip:] if skip else filtered
    return {"items": filtered[skip: skip + limit], "total": len(filtered), "limit": limit, "skip": skip}


@router.get("/stats")
async def stats():
    """Real Knowledge Base statistics from ChromaDB and MongoDB ingestion queue."""
    s = get_settings()
    collection_name = "kb_" + hashlib.sha256(s.embedding_model.encode()).hexdigest()[:12]
    chroma_status = "ok"
    all_docs: list[dict] = []
    total_chunks = 0
    try:
        col = await asyncio.to_thread(kb.collection)
        got = await asyncio.to_thread(col.get, include=["metadatas"])
        shared_metas = [m for m in (got.get("metadatas") or []) if not m.get("owner_id")]
        total_chunks = len(shared_metas)
        all_docs = _collect_docs(shared_metas)
    except Exception as e:
        chroma_status = f"unavailable: {ingestion.classify(e)[1]}"

    queue = {}
    try:
        queue = await ingestion.queue_counts()
    except Exception:
        queue = {"queued": 0, "processing": 0, "completed": 0, "failed": 0, "duplicate": 0, "deleting": 0}

    by_status = {"approved": 0, "pending": 0, "rejected": 0, "superseded": 0}
    sports: set[str] = set()
    topics: set[str] = set()
    for d in all_docs:
        st = d.get("review_status") or "pending"
        by_status[st] = by_status.get(st, 0) + 1
        if d.get("sport"):
            sports.add(str(d["sport"]))
        if d.get("topic"):
            topics.add(str(d["topic"]))

    return {
        "embedding_model": s.embedding_model,
        "collection_name": collection_name,
        "chroma_status": chroma_status,
        "total_documents": len(all_docs),
        "total_chunks": total_chunks,
        "approved_documents": by_status.get("approved", 0),
        "pending_documents": by_status.get("pending", 0),
        "rejected_documents": by_status.get("rejected", 0),
        "superseded_documents": by_status.get("superseded", 0),
        "sports_count": len(sports),
        "topics_count": len(topics),
        "queue": queue,
    }


@router.get("/search")
async def semantic_search(
    q: str = Query(..., min_length=2, max_length=500),
    n_results: int = Query(6, ge=1, le=25),
    include_unverified: bool = Query(False),
):
    """Real semantic search & retrieval testing directly against ChromaDB."""
    s = get_settings()
    where = {"is_shared": True} if include_unverified else {"$and": [{"verified": True}, {"is_shared": True}]}
    try:
        col = await asyncio.to_thread(kb.collection)
        q_emb = await kb.embed([q], "query")
        r = await asyncio.to_thread(
            col.query,
            query_embeddings=q_emb,
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        raise HTTPException(503, f"Semantic search unavailable: {ingestion.classify(e)[1]}")

    ids = (r.get("ids") or [[]])[0]
    docs_text = (r.get("documents") or [[]])[0]
    metas = (r.get("metadatas") or [[]])[0]
    distances = (r.get("distances") or [[]])[0]

    results = []
    for idx, (cid, text, m, dist) in enumerate(zip(ids, docs_text, metas, distances), 1):
        d_val = float(dist)
        similarity = round(max(0.0, min(1.0, 1.0 - d_val)), 4)
        page = m.get("page") or 0
        author = m.get("author") or "Unknown"
        title = m.get("title") or m.get("doc") or "Untitled"
        url = m.get("url") or ""
        ref = f"[S{idx}] {author}, {title}" + (f", p. {page}" if page else "") + (f". {url}" if url else "")
        results.append({
            "id": f"S{idx}",
            "chunk_id": cid,
            "doc": m.get("doc", ""),
            "title": title,
            "author": author,
            "topic": m.get("topic", ""),
            "sport": m.get("sport", ""),
            "source_type": m.get("source_type", ""),
            "published": m.get("published", ""),
            "doi": m.get("doi", ""),
            "url": url,
            "page": page,
            "verified": bool(m.get("verified", False)),
            "review_status": m.get("review_status", "pending"),
            "distance": round(d_val, 4),
            "similarity": similarity,
            "within_coach_threshold": d_val <= s.retrieval_max_distance,
            "text": text,
            "reference": ref,
        })

    return {
        "query": q,
        "embedding_model": s.embedding_model,
        "max_distance_threshold": s.retrieval_max_distance,
        "include_unverified": include_unverified,
        "count": len(results),
        "results": results,
    }


@router.get("/{doc}/chunks")
async def document_chunks(
    doc: str,
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
):
    """Preview real extracted and indexed chunks stored in ChromaDB for a document."""
    col = await asyncio.to_thread(kb.collection)
    got = await asyncio.to_thread(col.get, where={"doc": doc}, include=["documents", "metadatas"])
    ids = got.get("ids") or []
    if not ids:
        raise HTTPException(404, "No indexed chunks found for this document")
    docs_text = got.get("documents") or []
    metas = got.get("metadatas") or []

    def _chunk_index(cid: str) -> int:
        try:
            return int(cid.rsplit(":", 1)[-1])
        except ValueError:
            return 0

    rows = [
        {
            "chunk_id": cid,
            "index": _chunk_index(cid),
            "page": m.get("page") or 0,
            "text": text,
            "verified": bool(m.get("verified", False)),
            "review_status": m.get("review_status", "pending"),
            "char_count": len(text or ""),
        }
        for cid, text, m in zip(ids, docs_text, metas)
    ]
    rows.sort(key=lambda r: (r["index"], r["page"]))
    return {
        "doc": doc,
        "total": len(rows),
        "limit": limit,
        "skip": skip,
        "items": rows[skip: skip + limit],
    }


@router.post("/{doc}/reprocess")
async def reprocess_document(doc: str, admin_user: str = Depends(admin)):
    """Re-queue an existing document for full text extraction, chunking, embedding, and indexing."""
    rec = await safely(ingestion.records().find_one({"_id": doc}))
    if not rec:
        raise HTTPException(404, "No ingestion record found for this document; re-upload the file to index it")
    if rec.get("status") in ("queued", "processing"):
        raise HTTPException(409, "Document is already queued or processing")
    if not rec.get("raw"):
        raise HTTPException(409, "Original file bytes are no longer stored; please re-upload the source document")
    try:
        col = await asyncio.to_thread(kb.collection)
        await asyncio.to_thread(col.delete, where={"doc": doc})
    except Exception:
        pass  # worker will upsert cleanly
    ts = ingestion.now()
    await safely(
        ingestion.records().update_one(
            {"_id": doc},
            {
                "$set": {
                    "status": "queued",
                    "stage": "queued",
                    "progress": 0,
                    "chunks": 0,
                    "processed_chunks": 0,
                    "verified": False,
                    "review_status": "pending",
                    "reviewer": None,
                    "reviewed_at": None,
                    "error_category": None,
                    "error_message": None,
                    "worker_id": None,
                    "lease_token": None,
                    "lease_expires_at": None,
                    "next_retry_at": None,
                    "reprocessed_by": admin_user,
                    "updated_at": ts,
                }
            },
        )
    )
    ingestion.notify_new_job()
    return {"doc": doc, "job_id": rec.get("job_id"), "status": "queued", "requested_by": admin_user}


@router.get("/{doc}")
async def detail(doc: str):
    col = await asyncio.to_thread(kb.collection)
    got = await asyncio.to_thread(col.get, where={"doc": doc}, include=["metadatas"])
    if not got["ids"]:
        rec = await safely(ingestion.get_job(doc))
        if not rec:
            raise HTTPException(404, "Document not found")
        meta = rec.get("meta") or {}
        uploaded = rec.get("uploaded_at")
        return {
            **meta,
            "doc": rec["id"],
            "job_id": rec.get("job_id"),
            "filename": rec.get("filename"),
            "ingestion_status": rec.get("status"),
            "stage": rec.get("stage"),
            "progress": rec.get("progress", 0),
            "chunks": rec.get("chunks", 0),
            "review_status": rec.get("review_status") or "pending",
            "uploaded_at": uploaded.isoformat() if hasattr(uploaded, "isoformat") else uploaded,
            "versions": [],
        }
    base = {**got["metadatas"][0], "chunks": len(got["ids"])}
    versions = []
    seen = set()
    for _, m in await asyncio.to_thread(kb.family, col, kb.root_of(base)):
        if m["doc"] not in seen:
            seen.add(m["doc"])
            versions.append({"doc": m["doc"], "version": m.get("version", 1), "review_status": m.get("review_status", "pending")})
    versions.sort(key=lambda v: v["version"], reverse=True)
    base["versions"] = versions
    return base


class MetadataUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    author: str | None = Field(None, min_length=1, max_length=300)
    url: str | None = Field(None, min_length=1, max_length=500)
    topic: str | None = Field(None, min_length=1, max_length=300)
    sport: str | None = Field(None, max_length=120)
    source_type: str | None = Field(None, max_length=120)
    published: str | None = Field(None, max_length=120)
    doi: str | None = Field(None, max_length=200)


@router.patch("/{doc}")
async def update_metadata(doc: str, body: MetadataUpdate):
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(422, "No metadata fields provided")
    col = await asyncio.to_thread(kb.collection)
    got = await asyncio.to_thread(col.get, where={"doc": doc}, include=["metadatas"])
    if not got["ids"]:
        raise HTTPException(404, "Document not found")
    merged = {**got["metadatas"][0], **updates}
    try:
        validated = kb.validate_metadata(merged)
    except ValueError as e:
        raise HTTPException(422, str(e))
    new_metas = [{**m, **{k: validated[k] for k in updates}} for m in got["metadatas"]]
    await asyncio.to_thread(col.update, ids=got["ids"], metadatas=new_metas)
    await safely(ingestion.sync_metadata(doc, {k: validated[k] for k in updates}))
    return {**new_metas[0], "chunks": len(got["ids"])}


@router.delete("/{doc}", status_code=204)
async def remove(doc: str, admin_user: str = Depends(admin)):
    state, rec = await safely(ingestion.begin_delete(doc))
    if state == "processing":
        raise HTTPException(409, "Document is still processing")
    if state == "already_deleting":
        # Idempotent: another deletion request already owns cleanup of this document
        return
    delete_token = rec.get("delete_token") if rec else None
    previous_status = rec.get("previous_status") if rec else None
    try:
        col = await asyncio.to_thread(kb.collection)
        await asyncio.to_thread(kb.review, col, doc, False, f"deleted:{admin_user}")  # restores superseded version
        await asyncio.to_thread(col.delete, where={"doc": doc})
        if state == "deleting":
            await safely(ingestion.finish_delete(doc, delete_token))
    except Exception:
        if state == "deleting" and delete_token and previous_status:
            await ingestion.rollback_delete(doc, delete_token, previous_status)
        raise


class Review(BaseModel):
    approve: bool
    reviewer: str | None = Field(None, max_length=100)  # Ignored: authenticated admin identity is authoritative


@router.patch("/{doc}/review")
async def review(doc: str, body: Review, admin_user: str = Depends(admin)):
    col = await asyncio.to_thread(kb.collection)
    if body.approve:
        rec = await safely(ingestion.records().find_one({"_id": doc}, {"raw": 0}))
        if not rec:
            raise HTTPException(409, "Legacy document has no completed ingestion record; re-ingest before approval")
        if rec.get("status") != "completed":
            raise HTTPException(409, "Ingestion has not completed")
        got = await asyncio.to_thread(col.get, where={"doc": doc}, include=["metadatas"])
        if not got["ids"]:
            raise HTTPException(409, "Document has no verified indexed chunks")
        try:
            kb.validate_metadata(got["metadatas"][0])
        except ValueError as e:
            raise HTTPException(422, f"Document metadata invalid for approval: {e}")
    if not await asyncio.to_thread(kb.review, col, doc, body.approve, admin_user):
        raise HTTPException(404, "Document not found")
    await safely(ingestion.sync_review(doc, body.approve, admin_user))
    return dict(doc=doc, approved=body.approve, reviewer=admin_user)
