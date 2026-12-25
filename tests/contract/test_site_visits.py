"""POST /visit counts business site visits and logs nothing about the visitor."""

from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from google_drive_mcp.domain.site_visits import SITE_ORIGIN
from google_drive_mcp.mcp.limits import RATE_LIMITS
from google_drive_mcp.mcp.server import streamable_app

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/152.0.0.0 Safari/537.36"
VIEW = {"page": "home", "action": "view", "source": ""}


@pytest.fixture
def client(runtime):
    with TestClient(streamable_app(runtime)) as c:
        yield c


def _send(client, body, origin=SITE_ORIGIN, agent=CHROME):
    headers = {"content-type": "text/plain", "user-agent": agent, "x-forwarded-for": "203.0.113.9"}
    if origin:
        headers["origin"] = origin
    content = body if isinstance(body, (str, bytes)) else json.dumps(body)
    return client.post("/visit", content=content, headers=headers)


def _events(capsys):
    lines = capsys.readouterr().out.splitlines()
    return [json.loads(x) for x in lines if '"site_visit"' in x]


def test_a_view_is_logged_with_only_the_agreed_fields(client, capsys):
    response = _send(client, {**VIEW, "source": "Glama.ai", "email": "a@example.com"})
    assert response.status_code == 204
    assert response.content == b""
    assert "set-cookie" not in response.headers
    assert _events(capsys) == [
        {
            "severity": "INFO",
            "event": "site_visit",
            "page": "home",
            "action": "view",
            "source": "glama.ai",
            "automated": False,
        }
    ]


@pytest.mark.parametrize(
    ("sent", "logged"),
    [
        ("", "direct"),
        (None, "direct"),
        ("wisdomspringtech.github.io", "this_site"),
        ("www.google.com", "www.google.com"),
        ("https://x.test/?q=private words", "invalid"),
        ("a" * 200, "invalid"),
        ('x"\n{"event":"oauth_connect"}', "invalid"),
        (["glama.ai"], "direct"),
    ],
)
def test_source_is_a_host_name_or_a_fixed_word(client, capsys, sent, logged):
    assert _send(client, {**VIEW, "source": sent}).status_code == 204
    assert [e["source"] for e in _events(capsys)] == [logged]


def test_a_subscribe_click_is_its_own_action(client, capsys):
    assert _send(client, {**VIEW, "action": "subscribe_click"}).status_code == 204
    assert _events(capsys)[0]["action"] == "subscribe_click"


@pytest.mark.parametrize("agent", ["", "HeadlessChrome/152", "Googlebot/2.1", "curl/8.5.0"])
def test_automated_visits_are_marked(client, capsys, agent):
    assert _send(client, VIEW, agent=agent).status_code == 204
    assert _events(capsys)[0]["automated"] is True


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", SITE_ORIGIN + ".evil.example"])
def test_other_sites_are_refused(client, capsys, origin):
    assert _send(client, VIEW, origin=origin).status_code == 403
    assert _events(capsys) == []


@pytest.mark.parametrize(
    "body",
    [
        "",
        "not json",
        b"\xff\xfe",
        "[]",
        {"page": "admin", "action": "view"},
        {"page": "home"},
        {"page": ["home"], "action": "view"},
        {**VIEW, "source": "a" * 2000},
    ],
)
def test_anything_else_is_refused(client, capsys, body):
    assert _send(client, body).status_code == 400
    assert _events(capsys) == []


def test_reading_visits_is_not_offered(client):
    assert client.get("/visit").status_code == 405
    assert "visit" not in client.get("/stats").text


def test_one_address_cannot_flood_the_log(client, capsys):
    limit, _ = RATE_LIMITS[("POST", "/visit")]
    codes = [_send(client, VIEW).status_code for _ in range(limit + 1)]
    assert codes == [204] * limit + [429]
    assert len(_events(capsys)) == limit
