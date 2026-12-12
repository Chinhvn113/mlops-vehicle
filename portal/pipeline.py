"""Delivery pipeline view: one row per change, one column per stage.

A change is either a code change (push/PR -> CI -> image -> release PR -> deploy -> live)
or a model change (data/schedule/drift -> CT -> MLflow -> image -> release PR -> deploy -> live).

Sources:
- ``mock``: generated scenarios, relative to the current time (one change keeps progressing,
  so auto-refresh shows movement). Used while the lab is down.
- ``live`` (``portal/live.py``): GitHub Actions + PRs, MLflow, Argo CD and the API itself.
  Both fill the same ``Change`` structure, so the page does not depend on the source.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

STAGES: list[tuple[str, str]] = [
    ("source", "Change"),
    ("ci", "CI · tests"),
    ("ct", "CT · quality gate"),
    ("registry", "Model · MLflow"),
    ("release_pr", "Release PR (model)"),
    ("image", "Image · Harbor scan"),
    ("deploy_pr", "Deploy PR (approval)"),
    ("deploy", "Deploy · Argo CD"),
    ("live", "Live · API"),
]
STAGE_KEYS = [k for k, _ in STAGES]
STATUSES = {"success", "failed", "running", "waiting", "pending", "skipped"}
# Stages that do not apply to a kind of change.
NOT_APPLICABLE = {"code": {"ct", "registry", "release_pr"}, "model": {"ci"}}


@dataclass
class Step:
    key: str
    status: str
    detail: str = ""
    url: str = ""
    at: str = ""  # ISO time the step finished (or started, if running)


@dataclass
class Change:
    id: str
    kind: str  # code | model
    title: str
    author: str
    started_at: str
    steps: list[Step] = field(default_factory=list)

    @property
    def outcome(self) -> str:
        statuses = [s.status for s in self.steps]
        if "failed" in statuses:
            return "failed"
        if "running" in statuses:
            return "running"
        if "waiting" in statuses:
            return "waiting"
        done = [s.status for s in self.steps if s.status != "skipped"]
        return "success" if done and all(st == "success" for st in done) else "pending"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "outcome": self.outcome}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="seconds")


def build_change(
    id: str,
    kind: str,
    title: str,
    author: str,
    started: float,
    reached: dict[str, tuple[str, str]],
    links: dict[str, str],
) -> Change:
    """Fill every stage: given ones from ``reached`` {key: (status, detail)}, n/a ones as skipped,
    the rest as pending. Times are spread one minute per reached stage for the mock."""
    steps = []
    t = started
    for key in STAGE_KEYS:
        if key in NOT_APPLICABLE[kind]:
            steps.append(Step(key, "skipped", "n/a"))
        elif key in reached:
            status, detail = reached[key]
            t += 60
            steps.append(Step(key, status, detail, links.get(key, ""), _iso(t)))
        else:
            steps.append(Step(key, "pending"))
    return Change(id, kind, title, author, _iso(started), steps)


def mock_changes(now: float | None = None, links: dict[str, str] | None = None) -> list[Change]:
    """Simulated history of the demo scenarios. Clearly labelled as mock by the API."""
    now = time.time() if now is None else now
    links = links or {}
    h = 3600

    # The fallback retrain keeps moving: advances a stage every 20 s, restarts every 180 s.
    flow = ["source", "ct", "registry", "release_pr", "image", "deploy_pr", "deploy", "live"]
    final = {
        "source": "retrain after v3 rejected",
        "ct": "gate passed · mAP50 0.524 · p95 65 ms",
        "registry": "vehicle_yolo11s_coco v1 → champion",
        "release_pr": "#52 merged (switch module)",
        "image": "api:4f2c9e1 · scan ok",
        "deploy_pr": "#53 merged",
        "deploy": "synced · 4f2c9e1",
        "live": "vehicle_yolo11s_coco v1 serving",
    }
    waits = {"release_pr": "awaiting review", "deploy_pr": "awaiting approval"}
    pos = int(now % 180 // 20)  # 0..8 (8 = live)
    moving: dict[str, tuple[str, str]] = {}
    for i, key in enumerate(flow):
        if i < pos:
            moving[key] = ("success", final[key])
        elif i == pos:
            moving[key] = ("waiting", waits[key]) if key in waits else ("running", "in progress…")
            break

    return [
        build_change(
            "model-fallback",
            "model",
            "Retrain with a new method: vehicle_yolo11s_coco",
            "github-actions (retrain)",
            now - 120 - pos * 20,
            moving,
            links,
        ),
        build_change(
            "model-night",
            "model",
            "New data: low-light batch-02 (night)",
            "mankhoitran",
            now - 1 * h,
            {
                "source": ("success", "data/manifest.json +50 test images"),
                "ct": ("failed", "rejected · mAP50 0.398 < min 0.45 · production unchanged"),
            },
            links,
        ),
        build_change(
            "model-good",
            "model",
            "New data: batch-01 (normal)",
            "mankhoitran",
            now - 3 * h,
            {
                "source": ("success", "data/manifest.json +50 test images"),
                "ct": ("success", "gate passed · mAP50 0.496 · p95 39 ms"),
                "registry": ("success", "vehicle_yolo11n_coco v3 → champion"),
                "release_pr": ("success", "#49 merged"),
                "image": ("success", "api:c81e03f · scan ok"),
                "deploy_pr": ("success", "#50 merged"),
                "deploy": ("success", "synced · c81e03f"),
                "live": ("success", "was live · superseded"),
            },
            links,
        ),
        build_change(
            "code-rollback",
            "code",
            "Revert “deploy: broken image” (rollback)",
            "Chinhvn113",
            now - 5 * h,
            {
                "source": ("success", "revert · 9a1b7d3"),
                "ci": ("success", "lint, tests, image, Trivy"),
                "image": ("success", "api:9a1b7d3 · scan ok"),
                "deploy_pr": ("success", "#47 merged"),
                "deploy": ("success", "synced · old pod kept serving"),
                "live": ("success", "was live · superseded"),
            },
            links,
        ),
        build_change(
            "code-scan",
            "code",
            "chore: base image python:3.11 bookworm",
            "mankhoitran",
            now - 26 * h,
            {
                "source": ("success", "5d2a6b0 on main"),
                "ci": ("success", "lint, tests, image, Trivy"),
                "image": ("failed", "Harbor scan: 2 critical · not released"),
            },
            links,
        ),
        build_change(
            "code-ci",
            "code",
            "docs: runbook rollback section",
            "MINHMHNIM",
            now - 50 * h,
            {
                "source": ("success", "b77e0aa on main"),
                "ci": ("failed", "ruff: E501 line too long"),
            },
            links,
        ),
    ]


def live_summary(changes: list[Change]) -> dict[str, str]:
    """Mock only: what is serving now = the newest change whose `live` stage says so."""
    for c in changes:
        live = next(s for s in c.steps if s.key == "live")
        if live.status == "success" and live.detail.endswith("serving"):
            image = next(s for s in c.steps if s.key == "image").detail.split(" ")[0]
            return {
                "serving": live.detail.removesuffix(" serving"),
                "image": image,
                "since": live.at,
                "change": c.title,
            }
    return {"serving": "nothing deployed", "image": "", "since": "", "change": ""}


_LIVE = None


def snapshot(
    source: str = "mock", links: dict[str, str] | None = None, now: float | None = None
) -> dict[str, Any]:
    global _LIVE
    if source == "mock":
        changes = mock_changes(now, links)
        live = live_summary(changes)
    elif source == "live":
        from portal.live import Cached, Sources

        if _LIVE is None:
            _LIVE = Cached(Sources.from_env())
        changes, live = _LIVE.get()
    else:
        raise ValueError(f"pipeline source {source!r} unknown (use 'mock' or 'live')")
    return {
        "source": source,
        "generated_at": _iso(time.time() if now is None else now),
        "stages": [{"key": k, "label": label} for k, label in STAGES],
        "live": live,
        "changes": [c.to_dict() for c in changes],
    }
