"""POST /visit: the business site's pages report that they were opened."""

from __future__ import annotations

import json
import sys

from starlette.requests import Request
from starlette.responses import Response

from google_drive_mcp.domain.site_visits import SITE_ORIGIN, parse_visit

_NO_STORE = {"Cache-Control": "no-store"}


async def visit_post(request: Request) -> Response:
    if request.headers.get("origin") != SITE_ORIGIN:
        return Response(status_code=403, headers=_NO_STORE)
    event = parse_visit(await request.body(), request.headers.get("user-agent", ""))
    if event is None:
        return Response(status_code=400, headers=_NO_STORE)
    sys.stdout.write(json.dumps(event, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return Response(status_code=204, headers=_NO_STORE)
