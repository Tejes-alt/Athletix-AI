"""Idempotent reconciliation of vectors indexed before ownership metadata was mandatory.

Ownership is only ever recovered from evidence: the chunk itself or its ingestion record. Anything
else is recorded as unresolved, left in place, and excluded from retrieval until an operator decides.
"""
import asyncio, logging
from datetime import datetime, timezone
from app.rag import ingestion, kb

log = logging.getLogger(__name__)
PAGE = 500


def _unresolved():
    return ingestion.records().database["vector_ownership_unresolved"]


def _classify(meta: dict, record_meta: dict) -> dict | None:
    """The ownership fields to write, or None when ownership cannot be established."""
    own, recorded = meta.get("owner_id"), record_meta.get("owner_id")
    if own and recorded and own != recorded:
        return None
    owner = own or recorded
    if owner:
        if meta.get("is_shared") is True:
            return None
        return {"owner_id": owner, "is_shared": False}
    # uploaded_by is written only by the authenticated administrator upload route.
    if meta.get("is_shared") is True or meta.get("uploaded_by") or record_meta.get("uploaded_by"):
        return {"is_shared": True}
    return None


async def reconcile(dry_run: bool = False) -> dict:
    counts = {"shared": 0, "personal": 0, "unresolved": 0}
    unresolved: dict[tuple[str, str], int] = {}
    records: dict[str, dict] = {}
    for col in await asyncio.to_thread(kb.vector_collections):
        offset = 0
        while True:
            got = await asyncio.to_thread(col.get, limit=PAGE, offset=offset, include=["metadatas"])
            if not got["ids"]:
                break
            offset += len(got["ids"])
            ids, metas = [], []
            for chunk_id, m in zip(got["ids"], got["metadatas"]):
                m = m or {}
                consistent = bool(m.get("owner_id")) != (m.get("is_shared") is True)
                if consistent and "is_shared" in m and "document_id" in m:
                    continue
                doc = m.get("doc") or chunk_id
                if doc not in records:
                    row = await ingestion.records().find_one({"_id": doc}, {"raw": 0})
                    records[doc] = (row or {}).get("meta") or {}
                fields = _classify(m, records[doc])
                if fields is None:
                    counts["unresolved"] += 1
                    unresolved[(col.name, doc)] = unresolved.get((col.name, doc), 0) + 1
                    continue
                counts["shared" if fields["is_shared"] else "personal"] += 1
                ids.append(chunk_id)
                metas.append({**m, **fields, "document_id": doc,
                              "source_type": m.get("source_type") or ("knowledge_base" if fields["is_shared"] else "personal_document")})
            if ids and not dry_run:
                await asyncio.to_thread(col.update, ids=ids, metadatas=metas)
    if not dry_run:
        table = _unresolved()
        await table.delete_many({})
        if unresolved:
            now = datetime.now(timezone.utc)
            await table.insert_many([{"_id": f"{name}:{doc}", "collection": name, "doc": doc, "chunks": n, "seen_at": now}
                                     for (name, doc), n in unresolved.items()])
            log.warning("Vector ownership unresolved for %d document(s); see docs/VECTOR_OWNERSHIP.md", len(unresolved))
    return counts


async def assign(doc: str, *, owner_id: str = "", shared: bool = False) -> int:
    """Operator remediation for one unresolved document."""
    if bool(owner_id) == shared:
        raise ValueError("Choose exactly one of owner_id or shared")
    changed = 0
    for col in await asyncio.to_thread(kb.vector_collections):
        got = await asyncio.to_thread(col.get, where={"doc": doc}, include=["metadatas"])
        if not got["ids"]:
            continue
        if any(m.get("owner_id") and m.get("owner_id") != owner_id for m in got["metadatas"]):
            raise ValueError("Document already belongs to a user")
        fields = {"is_shared": True} if shared else {"is_shared": False, "owner_id": owner_id}
        await asyncio.to_thread(col.update, ids=got["ids"], metadatas=[{**m, **fields, "document_id": doc} for m in got["metadatas"]])
        changed += len(got["ids"])
    await _unresolved().delete_many({"doc": doc})
    return changed
