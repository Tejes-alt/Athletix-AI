import asyncio, secrets
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from app.core.config import get_settings
from app.rag import kb

def admin(x_admin_token: str = Header("")):
    token = get_settings().kb_admin_token
    if not token or not secrets.compare_digest(x_admin_token.encode(), token.encode()):
        raise HTTPException(403, "Administrator access required")

router = APIRouter(prefix="/api/v1/knowledge", dependencies=[Depends(admin)])

@router.post("")
async def add(file: UploadFile = File(), title: str = Form(min_length=1), author: str = Form(min_length=1),
              url: str = Form(min_length=1), topic: str = Form(min_length=1), replaces: str = Form(""),
              sport: str = Form(""), source_type: str = Form(""), published: str = Form(""), doi: str = Form("")):
    raw = await file.read(kb.MAX_BYTES + 1)
    try: return await kb.ingest(file.filename or "", raw, dict(title=title, author=author, url=url, topic=topic, sport=sport, source_type=source_type, published=published, doi=doi, verified=False, review_status="pending"), replaces=replaces)
    except ValueError as e: raise HTTPException(422, str(e))

@router.get("")
async def listing():
    col = await asyncio.to_thread(kb.collection)
    docs = {}
    for m in (await asyncio.to_thread(col.get, include=["metadatas"]))["metadatas"]:
        docs.setdefault(m["doc"], {**m, "chunks": 0})["chunks"] += 1
    return list(docs.values())

@router.delete("/{doc}", status_code=204)
async def remove(doc: str):
    col = await asyncio.to_thread(kb.collection)
    await asyncio.to_thread(col.delete, where={"doc": doc})

class Review(BaseModel):
    approve: bool
    reviewer: str = Field(min_length=1, max_length=100)  # self-declared: there is no login yet

@router.patch("/{doc}/review")
async def review(doc: str, body: Review):
    col = await asyncio.to_thread(kb.collection)
    if not await asyncio.to_thread(kb.review, col, doc, body.approve, body.reviewer):
        raise HTTPException(404, "Document not found")
    return dict(doc=doc, approved=body.approve)
