from __future__ import annotations

import shutil
import base64
import json
import threading
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException, Request

from app.auth import COOKIE_NAME
from app.config import Settings
from app.main import create_app
from app.models import Credentials
from app import mcp as mcp_module


def signed_in(settings: Settings) -> TestClient:
    app = create_app(settings)
    client = TestClient(app)
    session_id = app.state.sessions.create(Credentials(username="fiona", password="private-test-secret"))
    client.cookies.set(COOKIE_NAME, session_id)
    return client


@pytest.mark.parametrize("path", ["connection", "run", "compare"])
def test_mcp_rejects_anonymous_requests(client: TestClient, path: str) -> None:
    response = client.post(f"/api/mcp/{path}", json={"tool": "version", "arguments": {}})
    assert response.status_code == 401


@pytest.mark.parametrize("tool", ["documents_upload", "clean", "config_list", "init"])
def test_mcp_rejects_upstream_tools_outside_studio_allowlist(settings: Settings, tool: str) -> None:
    response = signed_in(settings).post("/api/mcp/run", json={"tool": tool, "arguments": {}})
    assert response.status_code == 422


@pytest.mark.parametrize("arguments", [{"url": "http://attacker.test"}, {"password": "secret"}, {"dir": "/tmp"}])
def test_mcp_rejects_connection_overrides(settings: Settings, arguments: dict) -> None:
    response = signed_in(settings).post("/api/mcp/run", json={"tool": "version", "arguments": arguments})
    assert response.status_code == 422


@pytest.mark.parametrize("limit", [0, 51, -1, True])
def test_mcp_rejects_unbounded_query_limits(settings: Settings, limit: int) -> None:
    response = signed_in(settings).post(
        "/api/mcp/run", json={"tool": "query", "arguments": {"query": "SELECT * FROM SysFile", "limit": limit}}
    )
    assert response.status_code == 422


def test_mcp_compare_requires_demo_admin(settings: Settings) -> None:
    response = signed_in(settings).post(
        "/api/mcp/compare", json={"tool": "version", "arguments": {}, "personas": ["fiona", "erin"]}
    )
    assert response.status_code == 403


def test_mcp_missing_document_identifier_is_a_validation_error(settings: Settings) -> None:
    response = signed_in(settings).post("/api/mcp/run", json={"tool": "documents_get", "arguments": {}})
    assert response.status_code == 422


@pytest.mark.parametrize("password", ['quoted"secret', 'back\\secret', '\u00e9-secret'])
def test_mcp_redacts_decoded_content_and_trace_arguments(password: str) -> None:
    credentials = Credentials(username="reader", password=password)
    payload = {"data": {"nested": [password]}, "text": f"prefix {password}", "arguments": {"query": f"SELECT '{password}'"}}
    result = mcp_module.redact(payload, credentials)
    assert result["data"]["nested"] == ["[redacted]"]
    assert result["text"] == "prefix [redacted]"
    assert result["arguments"]["query"] == "SELECT '[redacted]'"


async def test_logout_cancels_captured_mcp_work(settings: Settings) -> None:
    app = create_app(settings)
    identifier = app.state.sessions.create(Credentials(username="reader", password="test-secret"))
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def operation() -> None:
        started.set()
        try:
            await asyncio.Future()
        finally:
            stopped.set()

    request = Request({"type": "http", "method": "POST", "path": "/api/mcp/run", "app": app, "headers": [(b"cookie", f"{COOKIE_NAME}={identifier}".encode())]}, receive)
    running = asyncio.create_task(mcp_module.while_connected(request, operation()))
    await started.wait()
    app.state.sessions.delete(identifier)
    with pytest.raises(HTTPException) as error:
        await asyncio.wait_for(running, 0.5)
    assert error.value.status_code == 401
    assert stopped.is_set()


def test_mcp_missing_executable_returns_safe_unavailable(settings: Settings) -> None:
    unavailable = settings.model_copy(update={"mcp_command": "/missing/openarch"})
    response = signed_in(unavailable).post("/api/mcp/run", json={"tool": "version", "arguments": {}})
    assert response.status_code == 503
    assert "private-test-secret" not in response.text
    assert "/missing/openarch" not in response.text


@pytest.mark.skipif(shutil.which("openarch") is None, reason="upstream CLI not installed")
def test_mcp_executes_real_version_tool_as_captured_user(settings: Settings) -> None:
    client = signed_in(settings)
    response = client.post("/api/mcp/run", json={"tool": "version", "arguments": {}})
    assert response.status_code == 200
    result = response.json()
    assert result["caller"] == "fiona"
    assert result["tool"] == "version"
    assert result["data"]["version"] == "0.15.0"
    assert result["outcome"] == "success"
    assert "private-test-secret" not in response.text


@pytest.mark.skipif(shutil.which("openarch") is None, reason="upstream CLI not installed")
def test_real_mcp_compare_keeps_persona_credentials_separate_and_observes_revoke(settings: Settings) -> None:
    permitted = {"fiona"}
    large_reply = False
    observed: list[str] = []
    document_id = "11111111-1111-1111-1111-111111111111"

    class Backend(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            authorization = self.headers.get("Authorization", "").removeprefix("Basic ")
            username = base64.b64decode(authorization).decode().split(":", 1)[0]
            observed.append(username)
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            assert payload["limit"] == 5
            documents = [{"sys_id": document_id, "sys_title": "Comicverse fixture"}] if username in permitted else []
            if documents and large_reply:
                documents[0]["content"] = "X" * 20000
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"documents": documents, "count": len(documents)}).encode())

        def log_message(self, *_args) -> None:
            pass

    backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
    thread = threading.Thread(target=backend.serve_forever, daemon=True)
    thread.start()
    try:
        demo_file = str(Path(__file__).resolve().parents[2] / "demo" / "openarch-users.yml")
        demo_settings = settings.model_copy(update={
            "openarch_url": f"http://127.0.0.1:{backend.server_port}",
            "demo_mode": True, "demo_users_file": demo_file,
        })
        app = create_app(demo_settings)
        client = TestClient(app)
        client.cookies.set(COOKIE_NAME, app.state.sessions.create(Credentials(username="admin", password="password")))
        request = {"tool": "query", "arguments": {"query": "SELECT * FROM SysFile"}, "personas": ["fiona", "erin"]}
        first = client.post("/api/mcp/compare", json=request)
        assert first.status_code == 200
        assert first.json()["onlyLeft"] == [document_id]
        assert first.json()["results"][1]["documentIds"] == []
        assert set(observed) == {"fiona", "erin"}
        permitted.clear()
        revoked = client.post("/api/mcp/compare", json=request)
        assert revoked.json()["onlyLeft"] == []
        assert all(result["documentIds"] == [] for result in revoked.json()["results"])
        permitted.add("fiona")
        large_reply = True
        partial = client.post("/api/mcp/compare", json=request)
        assert partial.json()["complete"] is False
        assert partial.json()["results"][0]["outcome"] == "partial"
    finally:
        backend.shutdown()
        backend.server_close()
        thread.join()