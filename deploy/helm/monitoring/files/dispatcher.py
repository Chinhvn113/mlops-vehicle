"""Alertmanager webhook -> GitHub repository_dispatch (event_type=drift), with cooldown.

Stdlib only. Endpoints: POST /drift (triggers CT), POST /log (just logs), GET /health.
The token is a fine-grained PAT limited to this repository with "Contents: read & write"
(the minimum GitHub requires for repository_dispatch).
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("dispatcher")

REPO = os.environ["GITHUB_REPO"]
TOKEN = os.environ.get("GITHUB_DISPATCH_TOKEN", "")
COOLDOWN_S = float(os.environ.get("COOLDOWN_HOURS", "6")) * 3600
STATE = Path(os.environ.get("STATE_DIR", "/state")) / "last_dispatch"


def in_cooldown() -> float:
    try:
        remaining = COOLDOWN_S - (time.time() - float(STATE.read_text()))
        return max(0.0, remaining)
    except (OSError, ValueError):
        return 0.0


def dispatch(alerts: list[str]) -> str:
    remaining = in_cooldown()
    if remaining:
        return f"cooldown: {remaining / 60:.0f} min left, not triggering CT"
    if not TOKEN:
        return "GITHUB_DISPATCH_TOKEN not set, not triggering CT"
    req = urllib.request.Request(  # noqa: S310 (fixed https host)
        f"https://api.github.com/repos/{REPO}/dispatches",
        method="POST",
        data=json.dumps({"event_type": "drift", "client_payload": {"alerts": alerts}}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "mlops-drift-dispatcher",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            status = resp.status
    except urllib.error.HTTPError as exc:
        return f"GitHub API error {exc.code}: {exc.read()[:200]!r}"
    except OSError as exc:
        return f"GitHub API unreachable: {exc}"
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(str(time.time()))
    return f"repository_dispatch sent (HTTP {status}) for {alerts}"


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code: int, body: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):  # noqa: N802
        self._reply(200, "ok") if self.path == "/health" else self._reply(404, "not found")

    def do_POST(self):  # noqa: N802
        length = min(int(self.headers.get("Content-Length", 0)), 1_000_000)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._reply(400, "bad json")
        firing = [
            a.get("labels", {}).get("alertname", "?")
            for a in payload.get("alerts", [])
            if a.get("status") == "firing"
        ]
        resolved = [
            a.get("labels", {}).get("alertname", "?")
            for a in payload.get("alerts", [])
            if a.get("status") == "resolved"
        ]
        if self.path == "/drift" and firing:
            result = dispatch(sorted(set(firing)))
            log.warning("drift alerts %s -> %s", firing, result)
            return self._reply(200, result)
        if self.path in ("/log", "/drift"):
            log.warning("alerts firing=%s resolved=%s", firing, resolved)
            return self._reply(200, "logged")
        return self._reply(404, "not found")

    def log_message(self, *args):  # silence default access log
        pass


if __name__ == "__main__":
    log.info(
        "dispatcher for %s, cooldown %.1fh, token %s", REPO, COOLDOWN_S / 3600, "set" if TOKEN else "MISSING"
    )
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()  # noqa: S104 (container network only)
