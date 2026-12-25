"""A host that asks for change notices gets a clear answer, never HTTP 500.

Claude sent `subscriptions/listen` because `server/discover` offered it. The
/mcp wrapper then reported a hang-up as soon as the body was read, so the SDK
dropped the request without answering: 4,568 of Claude's 8,157 requests in 30
days (measured 2026-12-24).
"""

from __future__ import annotations

import anyio
from starlette.testclient import TestClient

from google_drive_mcp.infra.mcp_auth.chatgpt_compat import _ChatGptMcpHttp
from google_drive_mcp.mcp.server import streamable_app

VERSION = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": VERSION,
    "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"},
    "io.modelcontextprotocol/clientCapabilities": {},
}


def _post(client: TestClient, authz: str, method: str, params: dict):
    return client.post(
        "/mcp",
        headers={
            "accept": "application/json, text/event-stream",
            "authorization": authz,
            "mcp-protocol-version": VERSION,
            "mcp-method": method,
        },
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": {**params, "_meta": META}},
    )


def test_change_notices_are_not_offered(runtime, authz):
    with TestClient(streamable_app(runtime)) as client:
        response = _post(client, authz, "server/discover", {})
    assert response.status_code == 200
    capabilities = response.json()["result"]["capabilities"]
    assert capabilities["tools"]["listChanged"] is False
    offered = [
        (area, flag)
        for area, flags in capabilities.items()
        for flag in ("listChanged", "subscribe")
        if (flags or {}).get(flag)
    ]
    assert offered == []


def test_asking_for_change_notices_is_method_not_found(runtime, authz):
    with TestClient(streamable_app(runtime)) as client:
        response = _post(
            client, authz, "subscriptions/listen", {"notifications": {"toolsListChanged": True}}
        )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == -32601


def test_wrapper_reports_a_hang_up_only_when_the_client_hangs_up(settings):
    seen: list[str] = []
    hung_up = anyio.Event()
    incoming = [{"type": "http.request", "body": b"{}", "more_body": False}]

    async def receive():
        if incoming:
            return incoming.pop(0)
        await hung_up.wait()
        return {"type": "http.disconnect"}

    async def send(_message):
        pass

    async def endpoint(_scope, inner_receive, _send):
        seen.append((await inner_receive())["type"])
        with anyio.move_on_after(0.05):
            seen.append((await inner_receive())["type"])
        seen.append("still connected")
        hung_up.set()
        seen.append((await inner_receive())["type"])

    async def main():
        scope = {"type": "http", "method": "POST", "path": "/mcp", "headers": []}
        await _ChatGptMcpHttp(endpoint, settings)(scope, receive, send)

    anyio.run(main)
    assert seen == ["http.request", "still connected", "http.disconnect"]
