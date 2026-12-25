"""Real filesystem & real embedded ChromaDB integration tests for personal file and user-vector deletion."""
import chromadb
from pathlib import Path
from app.rag import kb
from app.services.deletion_worker import _safe_unlink_within_root


def test_safe_unlink_blocks_path_traversal_and_preserves_other_files(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("do not delete", encoding="utf-8")

    owned = root / "user-a-export.json"
    owned.write_text("{}", encoding="utf-8")
    other = root / "user-b-export.json"
    other.write_text("{}", encoding="utf-8")

    # Path traversal MUST be blocked
    assert _safe_unlink_within_root(str(outside), root) is False
    assert _safe_unlink_within_root(str(root / ".." / "outside-secret.txt"), root) is False
    assert outside.exists()

    # Owned file deleted; other user's file untouched; missing file is idempotent
    assert _safe_unlink_within_root(str(owned), root) is True
    assert not owned.exists()
    assert other.exists()
    assert _safe_unlink_within_root(str(owned), root) is False


def test_real_chromadb_user_vector_deletion_preserves_other_users_and_shared_kb(tmp_path):
    col = kb.collection(chromadb.PersistentClient(str(tmp_path / "chroma")))
    col.add(
        ids=["a:0", "a:1", "b:0", "shared:0"],
        embeddings=[[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.5, 0.5]],
        documents=["User A doc 1", "User A doc 2", "User B doc", "Shared KB doc"],
        metadatas=[
            {"owner_id": "user-a", "doc": "da", "verified": True},
            {"owner_id": "user-a", "doc": "da", "verified": True},
            {"owner_id": "user-b", "doc": "db", "verified": True},
            {"doc": "shared", "verified": True, "review_status": "approved"},
        ],
    )

    # Delete ONLY User A's vectors
    deleted = kb.delete_user_vectors("user-a", col=col)
    assert deleted == 2

    # User A's vectors are gone; User B's and shared KB vectors remain completely intact!
    assert col.get(where={"owner_id": "user-a"})["ids"] == []
    assert col.get(where={"owner_id": "user-b"})["ids"] == ["b:0"]
    assert col.get(where={"doc": "shared"})["ids"] == ["shared:0"]

    # Repeated deletion is idempotent
    assert kb.delete_user_vectors("user-a", col=col) == 0
