"""
Phase 1 Security, Startup, Ownership, WebSocket, and Extractor Regression Tests.
Uses FastAPI TestClient/WebSocketTestSession and isolated fake async DB sessions
for HTTP/RBAC/WS contract verification when live PostgreSQL is unavailable.
"""
from __future__ import annotations

import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import fitz
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents import orchestrator as orch_module
from app.core.config import Settings, settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, create_refresh_token
from app.core.seed import seed_demo_accounts
from app.main import app
from app.ml.extractor import ExtractionError, extract_text_from_file


@pytest.fixture(autouse=True)
def _fast_offline_lifespan():
    with patch(
        "app.main.check_database_readiness",
        new=AsyncMock(return_value=(False, "PostgreSQL server unreachable")),
    ):
        yield


class _FakeResult:
    def __init__(self, scalar=None, rows=None):
        self._scalar = scalar
        self._rows = rows or []

    def scalar_one_or_none(self):
        return self._scalar

    def scalars(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else self._scalar

    def all(self):
        return list(self._rows)


class _FakeAsyncSession:
    def __init__(self, scalar=None):
        self._scalar = scalar

    async def execute(self, *args, **kwargs):
        return _FakeResult(scalar=self._scalar)

    def add(self, obj):
        return None

    async def flush(self):
        return None

    async def commit(self):
        return None

    async def rollback(self):
        return None


def _make_user(role: str = "candidate", user_id: str = "user-1", tenant_id: str = "tenant-1"):
    return SimpleNamespace(
        id=user_id,
        tenant_id=tenant_id,
        email=f"{user_id}@example.com",
        role=role,
        is_active=True,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def _override_db(fake_session=None):
    session = fake_session or _FakeAsyncSession()

    async def _gen():
        yield session

    app.dependency_overrides[get_db] = _gen
    return session


# ---------------------------------------------------------------------------
# Task A & Task I: Config validation, bounded readiness & opt-in demo seeding
# ---------------------------------------------------------------------------
def test_sqlite_prohibited_and_production_fails_closed():
    with pytest.raises(ValidationError):
        Settings(ENVIRONMENT="development", DATABASE_URL="sqlite:///./forbidden.db", _env_file=None)

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://skillora_app:realpass123@localhost:5432/skillora_v5",
            SECRET_KEY="",
            JWT_SECRET="",
            PII_ENCRYPTION_KEY="",
            BLIND_INDEX_KEY="",
            API_KEY_SALT="",
            _env_file=None,
        )


def test_bounded_lifespan_and_readiness_without_live_postgres():
    started = time.monotonic()
    down = AsyncMock(return_value=(False, "PostgreSQL server unreachable"))
    with (
        patch("app.main.check_database_readiness", new=down),
        patch("app.api.v1.health.check_database_readiness", new=down),
    ):
        with TestClient(app) as client:
            elapsed = time.monotonic() - started
            assert elapsed < 5.0
            assert app.state.db_ready is False
            live = client.get("/health/live")
            assert live.status_code == 200
            ready = client.get("/health/ready")
            assert ready.status_code == 503
            assert "password" not in ready.text.lower()
            metrics = client.get("/metrics")
            assert metrics.status_code == 200
            assert "skillora_healthy 0" in metrics.text


def test_seed_demo_is_strictly_opt_in():
    assert settings.SEED_DEMO_DATA is False
    assert settings.SEED_DEMO_ADMIN is False
    with patch("app.core.database.SyncSessionLocal") as mock_session:
        seed_demo_accounts()
        mock_session.assert_not_called()


# ---------------------------------------------------------------------------
# Task B: Authentication bypasses removed
# ---------------------------------------------------------------------------
def test_demo_cookie_and_unauthenticated_fallback_removed():
    _override_db()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            for path in ("/api/v1/auth/me", "/api/v1/dashboard", "/api/v1/gaps", "/api/v1/recommendations", "/api/v1/roadmaps"):
                resp = client.get(path, cookies={"skillora-demo": "candidate"})
                assert resp.status_code == 401, f"{path} returned {resp.status_code} with skillora-demo cookie"
    finally:
        app.dependency_overrides.clear()


def test_self_registration_rejects_privileged_roles_and_refresh_rejects_access_token():
    _override_db()
    try:
        with TestClient(app) as client:
            for privileged_role in ("admin", "recruiter", "superuser"):
                resp = client.post(
                    "/api/v1/auth/register",
                    json={"email": "new@example.com", "password": "StrongPassword123!", "role": privileged_role},
                )
                assert resp.status_code == 403

            access_tok = create_access_token({"sub": "u-1", "tenant_id": "t-1", "role": "candidate"})
            ref_tok = create_refresh_token({"sub": "u-1", "tenant_id": "t-1", "family_id": "fam-1"})

            # Refresh token must not authenticate access endpoints
            me_with_refresh = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ref_tok}"})
            assert me_with_refresh.status_code == 401

            # Access token must not work on /auth/refresh
            ref_with_access = client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {access_tok}"})
            assert ref_with_access.status_code == 401

            # OAuth & unverified password reset stubs disabled with 501
            assert client.get("/api/v1/auth/oauth/google/login", follow_redirects=False).status_code == 501
            assert client.post("/api/v1/auth/password-reset/request", json={"email": "a@example.com"}).status_code == 501
            assert client.post("/api/v1/auth/password-reset/confirm", json={"token": "x", "new_password": "Password123!"}).status_code == 501
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Task C: Admin & sensitive route protection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/admin/health/ready"),
        ("GET", "/api/v1/admin/agents/runs"),
        ("GET", "/api/v1/admin/audit"),
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/tenants"),
        ("GET", "/api/v1/admin/outcomes/analytics"),
        ("GET", "/api/v1/outcomes/admin/analytics"),
    ],
)
def test_admin_endpoints_reject_unauth_and_non_admin(method, path):
    _override_db()
    try:
        with TestClient(app) as client:
            assert client.request(method, path).status_code == 401
            for non_admin in ("candidate", "recruiter"):
                app.dependency_overrides[get_current_user] = lambda r=non_admin: _make_user(role=r)
                assert client.request(method, path).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_single_delete_job_route_and_public_job_restricted():
    delete_routes = [
        r for r in app.routes
        if getattr(r, "path", "") == "/api/v1/jobs/{job_id}" and "DELETE" in getattr(r, "methods", set())
    ]
    assert len(delete_routes) == 1

    _override_db()
    app.dependency_overrides[get_current_user] = lambda: _make_user(role="candidate")
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/jobs/paste",
                json={"title": "Test Role", "company": "TestCo", "description": "Python FastAPI engineer role details", "is_public": True},
            )
            assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Task D: WebSocket single-use ticket authentication & run ownership
# ---------------------------------------------------------------------------
def test_websocket_ticket_ownership_and_single_use():
    run_id = "run-owner-check-1"
    orch_module.orchestrator.register_run(run_id, user_id="owner-user", tenant_id="owner-tenant")
    _override_db()
    try:
        with TestClient(app) as client:
            # Unauthenticated ticket denied
            assert client.post(f"/api/v1/agents/{run_id}/ws-ticket").status_code == 401

            # Different user denied (404)
            app.dependency_overrides[get_current_user] = lambda: _make_user("candidate", "other-user", "other-tenant")
            assert client.post(f"/api/v1/agents/{run_id}/ws-ticket").status_code == 404
            assert client.get(f"/api/v1/agents/status/{run_id}").status_code == 404

            # Owner receives ticket
            app.dependency_overrides[get_current_user] = lambda: _make_user("candidate", "owner-user", "owner-tenant")
            ticket_resp = client.post(f"/api/v1/agents/{run_id}/ws-ticket")
            assert ticket_resp.status_code == 200
            ticket = ticket_resp.json()["data"]["ticket"]
            assert len(ticket) > 20

            # WebSocket rejects missing token, raw access JWT, or cross-run ticket
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(f"/ws/agents/{run_id}"):
                    pass

            access_jwt = create_access_token({"sub": "owner-user", "tenant_id": "owner-tenant", "role": "candidate"})
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(f"/ws/agents/{run_id}?token={access_jwt}"):
                    pass

            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(f"/ws/agents/different-run?ticket={ticket}"):
                    pass

            # Valid single-use ticket connects cleanly and replays are rejected
            with client.websocket_connect(f"/ws/agents/{run_id}?ticket={ticket}") as ws:
                msg = ws.receive_json()
                assert msg["type"] == "connected"
                assert msg["run_id"] == run_id

            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(f"/ws/agents/{run_id}?ticket={ticket}"):
                    pass
    finally:
        app.dependency_overrides.clear()
        orch_module.orchestrator._run_owners.pop(run_id, None)


# ---------------------------------------------------------------------------
# Task G: Extractor explicit errors (no fake demo fallback on bad/scanned input)
# ---------------------------------------------------------------------------
def test_extractor_raises_actionable_errors_without_fake_fallback():
    with pytest.raises(ExtractionError, match="Unsupported resume file format"):
        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as tf:
            tmp_path = tf.name
        try:
            extract_text_from_file(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    # Scanned/blank PDF with pytesseract unavailable raises explicit OCR ExtractionError
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as pdf_tf:
        pdf_path = pdf_tf.name
    try:
        doc = fitz.open()
        doc.new_page()
        doc.save(pdf_path)
        doc.close()

        with patch.dict(sys.modules, {"pytesseract": None}):
            with pytest.raises(ExtractionError, match="OCR"):
                extract_text_from_file(pdf_path)
    finally:
        Path(pdf_path).unlink(missing_ok=True)

    # Upload endpoint rejects empty submission with 422 rather than injecting fake resume text
    _override_db()
    app.dependency_overrides[get_current_user] = lambda: _make_user()
    try:
        with TestClient(app) as client:
            resp = client.post("/api/v1/resumes/upload", data={"raw_text": "   "})
            assert resp.status_code == 422
    finally:
        app.dependency_overrides.clear()
