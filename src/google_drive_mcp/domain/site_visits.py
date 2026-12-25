"""Business site visits, counted without identifying anyone."""

from __future__ import annotations

import json
import re

SITE_ORIGIN = "https://wisdomspringtech.github.io"
EVENT_SITE_VISIT = "site_visit"
PAGES = ("home", "privacy", "terms")
ACTIONS = ("view", "subscribe_click")
SOURCE_DIRECT = "direct"
SOURCE_SITE = "this_site"
SOURCE_INVALID = "invalid"
MAX_BODY = 1024

_HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]{0,98}[a-z0-9])?")
_AUTOMATED = re.compile(
    r"bot\b|crawl|spider|headless|lighthouse|preview|python|curl|wget|node|axios|go-http|java/", re.I
)


def _source(value: object) -> str:
    """The linking site's host name only: a full address can carry search terms or ids."""
    host = value.strip().lower() if isinstance(value, str) else ""
    if not host:
        return SOURCE_DIRECT
    if host == SITE_ORIGIN.removeprefix("https://"):
        return SOURCE_SITE
    return host if _HOST.fullmatch(host) else SOURCE_INVALID


def parse_visit(body: bytes, user_agent: str) -> dict | None:
    """The event to log, or None when the site did not send this."""
    if len(body) > MAX_BODY:
        return None
    try:
        sent = json.loads(body)
    except (ValueError, RecursionError):
        return None
    if not isinstance(sent, dict):
        return None
    page, action = sent.get("page"), sent.get("action")
    if page not in PAGES or action not in ACTIONS:
        return None
    return {
        "severity": "INFO",
        "event": EVENT_SITE_VISIT,
        "page": page,
        "action": action,
        "source": _source(sent.get("source")),
        "automated": not user_agent or bool(_AUTOMATED.search(user_agent)),
    }
