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
import re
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
    elif kind in {"jenkins", "harbor"}:
        raw = f"admin:{secret(kind + '_password')}"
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


@app.get("/flow")
def flow_page() -> FileResponse:
    return FileResponse(STATIC / "flow.html")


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


# ---------------------------------------------------------------- /flow: every phase, live

# Ansible roles per host (ansible/site.yml) and what they leave running there
HOST_ROLES = {
    "ci": {"roles": ["common", "docker", "harbor", "jenkins", "images"], "services": ["harbor", "jenkins"]},
    "k8s": {
        "roles": ["common", "k3s", "platform (cert-manager, Argo CD)", "mlflow", "apps", "portal"],
        "services": ["argocd", "mlflow", "grafana", "portal", "api"],
    },
}
_cache: dict[str, tuple[float, Any]] = {}


def cached(key: str, ttl: float, fn: Any, *args: Any) -> Any:
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        val = fn(*args)
    except Exception as exc:  # one broken source must not blank the page
        val = {"error": str(exc)[:300]}
    _cache[key] = (time.time(), val)
    return val


def gh_api(path: str) -> Any:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=30, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:200] or "gh api failed")
    return json.loads(out.stdout)


SKIP_STEP = ("Set up ", "Post ", "Complete job", "Run actions/", "Checkout")


def step_name(name: str) -> str:
    name = name.removeprefix("Run ").split("\n")[0]
    return name if len(name) <= 46 else name[:45] + "…"


def job_view(job: dict) -> dict:
    steps = [
        {
            **{k: st.get(k) for k in ("status", "conclusion", "started_at", "completed_at")},
            "name": step_name(st["name"]),
        }
        for st in job.get("steps", [])
        if not st["name"].startswith(SKIP_STEP) and "@" not in st["name"]
    ]
    return {
        "name": job["name"],
        "status": job["status"],
        "conclusion": job.get("conclusion"),
        "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "url": job.get("html_url"),
        "steps": steps,
    }


def flow_branch() -> str:
    """Branch whose runs /flow shows (HUB_FLOW_BRANCH, e.g. a demo branch); empty = all branches."""
    return os.environ.get("HUB_FLOW_BRANCH", "")


def latest_run(workflow: str, n: int = 1) -> dict | list[dict]:
    """Newest run of a workflow (or the newest ``n``) with its jobs and steps."""
    b = flow_branch()
    if b and workflow == "ci.yml":
        # CI runs on the PR's head branch: keep runs of PRs into the flow branch and of the bots' PR branches
        runs = gh_api(f"repos/{repo()}/actions/workflows/{workflow}/runs?per_page=20")["workflow_runs"]
        runs = [r for r in runs if belongs(r, b)][:n]
    else:
        q = f"per_page={n}" + (f"&branch={urllib.parse.quote(b)}" if b else "")
        runs = gh_api(f"repos/{repo()}/actions/workflows/{workflow}/runs?{q}")["workflow_runs"]
    if n > 1:
        return [run_view(r) for r in runs]
    return run_view(runs[0]) if runs else {}


def belongs(run: dict, branch: str) -> bool:
    head = run.get("head_branch") or ""
    bases = {p["base"]["ref"] for p in run.get("pull_requests") or []}
    return head == branch or branch in bases or head.startswith(("ct/", "release/"))


def run_view(r: dict) -> dict:
    jobs = gh_api(f"repos/{repo()}/actions/runs/{r['id']}/jobs?per_page=50")["jobs"]
    return {
        "id": r["id"],
        "title": r["display_title"],
        "event": r["event"],
        "status": r["status"],
        "conclusion": r.get("conclusion"),
        "sha": r["head_sha"][:7],
        "branch": r["head_branch"],
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
        "url": r["html_url"],
        "jobs": [job_view(j) for j in sorted(jobs, key=lambda j: j.get("started_at") or "")],
    }


def bot_prs() -> dict:
    prs = gh_api(f"repos/{repo()}/pulls?state=all&per_page=30&sort=created&direction=desc")

    def pick(prefix: str) -> dict:
        for p in prs:
            base_ok = not flow_branch() or p["base"]["ref"] == flow_branch()
            if p["head"]["ref"].startswith(prefix) and base_ok:
                return {
                    "number": p["number"],
                    "title": p["title"],
                    "state": "merged" if p.get("merged_at") else p["state"],
                    "url": p["html_url"],
                    "created_at": p["created_at"],
                    "merged_at": p.get("merged_at"),
                }
        return {}

    return {"release": pick("ct/"), "deploy": pick("release/")}


# one line per app (SSM truncates command output at 24 kB, so no `-o json`)
ARGO_FIELDS = (
    ".metadata.name",
    ".status.sync.status",
    ".status.health.status",
    ".status.sync.revision",
    ".status.operationState.phase",
    ".status.operationState.finishedAt",
)
ARGO_CMD = (
    "k3s kubectl -n argocd get applications.argoproj.io -o jsonpath='{range .items[*]}"
    + '{"\\t"}'.join("{" + f + "}" for f in ARGO_FIELDS)
    + '{"\\n"}{end}\''
)


def argocd_apps() -> list[dict]:
    """Argo CD Applications, read with kubectl on the k8s host over SSM (no Argo CD login needed)."""
    k8s = infra()["instances"].get("k8s")
    cmd = aws(
        "ssm",
        "send-command",
        "--instance-ids",
        k8s,
        "--document-name",
        "AWS-RunShellScript",
        "--parameters",
        json.dumps({"commands": [ARGO_CMD]}),
    )["Command"]["CommandId"]
    for _ in range(20):
        time.sleep(1)
        inv = aws("ssm", "get-command-invocation", "--command-id", cmd, "--instance-id", k8s)
        if inv["Status"] in {"Success", "Failed", "Cancelled", "TimedOut"}:
            break
    keys = ("name", "sync", "health", "revision", "operation", "finished_at")
    rows = [
        dict(zip(keys, line.split("\t"), strict=False))
        for line in inv.get("StandardOutputContent", "").splitlines()
    ]
    for r in rows:
        r["revision"] = r.get("revision", "")[:7]
    return [r for r in rows if r.get("name")]


def ansible_status() -> dict:
    """Progress of the playbook run whose output goes to HUB_ANSIBLE_LOG (if any)."""
    path = os.environ.get("HUB_ANSIBLE_LOG")
    if not path or not Path(path).exists():
        return {}
    lines = Path(path).read_text(errors="replace").splitlines()
    tasks = [x for x in lines if x.startswith(("TASK [", "PLAY ["))]
    recap = []
    if "PLAY RECAP" in "\n".join(lines):
        i = next(i for i, x in enumerate(lines) if x.startswith("PLAY RECAP"))
        recap = [" ".join(x.split()) for x in lines[i + 1 :] if x.strip().startswith("node_")]
    hosts = re.findall(r"^(?:ok|changed|skipping|fatal|failed): \[(node_\w+)", "\n".join(lines), re.M)
    return {
        "host": hosts[-1] if hosts else "",
        "results": {h: hosts.count(h) for h in set(hosts)},
        "tasks": sum(x.startswith("TASK [") for x in tasks),
        "current": tasks[-1].split("[", 1)[1].split("]")[0] if tasks else "",
        "failed": sum(x.startswith("fatal:") for x in lines),
        "recap": recap,
        "done": bool(recap),
    }


JENKINS_JOB = os.environ.get("HUB_JENKINS_JOB", "mlops-ci")


def jenkins_build() -> dict:
    """Last build of the Jenkins pipeline job, per stage (pipeline-stage-view's wfapi)."""
    base = f"https://jenkins.{infra()['domains']['ci']}/job/{JENKINS_JOB}"
    d = http_json(base + "/lastBuild/wfapi/describe", "jenkins")
    return {
        "id": d.get("id"),
        "status": d.get("status"),
        "start": d.get("startTimeMillis"),
        "ms": d.get("durationMillis"),
        "url": f"{base}/{d.get('id')}/",
        "stages": [
            {"name": x["name"], "status": x["status"], "ms": x.get("durationMillis")}
            for x in d.get("stages", [])
        ],
    }


def harbor_artifacts() -> list[dict]:
    """Newest images of mlops/api in Harbor with their Trivy scan summary."""
    url = (
        f"https://harbor.{infra()['domains']['ci']}/api/v2.0/projects/mlops/repositories/api/artifacts"
        "?with_scan_overview=true&with_tag=true&page_size=4&sort=-push_time"
    )
    out = []
    for a in http_json(url, "harbor"):
        scan = next(iter((a.get("scan_overview") or {}).values()), {})
        summary = (scan.get("summary") or {}).get("summary") or {}
        out.append(
            {
                "tags": [t["name"] for t in a.get("tags") or []],
                "digest": a["digest"][:19],
                "pushed": a.get("push_time"),
                "scan": scan.get("scan_status", ""),
                "critical": summary.get("Critical", 0),
                "high": summary.get("High", 0),
            }
        )
    return out


def terraform_resources() -> list[str]:
    out = subprocess.run(
        ["terraform", f"-chdir={ROOT / 'infra'}", "state", "list"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return out.stdout.split()


@app.get("/api/flow")
def flow() -> dict:
    d = infra()["domains"]
    with ThreadPoolExecutor(8) as pool:
        futs = {
            "terraform": pool.submit(cached, "tf", 300, terraform_resources),
            "ec2": pool.submit(cached, "ec2", 20, ec2),
            "services": pool.submit(cached, "svc", 15, service_status),
            "argocd": pool.submit(cached, "argo", 10, argocd_apps),
            "prs": pool.submit(cached, "prs", 10, bot_prs),
            "models": pool.submit(cached, "models", 20, models),
            "ready": pool.submit(cached, "ready", 5, lambda: http_json(f"https://api.{d['k8s']}/ready")),
            "ansible": pool.submit(cached, "ansible", 3, ansible_status),
            "jenkins": pool.submit(cached, "jenkins", 5, jenkins_build),
            "harbor": pool.submit(cached, "harbor", 10, harbor_artifacts),
            "ci": pool.submit(cached, "run-ci", 5, latest_run, "ci.yml"),
            "ct": pool.submit(cached, "run-ct", 5, latest_run, "ct.yml", 2),
            "cd": pool.submit(cached, "run-cd", 5, latest_run, "build-release.yml"),
        }
        data = {k: f.result() for k, f in futs.items()}
    data["hosts"] = HOST_ROLES
    data["domains"] = d
    data["repo"] = repo()
    data["branch"] = flow_branch() or "main"
    return data
