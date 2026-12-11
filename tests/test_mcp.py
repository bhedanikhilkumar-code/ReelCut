"""MCP server: protocol handshake, tool list and tool calls against the API."""
import json

import pytest
from fastapi.testclient import TestClient

from app import mcp_server
from app.core.config import settings


@pytest.fixture()
def api(tmp_path, monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    client = TestClient(app)
    return client, mcp_server.Api("http://testserver", client=client)


def rpc(api, method, params=None, mid=1):
    return mcp_server.handle({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}, api)


def test_handshake_and_tools(api):
    _, a = api
    assert rpc(a, "initialize")["result"]["serverInfo"]["name"] == "reelcut"
    names = {t["name"] for t in rpc(a, "tools/list")["result"]["tools"]}
    assert {"make_clips", "schedule_post", "job_status"} <= names
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, a) is None
    assert rpc(a, "nope")["error"]["code"] == -32601


def test_tool_calls(api, monkeypatch):
    from app import pipeline

    monkeypatch.setattr(pipeline, "run", lambda job: job)
    _, a = api
    out = rpc(a, "tools/call", {"name": "make_clips", "arguments": {"url": "https://youtu.be/abcdefghijk", "options": {"clips": 2}}})
    job = json.loads(out["result"]["content"][0]["text"])
    assert job["status"] == "queued"
    st = json.loads(rpc(a, "tools/call", {"name": "job_status", "arguments": {"job_id": job["id"]}})["result"]["content"][0]["text"])
    assert st["id"] == job["id"]
    bad = rpc(a, "tools/call", {"name": "schedule_post", "arguments": {"job_id": job["id"], "clip": 0, "platform": "youtube", "when": "x"}})
    assert bad["result"]["isError"]
    assert rpc(a, "tools/call", {"name": "zzz"})["error"]["code"] == -32602


def test_http_endpoint(api):
    c, _ = api
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    assert r.json()["id"] == 7 and r.json()["result"]["tools"]
