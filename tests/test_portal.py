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


def test_live_summary_is_newest_successful_live():
    snap = snapshot("mock", now=1_800_000_000.0)
    assert snap["live"]["serving"].endswith("serving")
    assert snap["live"]["image"].startswith("api:")


def test_api_endpoints(monkeypatch):
    monkeypatch.setenv("PORTAL_JENKINS_URL", "https://jenkins.example/")
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/links").json()["jenkins"] == "https://jenkins.example"
    d = client.get("/api/pipeline").json()
    assert d["source"] == "mock" and d["changes"]
    ci = [s for c in d["changes"] for s in c["steps"] if s["key"] == "ci" and s["status"] != "skipped"]
    assert ci and all(s["url"] == "https://jenkins.example" for s in ci)
    page = client.get("/")
    assert page.status_code == 200 and "Delivery pipeline" in page.text


def test_unknown_source_is_501(monkeypatch):
    monkeypatch.setenv("PORTAL_SOURCE", "jenkins")
    assert TestClient(app).get("/api/pipeline").status_code == 501
