"""Live pipeline data: GitHub Actions + PRs, MLflow registry, Argo CD, the API itself.

Every change becomes one row (``pipeline.Change``):

- **code**: a push to ``main`` -> CI -> *Build & release* (image + Harbor scan) -> deploy PR
  (``release/<module>-v<N>-<sha7>``) -> Argo CD sync -> live.
- **model**: a CT run (data change, schedule, drift, or a fallback retrain) -> gate (MLflow
  version tags) -> release PR (``ct/<module>-v<N>``) -> image -> deploy PR -> Argo CD -> live.

Links between stages are made with what each tool already records: commit SHAs (image tag =
git SHA, PR merge commits, Argo CD revisions) and the branch names the workflows create.
Sources are small classes so tests can replace them with fixtures.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from portal.pipeline import STAGE_KEYS, Change, Step

CT_BRANCH = re.compile(r"^ct/(?P<module>[a-z0-9_]+)-v(?P<version>\d+)$")
DEPLOY_BRANCH = re.compile(r"^release/(?P<module>[a-z0-9_]+)-v(?P<version>\d+)-(?P<sha7>[0-9a-f]{7})$")
MERGE_COMMIT = re.compile(r"^Merge pull request #(?P<n>\d+) from ")
SERVICE_COMMIT = re.compile(r"^(deploy: |release: |Merge pull request #\d+ from [^/]+/(release|ct)/)")


def _http_json(url: str, headers: dict[str, str] | None = None, context: ssl.SSLContext | None = None) -> Any:
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"refusing non-HTTP URL {url!r}")
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})  # noqa: S310
    with urllib.request.urlopen(req, timeout=10, context=context) as r:  # noqa: S310 (scheme checked above)
        return json.loads(r.read())


def _ts(iso: str | None) -> float:
    if not iso:
        return 0.0
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="seconds") if ts else ""


# --------------------------------------------------------------------------- sources


class GitHub:
    """Public REST API. Conditional requests (ETag): a 304 does not count against the rate limit."""

    def __init__(self, repo: str, token: str = "", api: str = "https://api.github.com") -> None:
        self.repo, self.api = repo, api
        self.headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self._cache: dict[str, tuple[str, Any]] = {}

    def get(self, path: str) -> Any:
        url = f"{self.api}/repos/{self.repo}/{path}"
        headers = dict(self.headers)
        if url in self._cache:
            headers["If-None-Match"] = self._cache[url][0]
        req = urllib.request.Request(url, headers=headers)  # noqa: S310 (https api.github.com)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310
                data = json.loads(r.read())
                self._cache[url] = (r.headers.get("ETag", ""), data)
                return data
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return self._cache[url][1]
            raise

    def runs(self, workflow: str, n: int = 20) -> list[dict]:
        return self.get(f"actions/workflows/{workflow}/runs?per_page={n}")["workflow_runs"]

    def pulls(self, n: int = 60) -> list[dict]:
        return self.get(f"pulls?state=all&sort=created&direction=desc&per_page={n}")


class MLflow:
    """Registry over the in-cluster service (no auth inside the cluster; Traefik adds it outside)."""

    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self._metrics: dict[str, dict[str, float]] = {}
        self._triggers: dict[str, str] = {}

    def _get(self, path: str, **params: Any) -> dict:
        return _http_json(f"{self.base}/api/2.0/mlflow/{path}?{urllib.parse.urlencode(params)}")

    def versions(self) -> list[dict]:
        names = [
            m["name"]
            for m in self._get("registered-models/search", max_results=100).get("registered_models", [])
        ]
        out = []
        for name in names:
            champion = {
                a["alias"]: a["version"]
                for a in self._get("registered-models/get", name=name)["registered_model"].get("aliases", [])
            }.get("champion")
            for v in self._get("model-versions/search", filter=f"name='{name}'", max_results=100).get(
                "model_versions", []
            ):
                tags = {t["key"]: t["value"] for t in v.get("tags", [])}
                out.append(
                    {
                        "module": name,
                        "version": int(v["version"]),
                        "created": int(v["creation_timestamp"]) / 1000,
                        "run_id": v.get("run_id", ""),
                        "git_sha": tags.get("git_sha", ""),
                        "gate": tags.get("gate", ""),
                        "reasons": tags.get("gate_reasons", ""),
                        "champion": str(v["version"]) == str(champion),
                        "metrics": self.metrics(v.get("run_id", "")),
                    }
                )
        return out

    def metrics(self, run_id: str) -> dict[str, float]:
        if run_id and run_id not in self._metrics:
            run = self._get("runs/get", run_id=run_id)["run"]
            self._metrics[run_id] = {m["key"]: m["value"] for m in run["data"].get("metrics", [])}
            self._triggers[run_id] = {t["key"]: t["value"] for t in run["data"].get("tags", [])}.get(
                "trigger", ""
            )
        return self._metrics.get(run_id, {})

    def trigger(self, run_id: str) -> str:
        return self._triggers.get(run_id, "")


class ArgoCD:
    """Application status through the Kubernetes API (ServiceAccount with get on applications)."""

    SA = "/var/run/secrets/kubernetes.io/serviceaccount"

    def __init__(
        self, namespace: str = "argocd", name: str = "api", server: str = "https://kubernetes.default.svc"
    ):
        self.url = f"{server}/apis/argoproj.io/v1alpha1/namespaces/{namespace}/applications/{name}"
        self.ctx = ssl.create_default_context(cafile=f"{self.SA}/ca.crt")

    def app(self) -> dict:
        with open(f"{self.SA}/token", encoding="utf-8") as f:  # rotated by the kubelet: read each time
            token = f.read().strip()
        a = _http_json(self.url, {"Authorization": f"Bearer {token}"}, self.ctx)
        st = a.get("status", {})
        return {
            "sync": st.get("sync", {}).get("status", ""),
            "revision": st.get("sync", {}).get("revision", ""),
            "health": st.get("health", {}).get("status", ""),
            "images": st.get("summary", {}).get("images", []),
            "history": [
                {"revision": h.get("revision", ""), "at": h.get("deployedAt", "")}
                for h in st.get("history", [])
            ],
            "finished": st.get("operationState", {}).get("finishedAt", ""),
        }


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def ready(self) -> dict:
        try:
            return _http_json(f"{self.base}/ready")
        except urllib.error.HTTPError as e:  # 503 while the model loads: still JSON
            return json.loads(e.read() or b"{}")


@dataclass
class Sources:
    github: GitHub
    mlflow: MLflow | None = None
    argo: ArgoCD | None = None
    api: Api | None = None

    @classmethod
    def from_env(cls) -> Sources:
        env = os.environ.get
        return cls(
            GitHub(env("PORTAL_GITHUB_REPO", "Chinhvn113/mlops-vehicle"), env("PORTAL_GITHUB_TOKEN", "")),
            MLflow(env("PORTAL_MLFLOW_INTERNAL")) if env("PORTAL_MLFLOW_INTERNAL") else None,
            ArgoCD() if os.path.exists(f"{ArgoCD.SA}/token") else None,
            Api(env("PORTAL_API_INTERNAL")) if env("PORTAL_API_INTERNAL") else None,
        )


# --------------------------------------------------------------------------- assembly


def _run_status(run: dict | None) -> str:
    if run is None:
        return "pending"
    if run["status"] != "completed":
        return "running"
    return {"success": "success", "skipped": "skipped", "cancelled": "failed"}.get(
        run["conclusion"], "failed"
    )


def _pr_step(pr: dict | None, what: str) -> tuple[str, str, str, float]:
    if pr is None:
        return "pending", "", "", 0.0
    if pr.get("merged_at"):
        return "success", f"#{pr['number']} merged", pr["html_url"], _ts(pr["merged_at"])
    if pr["state"] == "closed":  # closed on purpose (e.g. same weights): not released, not an error
        return "skipped", f"#{pr['number']} closed · not released", pr["html_url"], _ts(pr.get("closed_at"))
    return "waiting", f"#{pr['number']} {what}", pr["html_url"], _ts(pr["created_at"])


class _Row:
    """Fills steps in order; after the first step that is not a success, the rest stay pending."""

    def __init__(self, kind: str, na: set[str]) -> None:
        self.steps = {k: Step(k, "skipped", "n/a") if k in na else Step(k, "pending") for k in STAGE_KEYS}
        self.blocked = False

    def set(self, key: str, status: str, detail: str = "", url: str = "", at: float = 0.0) -> bool:
        if self.blocked or self.steps[key].status == "skipped":
            return False
        self.steps[key] = Step(key, status, detail, url, _iso(at))
        if status == "skipped":  # deliberately not released: nothing downstream will happen
            after = STAGE_KEYS[STAGE_KEYS.index(key) + 1 :]
            for k in after:
                if self.steps[k].status == "pending":
                    self.steps[k] = Step(k, "skipped", "not released")
        if status != "success":
            self.blocked = True
        return status == "success"

    def list(self) -> list[Step]:
        return [self.steps[k] for k in STAGE_KEYS]


class Builder:
    def __init__(self, src: Sources) -> None:
        self.src = src
        gh = src.github
        self.ci = gh.runs("ci.yml", 40)
        self.ct = gh.runs("ct.yml", 15)
        self.releases = gh.runs("build-release.yml", 20)
        self.pulls = gh.pulls()
        self.versions = src.mlflow.versions() if src.mlflow else []
        self.argo = src.argo.app() if src.argo else None
        self.ready = src.api.ready() if src.api else None

    # ---- shared tail: image -> deploy PR -> Argo CD -> live
    def _tail(self, row: _Row, build_sha: str, module: str, version: str) -> None:
        build = next((r for r in self.releases if r["head_sha"] == build_sha), None)
        if build is None:
            row.set("image", "pending", "release build not started")
            return
        st = _run_status(build)
        detail = f"api:{build_sha[:7]} · scan ok" if st == "success" else "build / scan " + st
        if not row.set("image", st, detail, build["html_url"], _ts(build["updated_at"])):
            return
        pr = next(
            (
                p
                for p in self.pulls
                if (m := DEPLOY_BRANCH.match(p["head"]["ref"])) and m["sha7"] == build_sha[:7]
            ),
            None,
        )
        status, det, url, at = _pr_step(pr, "awaiting approval")
        if pr is None:
            det = "no deploy PR (image already deployed)"
        if not row.set("deploy_pr", status, det, url, at):
            return
        merge = pr["merge_commit_sha"]
        if self.argo is None:
            row.set("deploy", "pending", "Argo CD not reachable")
            return
        hist = next((h for h in self.argo["history"] if h["revision"] == merge), None)
        if hist is None:
            if self.argo["revision"] == merge:
                row.set("deploy", "running", f"{self.argo['sync']} · {self.argo['health']}")
            else:
                row.set("deploy", "running", "waiting for Argo CD to sync")
            return
        if not row.set("deploy", "success", f"synced · {merge[:7]}", "", _ts(hist["at"])):
            return
        serving = any(build_sha in img for img in self.argo["images"])
        if serving:
            ready = self.ready or {}
            ok = ready.get("ready") is True
            row.set(
                "live",
                "success" if ok else "running",
                f"{ready.get('module', module)} v{ready.get('model_version', version)} serving"
                if ok
                else "starting",
                "",
                _ts(hist["at"]),
            )
        else:
            row.set("live", "success", "was live · superseded", "", _ts(hist["at"]))

    def title(self, run: dict) -> str:
        """First line of the commit; for a merge commit, the PR title ("PR #N: ...")."""
        msg = (run.get("head_commit") or {}).get("message", "").splitlines()[0]
        m = MERGE_COMMIT.match(msg)
        pr = next((p for p in self.pulls if m and p["number"] == int(m["n"])), None)
        return f"PR #{pr['number']}: {pr['title']}" if pr and pr.get("title") else msg

    # ---- code changes
    def code_changes(self) -> list[Change]:
        out = []
        ct_shas = {r["head_sha"] for r in self.ct if r["event"] == "push"}
        for run in self.ci:
            if run["event"] != "push" or run["head_branch"] != "main":
                continue
            msg = (run.get("head_commit") or {}).get("message", "").splitlines()[0]
            released = any(r["head_sha"] == run["head_sha"] for r in self.releases)
            if SERVICE_COMMIT.match(msg) or (run["head_sha"] in ct_shas and not released):
                continue  # a stage of another change, or a data-only change (shown as a model row)
            row = _Row("code", {"ct", "registry", "release_pr"})
            row.set(
                "source", "success", f"{run['head_sha'][:7]} on main", run["html_url"], _ts(run["created_at"])
            )
            st = _run_status(run)
            if row.set(
                "ci",
                st,
                "lint, tests, image, Trivy" if st == "success" else st,
                run["html_url"],
                _ts(run["updated_at"]),
            ):
                if not released:
                    row.set("image", "skipped", "no serving change (no release build)")
                    for k in ("deploy_pr", "deploy", "live"):
                        row.steps[k] = Step(k, "skipped", "no serving change")
                else:
                    self._tail(row, run["head_sha"], "", "")
            out.append(
                self._change(f"code-{run['id']}", "code", self.title(run), run["actor"]["login"], run, row)
            )
        return out

    # ---- model changes
    def model_changes(self) -> list[Change]:
        out = []
        for run in self.ct:
            start, end = _ts(run["created_at"]), _ts(run["updated_at"]) + 60
            ver = next(
                (
                    v
                    for v in self.versions
                    if v["git_sha"] == run["head_sha"] and start <= v["created"] <= end
                ),
                None,
            )
            trigger = self.src.mlflow.trigger(ver["run_id"]) if ver and self.src.mlflow else ""
            title = {
                "push": "CT after " + self.title(run),
                "schedule": "Weekly CT (schedule)",
                "repository_dispatch": "Drift alert → CT",
                "workflow_dispatch": "CT (manual)",
            }.get(run["event"], run["event"])
            if " - retrain after " in trigger:
                title = "Retrain with a new method: " + trigger.split(" - ", 1)[1]
            row = _Row("model", {"ci"})
            row.set("source", "success", run["event"], run["html_url"], start)
            st = _run_status(run)
            if st != "success" or ver is None:
                row.set(
                    "ct",
                    st if st != "success" else "failed",
                    "no model registered" if st == "success" else st,
                    run["html_url"],
                    _ts(run["updated_at"]),
                )
                out.append(
                    self._change(f"model-{run['id']}", "model", title, run["actor"]["login"], run, row)
                )
                continue
            m = ver["metrics"]
            score = f"mAP50 {m.get('map50', 0):.3f} · p95 {m.get('latency_p95_ms', 0):.0f} ms"
            if ver["gate"] != "passed":
                row.set(
                    "ct",
                    "failed",
                    f"rejected · {score} · {ver['reasons']}",
                    run["html_url"],
                    _ts(run["updated_at"]),
                )
                out.append(
                    self._change(f"model-{run['id']}", "model", title, run["actor"]["login"], run, row)
                )
                continue
            row.set("ct", "success", f"gate passed · {score}", run["html_url"], _ts(run["updated_at"]))
            row.set(
                "registry", "success", f"{ver['module']} v{ver['version']} → champion", "", ver["created"]
            )
            branch = f"ct/{ver['module']}-v{ver['version']}"
            pr = next((p for p in self.pulls if p["head"]["ref"] == branch), None)
            status, det, url, at = _pr_step(pr, "awaiting review")
            if pr is None and run["status"] == "completed":
                status, det = "skipped", "no release PR (not the active module)"
            if row.set("release_pr", status, det, url, at):
                self._tail(row, pr["merge_commit_sha"], ver["module"], str(ver["version"]))
            out.append(self._change(f"model-{run['id']}", "model", title, run["actor"]["login"], run, row))
        return out

    @staticmethod
    def _change(id: str, kind: str, title: str, author: str, run: dict, row: _Row) -> Change:
        return Change(id, kind, title, author, run["created_at"].replace("Z", "+00:00"), row.list())

    def live(self) -> dict[str, str]:
        ready = self.ready or {}
        image = ""
        if self.argo and self.argo["images"]:
            image = self.argo["images"][0].split("/")[-1].split("@")[0]
            image = image[: image.index(":") + 8] if ":" in image else image
        return {
            "serving": f"{ready.get('module', '?')} v{ready.get('model_version', '?')}"
            if ready
            else "unknown",
            "image": image,
            "since": (self.argo or {}).get("finished", ""),
            "change": f"Argo CD: {self.argo['sync']} · {self.argo['health']}" if self.argo else "",
        }


def live_snapshot(src: Sources, limit: int = 12) -> tuple[list[Change], dict[str, str]]:
    b = Builder(src)
    changes = sorted(b.code_changes() + b.model_changes(), key=lambda c: c.started_at, reverse=True)
    return changes[:limit], b.live()


class Cached:
    """One upstream refresh per ``ttl`` seconds whatever the number of browsers."""

    def __init__(self, src: Sources, ttl: float = 10.0) -> None:
        self.src, self.ttl = src, ttl
        self._at, self._val = 0.0, None

    def get(self) -> tuple[list[Change], dict[str, str]]:
        if self._val is None or time.time() - self._at > self.ttl:
            self._val, self._at = live_snapshot(self.src), time.time()
        return self._val
