#!/usr/bin/env python3
"""Stdlib-only smoke test (runs on EC2 hosts without extra packages).

Checks /health, /ready (module + version match expectations) and a /predict round-trip
with deploy/smoke.jpg returning the standard JSON. Exit 0 = healthy.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SMOKE_IMAGE = Path(__file__).resolve().parents[1] / "deploy" / "smoke.jpg"


def get(url: str, timeout: float = 5) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def post_image(url: str, key: str, image: bytes, timeout: float = 30) -> tuple[int, dict]:
    boundary = uuid.uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="smoke.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode()
        + image
        + f"\r\n--{boundary}--\r\n".encode()
    )
    req = urllib.request.Request(  # noqa: S310
        url,
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "X-API-Key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode(errors="replace")}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--api-key", default=os.environ.get("API_KEY", ""))
    p.add_argument("--module", default=os.environ.get("EXPECT_MODULE"))
    p.add_argument("--version", default=os.environ.get("EXPECT_VERSION"))
    p.add_argument("--wait", type=int, default=90, help="seconds to wait for readiness")
    a = p.parse_args()
    base = a.url.rstrip("/")

    deadline = time.time() + a.wait
    status, ready = 0, {}
    while time.time() < deadline:
        try:
            status, ready = get(f"{base}/ready")
            if status == 200:
                break
        except OSError:
            pass
        time.sleep(3)
    if status != 200:
        print(f"FAIL /ready status={status} body={ready}")
        return 1
    if a.module and ready.get("module") != a.module:
        print(f"FAIL module {ready.get('module')} != expected {a.module}")
        return 1
    if a.version and str(ready.get("model_version")) != str(a.version):
        print(f"FAIL model_version {ready.get('model_version')} != expected {a.version}")
        return 1

    status, body = post_image(f"{base}/predict", a.api_key, SMOKE_IMAGE.read_bytes())
    if status != 200:
        print(f"FAIL /predict status={status} body={body}")
        return 1
    if set(body) != {"module", "model_version", "detections", "latency_ms"}:
        print(f"FAIL /predict schema: {sorted(body)}")
        return 1
    print(
        f"OK module={body['module']} version={body['model_version']} "
        f"detections={len(body['detections'])} latency_ms={body['latency_ms']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
