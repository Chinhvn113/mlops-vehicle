"""Local operator hub: one page for the whole platform.

``make hub`` -> http://127.0.0.1:8095. Runs on the operator laptop with the Learner Lab credentials
(``~/.aws/credentials``): domains and instance ids come from ``terraform output``, secrets from SSM.
The hub calls the services itself (basic auth / API key server-side), so the page needs no logins.

Security: listens on 127.0.0.1 only, rejects other Host headers (DNS rebinding), and every
state-changing or secret endpoint needs the custom header ``X-Hub`` (a cross-site page cannot send it
without a CORS preflight, which this app never allows). Secrets are cached in memory, never logged.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).parent / "static"
PIPELINE_HTML = ROOT / "portal" / "static" / "pipeline.html"
REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"
PORT = int(os.environ.get("HUB_PORT", "8095"))
TIMEOUT = 8

# key -> SSM parameter (whitelist: only these can be read)
SECRETS = {
    "mlflow_user": "/mlops/mlflow_user",
    "mlflow_password": "/mlops/mlflow_password",
    "api_key": "/mlops/api_key",
    "grafana_password": "/mlops/grafana_admin_password",
    "harbor_password": "/mlops/harbor_admin_password",
    "jenkins_password": "/mlops/jenkins_admin_password",
}


def aws(*args: str) -> Any:
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
    out = subprocess.run(
        ["aws", *args, "--region", REGION, "--output", "json"],
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
        check=False,
    )
    if out.returncode != 0:
        msg = out.stderr.strip().splitlines()[-1] if out.stderr.strip() else "aws CLI failed"
        raise HTTPException(502, msg[:300])
    return json.loads(out.stdout or "null")


@lru_cache(maxsize=1)
def infra() -> dict[str, dict[str, str]]:
    """Domains and instance ids: env overrides, else ``terraform output`` (read once)."""
    if os.environ.get("HUB_K8S_DOMAIN"):
        return {
            "domains": {"ci": os.environ["HUB_CI_DOMAIN"], "k8s": os.environ["HUB_K8S_DOMAIN"]},
            "instances": json.loads(os.environ.get("HUB_INSTANCES", "{}")),
        }
    out = subprocess.run(
        ["terraform", f"-chdir={ROOT / 'infra'}", "output", "-json"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    o = json.loads(out.stdout)
    return {"domains": o["domains"]["value"], "instances": o["instance_ids"]["value"]}


_secrets: dict[str, str] = {}


def secret(key: str) -> str:
    if key not in SECRETS:
        raise HTTPException(404, "unknown secret")
    if key not in _secrets:
        p = aws("ssm", "get-parameter", "--with-decryption", "--name", SECRETS[key])
        _secrets[key] = p["Parameter"]["Value"].strip()
    return _secrets[key]


def services() -> list[dict[str, str]]:
    d = infra()["domains"]
    k8s, ci = d["k8s"], d["ci"]
    return [
        {
            "id": "portal",
            "name": "Delivery portal",
            "url": f"https://portal.{k8s}",
            "check": "/health",
            "role": "CI → CD, CT → gate → deploy",
            "user": "SSM mlflow_user",
            "secret": "mlflow_password",
            "auth": "mlflow",
        },
        {
            "id": "api",
            "name": "Vehicle API",
            "url": f"https://api.{k8s}",
            "check": "/ready",
            "role": "serving (/predict)",
            "user": "header X-API-Key",
            "secret": "api_key",
        },
        {
            "id": "mlflow",
            "name": "MLflow",
            "url": f"https://mlflow.{k8s}",
            "check": "/health",
            "role": "model registry",
            "user": "SSM mlflow_user",
            "secret": "mlflow_password",
            "auth": "mlflow",
        },
        {
            "id": "argocd",
            "name": "Argo CD",
            "url": f"https://argocd.{k8s}",
            "check": "/healthz",
            "role": "GitOps deploy",
            "user": "admin (k8s secret, RUNBOOK)",
            "secret": "",
        },
        {
            "id": "grafana",
            "name": "Grafana",
            "url": f"https://grafana.{k8s}",
            "check": "/api/health",
            "role": "dashboards, alerts",
            "user": "admin",
            "secret": "grafana_password",
        },
        {
            "id": "harbor",
            "name": "Harbor",
            "url": f"https://harbor.{ci}",
            "check": "/api/v2.0/ping",
            "role": "image registry + Trivy",
            "user": "admin",
            "secret": "harbor_password",
        },
        {
            "id": "jenkins",
            "name": "Jenkins",
            "url": f"https://jenkins.{ci}",
            "check": "/login",
            "role": "CI server (pipelines later)",
            "user": "admin",
            "secret": "jenkins_password",
        },
        {
            "id": "github",
            "name": "GitHub",
            "url": f"https://github.com/{repo()}",
            "check": "",
            "role": "code, PRs, Actions",
            "user": "your account",
            "secret": "",
        },
    ]


def repo() -> str:
    return os.environ.get("HUB_GITHUB_REPO", "Chinhvn113/mlops-vehicle")


def _auth_header(kind: str) -> dict[str, str]:
    if kind == "mlflow":
        raw = f"{secret('mlflow_user')}:{secret('mlflow_password')}"
    elif kind == "grafana":
        raw = f"admin:{secret('grafana_password')}"
    else:
        return {}
    return {"Authorization": "Basic " + base64.b64encode(raw.encode()).decode()}


def http(
    url: str, auth: str = "", data: bytes | None = None, headers: dict | None = None, timeout: float = TIMEOUT
) -> tuple[int, bytes]:
    if not url.startswith("https://"):
        raise ValueError("https only")
    req = urllib.request.Request(url, data=data, headers={**_auth_header(auth), **(headers or {})})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (https URLs from config)
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, b""


def http_json(url: str, auth: str = "") -> Any:
    code, body = http(url, auth)
    if code != 200:
        raise HTTPException(502, f"{urllib.parse.urlsplit(url).netloc}: HTTP {code or 'unreachable'}")
    return json.loads(body)


app = FastAPI(title="MLOps hub", docs_url=None, redoc_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):  # type: ignore[no-untyped-def]
    host = request.headers.get("host", "").split(":")[0]
    if host not in {"127.0.0.1", "localhost"}:
        return JSONResponse({"detail": "local only"}, status_code=403)
    return await call_next(request)


def need_hub_header(x_hub: str | None) -> None:
    if x_hub != "1":
        raise HTTPException(403, "missing X-Hub header")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/pipeline")
def pipeline_page() -> FileResponse:
    return FileResponse(PIPELINE_HTML)


@app.get("/api/config")
def config() -> dict:
    i = infra()
    return {
        "region": REGION,
        "domains": i["domains"],
        "repo": repo(),
        "services": [{k: v for k, v in s.items() if k != "auth"} for s in services()],
    }


@app.get("/api/ec2")
def ec2() -> list[dict[str, str]]:
    ids = infra()["instances"]
    if not ids:
        return []
    res = aws("ec2", "describe-instances", "--instance-ids", *ids.values())
    state = {i["InstanceId"]: i["State"]["Name"] for r in res["Reservations"] for i in r["Instances"]}
    return [{"name": n, "id": i, "state": state.get(i, "unknown")} for n, i in ids.items()]


@app.post("/api/ec2/{action}")
def ec2_action(action: str, x_hub: str | None = Header(default=None)) -> list[dict[str, str]]:
    need_hub_header(x_hub)
    if action not in {"start", "stop"}:
        raise HTTPException(404, "start or stop")
    aws("ec2", f"{action}-instances", "--instance-ids", *infra()["instances"].values())
    return ec2()


@app.get("/api/services")
def service_status() -> list[dict]:
    def probe(s: dict) -> dict:
        if not s["check"]:
            return {"id": s["id"], "code": None, "ms": None}
        try:
            auth = s.get("auth", "")
            _auth_header(auth)
        except HTTPException:  # no AWS access: probe without login, 401 still means "up"
            auth = ""
        t = time.perf_counter()
        code, _ = http(s["url"] + s["check"], auth, timeout=5)
        code = 200 if code == 401 and not auth else code
        return {"id": s["id"], "code": code, "ms": round((time.perf_counter() - t) * 1000)}

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(probe, services()))


@app.get("/api/secret/{key}")
def get_secret(key: str, x_hub: str | None = Header(default=None)) -> dict[str, str]:
    need_hub_header(x_hub)
    return {"value": secret(key)}


def _portal() -> str:
    return f"https://portal.{infra()['domains']['k8s']}"


@app.get("/api/pipeline")
def pipeline() -> Any:
    return http_json(_portal() + "/api/pipeline", "mlflow")


@app.get("/api/links")
def links() -> dict[str, str]:
    return {s["id"]: s["url"] for s in services()}


@app.get("/api/models")
def models() -> list[dict]:
    base = f"https://mlflow.{infra()['domains']['k8s']}/api/2.0/mlflow/"

    def get(path: str, **q: Any) -> Any:
        return http_json(base + path + "?" + urllib.parse.urlencode(q), "mlflow")

    out: list[dict] = []
    for m in get("registered-models/search", max_results=50).get("registered_models", []):
        name = m["name"]
        aliases = {a["version"]: a["alias"] for a in m.get("aliases", [])}
        versions = get("model-versions/search", filter=f"name='{name}'", max_results=50).get(
            "model_versions", []
        )
        versions = sorted(versions, key=lambda v: -int(v["version"]))[:6]

        def row(v: dict, name: str = name, aliases: dict = aliases) -> dict:
            tags = {t["key"]: t["value"] for t in v.get("tags", [])}
            metrics: dict[str, float] = {}
            if v.get("run_id"):
                run = get("runs/get", run_id=v["run_id"])["run"]
                metrics = {x["key"]: x["value"] for x in run["data"].get("metrics", [])}
            return {
                "module": name,
                "version": int(v["version"]),
                "alias": aliases.get(v["version"], ""),
                "gate": tags.get("gate", ""),
                "reasons": tags.get("gate_reasons", ""),
                "created": int(v["creation_timestamp"]) // 1000,
                "map50": metrics.get("map50"),
                "p95": metrics.get("latency_p95_ms"),
                "images": metrics.get("test_images"),
            }

        with ThreadPoolExecutor(6) as pool:
            out += list(pool.map(row, versions))
    return sorted(out, key=lambda r: -r["created"])


PROM_QUERIES = {
    "requests_5m": 'sum(increase(api_requests_total{endpoint="/predict"}[5m]))',
    "p95_ms": "1000 * histogram_quantile(0.95, sum(rate(api_request_latency_seconds_bucket[5m])) by (le))",
    "brightness": "sum(rate(input_image_brightness_sum[10m])) / sum(rate(input_image_brightness_count[10m]))",
    "empty_ratio": "sum(rate(model_empty_predictions_total[10m])) / sum(rate(model_predictions_total[10m]))",
}


@app.get("/api/monitoring")
def monitoring() -> dict:
    g = f"https://grafana.{infra()['domains']['k8s']}/api/datasources/proxy/uid/prometheus/api/v1/"
    alerts = http_json(g + "alerts", "grafana")["data"]["alerts"]
    values: dict[str, float | None] = {}
    for k, q in PROM_QUERIES.items():
        r = http_json(g + "query?" + urllib.parse.urlencode({"query": q}), "grafana")["data"]["result"]
        try:
            values[k] = float(r[0]["value"][1]) if r else None
        except ValueError:
            values[k] = None
        if values[k] is not None and values[k] != values[k]:  # NaN: no traffic
            values[k] = None
    return {
        "alerts": [
            {
                "name": a["labels"].get("alertname"),
                "state": a["state"],
                "severity": a["labels"].get("severity", ""),
                "since": a.get("activeAt", ""),
            }
            for a in alerts
        ],
        "values": values,
        "grafana": f"https://grafana.{infra()['domains']['k8s']}/dashboards",
    }


@app.post("/api/predict")
async def predict(file: UploadFile = File(...), x_hub: str | None = Header(default=None)) -> Any:
    need_hub_header(x_hub)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "image larger than 10 MB")
    boundary = uuid.uuid4().hex
    name = (file.filename or "image.jpg").replace('"', "")
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: {file.content_type or 'image/jpeg'}\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )
    code, out = http(
        f"https://api.{infra()['domains']['k8s']}/predict",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "X-API-Key": secret("api_key")},
        timeout=30,
    )
    if code != 200:
        raise HTTPException(502, f"API: HTTP {code or 'unreachable'} {out[:200].decode(errors='replace')}")
    return json.loads(out)
