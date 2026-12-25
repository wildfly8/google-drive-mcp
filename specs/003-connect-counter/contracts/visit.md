# Contract: `POST /visit`

Called by the pages of `https://wisdomspringtech.github.io`. Unauthenticated, write-only.

## Input

`Origin: https://wisdomspringtech.github.io` is required. The body is JSON, at most 1,024 bytes, sent as `text/plain` so the browser needs no CORS preflight:

| Field | Value |
| --- | --- |
| `page` | `home`, `privacy` or `terms` |
| `action` | `view` or `subscribe_click` |
| `source` | host name of the linking page, or empty |

The page sends it without cookies (`credentials: "omit"`) and ignores the answer.

## Output

204 counted; 400 not a visit; 403 another origin; 429 over 60 per minute from one address. No body, no cookie.

## Event

One JSON log line with exactly `severity`, `event` (`site_visit`), `page`, `action`, `source`, `automated`. `source` is a host name, `direct` (none given), `this_site` (moved between the site's own pages) or `invalid`. `automated` is true when the user-agent is missing or names a bot, script or headless browser; the user-agent itself is not logged in the event.

Cloud Run's own request log keeps its usual fields, including the IP address and user-agent, for this path as for every other. Retention follows the log store (30 days by default). The counts are not on `/stats`.
