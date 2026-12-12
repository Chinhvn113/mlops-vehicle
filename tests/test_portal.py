from fastapi.testclient import TestClient

from portal.app import app
from portal.pipeline import NOT_APPLICABLE, STAGE_KEYS, STATUSES, snapshot

ORDER = ["success", "running", "waiting", "failed", "pending"]


def test_snapshot_shape_and_invariants():
    for now in range(1_800_000_000, 1_800_000_240, 20):  # every position of the moving change
        snap = snapshot("mock", now=float(now))
        assert [s["key"] for s in snap["stages"]] == STAGE_KEYS
        for c in snap["changes"]:
            steps = c["steps"]
            assert [s["key"] for s in steps] == STAGE_KEYS
            assert {s["status"] for s in steps} <= STATUSES
            for s in steps:
                assert (s["status"] == "skipped") == (s["key"] in NOT_APPLICABLE[c["kind"]])
            # A pipeline only moves forward: once a stage is not done, nothing after it ran.
            active = [s["status"] for s in steps if s["status"] != "skipped"]
            stop = next((i for i, st in enumerate(active) if st != "success"), len(active))
            assert all(st == "pending" for st in active[stop + 1 :]), c["id"]


def test_live_summary_follows_the_moving_release():
    start = 1_800_000_000.0  # position 0 of the 180 s cycle
    assert snapshot("mock", now=start)["live"]["serving"] == "nothing deployed"
    done = snapshot("mock", now=start + 170)["live"]  # position 8: the fallback model is live
    assert done["serving"] == "vehicle_yolo11s_coco v1"
    assert done["image"].startswith("api:")


def test_api_endpoints(monkeypatch):
    monkeypatch.setenv("PORTAL_GITHUB_URL", "https://github.example/")
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/links").json()["github"] == "https://github.example"
    d = client.get("/api/pipeline").json()
    assert d["source"] == "mock" and d["changes"]
    ci = [s for c in d["changes"] for s in c["steps"] if s["key"] == "ci" and s["status"] != "skipped"]
    assert ci and all(s["url"] == "https://github.example" for s in ci)
    page = client.get("/")
    assert page.status_code == 200 and "Delivery pipeline" in page.text


def test_unknown_source_is_501(monkeypatch):
    monkeypatch.setenv("PORTAL_SOURCE", "jenkins")
    assert TestClient(app).get("/api/pipeline").status_code == 501


# --------------------------------------------------------------------------- live builder


def _run(
    id,
    sha,
    event,
    conclusion="success",
    created="2026-12-12T10:00:00Z",
    updated="2026-12-12T10:05:00Z",
    msg="x",
    branch="main",
):
    return {
        "id": id,
        "head_sha": sha,
        "event": event,
        "status": "completed",
        "conclusion": conclusion,
        "created_at": created,
        "updated_at": updated,
        "html_url": f"https://gh/runs/{id}",
        "head_commit": {"message": msg},
        "head_branch": branch,
        "actor": {"login": "someone"},
    }


def _pr(n, ref, merged=None, merge_sha="", state="closed"):
    return {
        "number": n,
        "head": {"ref": ref},
        "merged_at": merged,
        "merge_commit_sha": merge_sha,
        "state": state,
        "html_url": f"https://gh/pull/{n}",
        "created_at": "2026-12-12T10:00:00Z",
        "closed_at": merged,
    }


class _GH:
    def __init__(self, runs, pulls):
        self._runs, self._pulls = runs, pulls

    def runs(self, wf, n=20):
        return self._runs.get(wf, [])

    def pulls(self, n=60):
        return self._pulls


class _ML:
    def __init__(self, versions, triggers):
        self._v, self._t = versions, triggers

    def versions(self):
        return self._v

    def trigger(self, run_id):
        return self._t.get(run_id, "")


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _ts(iso):
    from datetime import datetime

    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def test_live_builder_demo_scenarios():
    from portal.live import Sources, live_snapshot

    data_sha, _merge_ct, build_sha, merge_deploy, code_sha, code_build = (
        "d" * 40,
        "m" * 40,
        "b" * 40,
        "e" * 40,
        "c" * 40,
        "c" * 40,
    )
    runs = {
        "ct.yml": [
            _run(
                1,
                data_sha,
                "push",
                msg="data: add batch-02 night",
                created="2026-12-12T09:00:00Z",
                updated="2026-12-12T09:05:00Z",
            ),
            _run(
                2,
                data_sha,
                "workflow_dispatch",
                created="2026-12-12T09:06:00Z",
                updated="2026-12-12T09:12:00Z",
            ),
        ],
        "ci.yml": [
            _run(3, data_sha, "push", msg="data: add batch-02 night"),
            _run(4, code_sha, "push", msg="feat(api): faster resize", created="2026-12-12T11:00:00Z"),
        ],
        "build-release.yml": [
            _run(5, build_sha, "push"),
            _run(6, code_build, "push", created="2026-12-12T11:06:00Z"),
        ],
    }
    pulls = [
        _pr(10, "ct/vehicle_yolo11s_coco-v1", "2026-12-12T09:20:00Z", build_sha),
        _pr(11, f"release/vehicle_yolo11s_coco-v1-{build_sha[:7]}", "2026-12-12T09:30:00Z", merge_deploy),
        _pr(12, f"release/vehicle_yolo11s_coco-v1-{code_build[:7]}", None, "", state="open"),
    ]
    versions = [
        {
            "module": "vehicle_yolo11n_coco",
            "version": 3,
            "created": _ts("2026-12-12T09:04:00Z"),
            "run_id": "r3",
            "git_sha": data_sha,
            "gate": "rejected",
            "reasons": "map50=0.3979 < min 0.4500",
            "champion": False,
            "metrics": {"map50": 0.3979, "latency_p95_ms": 36.3},
        },
        {
            "module": "vehicle_yolo11s_coco",
            "version": 1,
            "created": _ts("2026-12-12T09:11:00Z"),
            "run_id": "r4",
            "git_sha": data_sha,
            "gate": "passed",
            "reasons": "-",
            "champion": True,
            "metrics": {"map50": 0.5243, "latency_p95_ms": 64.9},
        },
    ]
    triggers = {
        "r4": "workflow_dispatch - retrain after vehicle_yolo11n_coco v3 was rejected "
        "(map50=0.3979 < min 0.4500)"
    }
    argo = {
        "sync": "Synced",
        "revision": merge_deploy,
        "health": "Healthy",
        "images": [f"harbor.x/mlops/api:{build_sha}@sha256:1"],
        "history": [{"revision": merge_deploy, "at": "2026-12-12T09:33:00Z"}],
        "finished": "2026-12-12T09:33:00Z",
    }
    src = Sources(
        _GH(runs, pulls),
        _ML(versions, triggers),
        _Obj(app=lambda: argo),
        _Obj(ready=lambda: {"module": "vehicle_yolo11s_coco", "model_version": "1", "ready": True}),
    )
    changes, live = live_snapshot(src)
    by_title = {c.title: {s.key: s for s in c.steps} for c in changes}

    night = by_title["CT after data: add batch-02 night"]
    assert night["ct"].status == "failed" and "rejected" in night["ct"].detail
    assert all(
        night[k].status == "pending"
        for k in ("registry", "release_pr", "image", "deploy_pr", "deploy", "live")
    )

    retrain = next(v for t, v in by_title.items() if t.startswith("Retrain with a new method"))
    assert [
        retrain[k].status for k in ("ct", "registry", "release_pr", "image", "deploy_pr", "deploy", "live")
    ] == ["success"] * 7
    assert retrain["live"].detail == "vehicle_yolo11s_coco v1 serving"

    code = by_title["feat(api): faster resize"]
    assert code["ci"].status == "success" and code["image"].status == "success"
    assert code["deploy_pr"].status == "waiting" and code["deploy"].status == "pending"
    # the data-only push is a model row, not a code row
    assert sum(t.startswith("data:") for t in by_title) == 0
    assert all(c.outcome != "pending" or c.kind == "model" for c in changes if c.title.startswith("feat"))
    assert live["serving"] == "vehicle_yolo11s_coco v1" and live["image"].startswith("api:bbbbbbb")


def test_row_not_released_skips_downstream():
    from portal.live import _Row

    row = _Row("model", {"ci"})
    row.set("source", "success")
    row.set("ct", "success")
    row.set("registry", "success")
    row.set("release_pr", "skipped", "closed")
    assert [st.status for st in row.list()][4:] == ["skipped"] * 5
