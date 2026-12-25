"""Production sign-off verification tests for health readiness, TLS/Nginx config,
least-privilege MongoDB config, and encrypted backup/restore integrity."""
import hashlib
import os
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client():
    return TestClient(app)


def test_health_live_returns_200(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert "version" in body


@pytest.mark.parametrize(
    "mongo,chroma,ollama_ready,expected_code",
    [
        (True, True, True, 200),
        (False, True, True, 503),
        (True, False, True, 503),
        (True, True, False, 503),
    ],
)
def test_health_ready_enforces_all_dependencies(client, mongo, chroma, ollama_ready, expected_code):
    ollama = {
        "status": "healthy" if ollama_ready else "unavailable",
        "embedding_model_ready": ollama_ready,
    }
    fake_worker = type(
        "W",
        (),
        {"status": lambda self: {"status": "healthy", "initialized": True, "ready": True}},
    )()
    with (
        patch("app.main.mongo_ok", new=AsyncMock(return_value=mongo)),
        patch("app.main.chroma_ok", new=AsyncMock(return_value=chroma)),
        patch("app.main.ollama_embedding_status", new=AsyncMock(return_value=ollama)),
        patch("app.main.get_worker", return_value=fake_worker),
    ):
        r = client.get("/health/ready")
    assert r.status_code == expected_code
    body = r.json()
    assert body["status"] == ("healthy" if expected_code == 200 else "unavailable")
    assert body["services"] == {"mongodb": mongo, "chromadb": chroma}


def test_mongo_ok_pings_app_database_not_admin():
    import asyncio
    from app.database import connections

    called_dbs = []

    class FakeDB:
        async def command(self, cmd):
            called_dbs.append(cmd)
            return {"ok": 1}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __getitem__(self, name):
            called_dbs.append(f"db:{name}")
            return FakeDB()

        @property
        def admin(self):
            raise AssertionError("mongo_ok() must not require admin database access")

        async def close(self):
            pass

    with patch("app.database.connections.AsyncMongoClient", FakeClient):
        assert asyncio.run(connections.mongo_ok()) is True
    assert any(x.startswith("db:") for x in called_dbs)
    assert "ping" in called_dbs


def test_production_nginx_tls_and_health_proxy_config():
    cfg = (REPO_ROOT / "frontend" / "nginx.prod.conf").read_text()
    assert "listen 443 ssl http2;" in cfg
    assert "ssl_certificate     /etc/nginx/certs/fullchain.pem;" in cfg
    assert "ssl_certificate_key /etc/nginx/certs/privkey.pem;" in cfg
    assert "return 301 https://$host$request_uri;" in cfg
    assert "/.well-known/acme-challenge/" in cfg
    assert "proxy_set_header X-Forwarded-Proto $scheme;" in cfg
    assert "location /api/" in cfg
    assert "location = /health" in cfg
    assert "location /health/" in cfg


def test_production_compose_separates_mongo_root_and_app_users():
    compose = (REPO_ROOT / "docker-compose.prod.yml").read_text()
    assert "MONGO_ROOT_USER" in compose
    assert "MONGO_ROOT_PASSWORD" in compose
    assert "MONGO_APP_USER" in compose
    assert "MONGO_APP_PASSWORD" in compose
    assert "init-app-user.js:/docker-entrypoint-initdb.d/01-init-app-user.js:ro" in compose
    assert "nginx.prod.conf:/etc/nginx/conf.d/default.conf:ro" in compose
    assert "/etc/nginx/certs:ro" in compose
    assert 'authSource=${MONGO_DB:-athletix}' in compose


def test_backup_encryption_checksum_and_tamper_detection(tmp_path):
    env = os.environ.copy()
    env["BACKUP_ENCRYPTION_KEY"] = "test-passphrase-at-least-32-chars-long"
    plain = tmp_path / "sample.bin"
    enc = tmp_path / "sample.bin.enc"
    dec = tmp_path / "sample.dec"
    payload = b"athletix-backup-roundtrip-probe-v1\n" * 64
    plain.write_bytes(payload)

    subprocess.run(
        [
            "openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
            "-salt", "-pass", "env:BACKUP_ENCRYPTION_KEY",
            "-in", str(plain), "-out", str(enc),
        ],
        check=True,
        env=env,
    )
    digest = hashlib.sha256(enc.read_bytes()).hexdigest()
    checksum = tmp_path / "checksums_test.sha256"
    checksum.write_text(f"{digest}  {enc.name}\n")

    # Checksum passes on intact archive
    subprocess.run(["sha256sum", "-c", checksum.name], check=True, cwd=tmp_path)

    # Decrypt roundtrip matches original bytes
    subprocess.run(
        [
            "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
            "-pass", "env:BACKUP_ENCRYPTION_KEY",
            "-in", str(enc), "-out", str(dec),
        ],
        check=True,
        env=env,
    )
    assert dec.read_bytes() == payload

    # Checksum fails when archive is tampered with
    data = bytearray(enc.read_bytes())
    data[0] ^= 0xFF
    enc.write_bytes(bytes(data))
    res = subprocess.run(["sha256sum", "-c", checksum.name], cwd=tmp_path, capture_output=True)
    assert res.returncode != 0


def test_backup_and_restore_scripts_dry_run(tmp_path):
    env = os.environ.copy()
    env.update(
        {
            "BACKUP_ENCRYPTION_KEY": "test-passphrase-at-least-32-chars-long",
            "MONGO_ROOT_USER": "root_test",
            "MONGO_ROOT_PASSWORD": "root_password_test",
            "BACKUP_SKIP_OFFSITE": "1",
        }
    )
    r_bkp = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "backup.sh"), "--dry-run"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert r_bkp.returncode == 0, r_bkp.stderr
    assert "[DRY-RUN]" in r_bkp.stdout

    # Build minimal fake backup dir to verify restore.sh checksum gate + dry-run
    bdir = tmp_path / "20261225T000000Z"
    bdir.mkdir()
    lines = []
    for name in (
        "mongo_20261225T000000Z.archive.gz.enc",
        "chroma_20261225T000000Z.tar.gz.enc",
        "videos_20261225T000000Z.tar.gz.enc",
        "exports_20261225T000000Z.tar.gz.enc",
    ):
        fp = bdir / name
        fp.write_bytes(b"encrypted-placeholder")
        lines.append(f"{hashlib.sha256(fp.read_bytes()).hexdigest()}  {name}")
    (bdir / "checksums_20261225T000000Z.sha256").write_text("\n".join(lines) + "\n")

    r_rst = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "restore.sh"), "--backup-dir", str(bdir), "--dry-run"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert r_rst.returncode == 0, r_rst.stderr
    assert "isolated=1" in r_rst.stdout
