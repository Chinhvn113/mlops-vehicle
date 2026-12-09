"""Delivery pipeline view: one row per change, one column per stage.

A change is either a code change (push/PR -> CI -> image -> release PR -> deploy -> live)
or a model change (data/schedule/drift -> CT -> MLflow -> image -> release PR -> deploy -> live).

Sources:
- ``mock``: generated scenarios, relative to the current time (one change keeps progressing,
  so auto-refresh shows movement). Used while the lab is down.
- live sources (Jenkins, MLflow, Harbor, GitHub, ArgoCD, API ``/health``) are added in
  Phases 2-5; each fills the same ``Change`` structure, so the page does not change.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

STAGES: list[tuple[str, str]] = [
    ("source", "Change"),
    ("ci", "CI · Jenkins"),
    ("ct", "CT · Jenkins"),
    ("registry", "Model · MLflow"),
    ("image", "Image · Harbor"),
    ("release", "Release PR"),
    ("deploy", "Deploy · ArgoCD"),
    ("live", "Live · API"),
]
STAGE_KEYS = [k for k, _ in STAGES]
STATUSES = {"success", "failed", "running", "waiting", "pending", "skipped"}
# Stages that do not apply to a kind of change.
NOT_APPLICABLE = {"code": {"ct", "registry"}, "model": {"ci"}}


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
        return "success" if self.steps[-1].status == "success" else "pending"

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
    """Simulated history covering every outcome the demo needs. Clearly labelled as mock by the API."""
    now = time.time() if now is None else now
    links = links or {}
    h = 3600

    # One model release that keeps moving: advances a stage every 20 s, restarts every 160 s.
    flow = ["source", "ct", "registry", "image", "release", "deploy", "live"]
    final = {
        "source": "new data batch 3 (+50 images)",
        "ct": "gate passed · mAP50 0.551 ≥ 0.538",
        "registry": "v4 → champion",
        "image": "api:4f2c9e1 · scan: 0 critical",
        "release": "PR #48 merged",
        "deploy": "synced · 2/2 pods ready",
        "live": "v4 serving",
    }
    pos = int(now % 160 // 20)  # 0..7 (7 = released)
    moving: dict[str, tuple[str, str]] = {}
    for i, key in enumerate(flow):
        if i < pos:
            moving[key] = ("success", final[key])
        elif i == pos:
            moving[key] = ("waiting", "awaiting review") if key == "release" else ("running", "in progress…")
            break

    return [
        build_change(
            "model-v4",
            "model",
            "Retrain on data batch 3",
            "jenkins (data change)",
            now - 120 - pos * 20,
            moving,
            links,
        ),
        build_change(
            "rollback-v2",
            "code",
            "Revert “release model v3” (rollback)",
            "Chinhvn113",
            now - 2 * h,
            {
                "source": ("success", "revert PR #47"),
                "ci": ("success", "all checks passed"),
                "image": ("success", "api:9a1b7d3 · reused (v2)"),
                "release": ("success", "PR #47 merged"),
                "deploy": ("success", "synced · rolled back"),
                "live": ("success", "v2 serving"),
            },
            links,
        ),
        build_change(
            "model-v3",
            "model",
            "Weekly CT (schedule)",
            "jenkins (cron)",
            now - 5 * h,
            {
                "source": ("success", "weekly schedule"),
                "ct": ("success", "gate passed · mAP50 0.540"),
                "registry": ("success", "v3 → champion"),
                "image": ("success", "api:c81e03f · 0 critical"),
                "release": ("success", "PR #46 merged"),
                "deploy": ("failed", "readiness probe failing · old pods kept"),
            },
            links,
        ),
        build_change(
            "model-v3-rejected",
            "model",
            "Drift alert → CT",
            "alertmanager (drift)",
            now - 9 * h,
            {
                "source": ("success", "drift: brightness low for 10 min"),
                "ct": ("failed", "gate failed · mAP50 0.412 < 0.45"),
            },
            links,
        ),
        build_change(
            "code-5d2a",
            "code",
            "fix(api): reject empty uploads",
            "mankhoitran",
            now - 26 * h,
            {
                "source": ("success", "PR #44 · 5d2a6b0"),
                "ci": ("success", "lint, 41 tests, integration"),
                "image": ("failed", "scan: 1 critical (openssl)"),
            },
            links,
        ),
        build_change(
            "code-2b9f",
            "code",
            "feat(api): /ready reports model load error",
            "Chinhvn113",
            now - 30 * h,
            {
                "source": ("success", "PR #43 · 2b9f1c4"),
                "ci": ("success", "lint, 41 tests, integration"),
                "image": ("success", "api:2b9f1c4 · 0 critical"),
                "release": ("success", "PR #45 merged"),
                "deploy": ("success", "synced · 2/2 pods ready"),
                "live": ("success", "v2 serving"),
            },
            links,
        ),
        build_change(
            "code-b77e",
            "code",
            "docs: runbook rollback section",
            "MINHMHNIM",
            now - 50 * h,
            {
                "source": ("success", "PR #41 · b77e0aa"),
                "ci": ("failed", "ruff: E501 line too long"),
            },
            links,
        ),
    ]


def live_summary(changes: list[Change]) -> dict[str, str]:
    """What is serving now: the newest change whose `live` stage succeeded."""
    for c in changes:
        live = next(s for s in c.steps if s.key == "live")
        if live.status == "success":
            image = next(s for s in c.steps if s.key == "image").detail.split(" ")[0]
            return {"serving": live.detail, "image": image, "since": live.at, "change": c.title}
    return {"serving": "nothing deployed", "image": "", "since": "", "change": ""}


def snapshot(
    source: str = "mock", links: dict[str, str] | None = None, now: float | None = None
) -> dict[str, Any]:
    if source != "mock":
        raise ValueError(
            f"pipeline source {source!r} not available yet (only 'mock'; live sources come in Phases 2-5)"
        )
    changes = mock_changes(now, links)
    return {
        "source": source,
        "generated_at": _iso(time.time() if now is None else now),
        "stages": [{"key": k, "label": label} for k, label in STAGES],
        "live": live_summary(changes),
        "changes": [c.to_dict() for c in changes],
    }
