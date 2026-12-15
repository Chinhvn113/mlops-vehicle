"""Local hub: safety rules (local only, X-Hub header, secret whitelist) without touching AWS."""

import json

import pytest
from fastapi.testclient import TestClient

from hub import app as hub


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("HUB_CI_DOMAIN", "ci.example")
    monkeypatch.setenv("HUB_K8S_DOMAIN", "k8s.example")
    monkeypatch.setenv("HUB_INSTANCES", json.dumps({"ci": "i-1", "k8s": "i-2"}))
    hub.infra.cache_clear()
    hub._secrets.clear()
    calls = []

    def fake_aws(*args):
        calls.append(args)
        if args[:2] == ("ssm", "get-parameter"):
            return {"Parameter": {"Value": "s3cret\n"}}
        if args[:2] == ("ec2", "describe-instances"):
            return {"Reservations": [{"Instances": [{"InstanceId": "i-1", "State": {"Name": "running"}}]}]}
        return {}

    monkeypatch.setattr(hub, "aws", fake_aws)
    c = TestClient(hub.app, base_url="http://127.0.0.1:8095")
    c.calls = calls
    yield c
    hub.infra.cache_clear()


def test_config_lists_every_service(client):
    c = client.get("/api/config").json()
    ids = {s["id"] for s in c["services"]}
    assert {"portal", "api", "mlflow", "argocd", "grafana", "harbor", "jenkins", "github"} <= ids
    portal = next(s for s in c["services"] if s["id"] == "portal")
    assert portal["url"] == "https://portal.k8s.example"
    assert "auth" not in portal


def test_rejects_foreign_host(client):
    r = client.get("/api/config", headers={"host": "evil.example"})
    assert r.status_code == 403


def test_secret_needs_header_and_whitelist(client):
    assert client.get("/api/secret/api_key").status_code == 403
    assert client.get("/api/secret/nope", headers={"X-Hub": "1"}).status_code == 404
    r = client.get("/api/secret/api_key", headers={"X-Hub": "1"})
    assert r.json() == {"value": "s3cret"}
    assert client.calls[-1][-1] == "/mlops/api_key"


def test_ec2_actions(client):
    assert client.post("/api/ec2/start").status_code == 403
    assert client.post("/api/ec2/reboot", headers={"X-Hub": "1"}).status_code == 404
    r = client.post("/api/ec2/stop", headers={"X-Hub": "1"})
    assert r.status_code == 200
    assert ("ec2", "stop-instances", "--instance-ids", "i-1", "i-2") in client.calls
    assert r.json()[1] == {"name": "k8s", "id": "i-2", "state": "unknown"}


def test_flow_page_and_api(client, monkeypatch):
    assert "api/flow" in client.get("/flow").text
    hub._cache.clear()
    monkeypatch.setattr(hub, "terraform_resources", lambda: ["aws_vpc.main", 'aws_instance.node["ci"]'])
    monkeypatch.setattr(hub, "service_status", lambda: [{"id": "api", "code": 200, "ms": 5}])
    monkeypatch.setattr(hub, "argocd_apps", lambda: [{"name": "api", "sync": "Synced", "health": "Healthy"}])
    monkeypatch.setattr(hub, "bot_prs", lambda: {"release": {}, "deploy": {}})
    monkeypatch.setattr(hub, "models", lambda: [])
    monkeypatch.setattr(hub, "http_json", lambda url, auth="": {"ready": True})

    monkeypatch.setattr(hub, "jenkins_build", lambda: {"status": "SUCCESS", "stages": []})
    monkeypatch.setattr(hub, "harbor_artifacts", lambda: [{"tags": ["abc"], "critical": 0}])

    def fake_run(workflow, n=1):
        if workflow == "ct.yml":
            raise RuntimeError("gh down")
        return {"id": 1, "jobs": []}

    monkeypatch.setattr(hub, "latest_run", fake_run)
    d = client.get("/api/flow").json()
    assert d["terraform"] == ["aws_vpc.main", 'aws_instance.node["ci"]']
    assert d["ci"] == {"id": 1, "jobs": []}
    assert d["ct"] == {"error": "gh down"}  # one broken source does not fail the page
    assert d["argocd"][0]["health"] == "Healthy"
    assert d["hosts"]["k8s"]["services"]
    assert d["jenkins"]["status"] == "SUCCESS" and d["harbor"][0]["critical"] == 0
    assert d["ansible"] == {}  # no HUB_ANSIBLE_LOG
    hub._cache.clear()


def test_ansible_status_reads_log(tmp_path, monkeypatch):
    log = tmp_path / "a.log"
    log.write_text(
        "PLAY [Base] ***\nTASK [common : Swap] ***\nok: [node_ci]\nTASK [k3s : Install] ***\n"
        "PLAY RECAP ***\nnode_ci   : ok=40 changed=12 unreachable=0 failed=0\n"
    )
    monkeypatch.setenv("HUB_ANSIBLE_LOG", str(log))
    st = hub.ansible_status()
    assert st["tasks"] == 2 and st["current"] == "k3s : Install" and st["done"]
    assert st["recap"] == ["node_ci : ok=40 changed=12 unreachable=0 failed=0"]


def test_job_view_drops_runner_boilerplate():
    job = {
        "name": "quality",
        "status": "completed",
        "conclusion": "success",
        "steps": [
            {"name": "Set up job", "status": "completed", "conclusion": "success"},
            {"name": "Lint", "status": "completed", "conclusion": "success"},
            {"name": "Post Run actions/checkout", "status": "completed", "conclusion": "success"},
        ],
    }
    assert [s["name"] for s in hub.job_view(job)["steps"]] == ["Lint"]
    assert hub.step_name("Run python -m x" + "y" * 60).endswith("…")


def test_ci_runs_of_prs_into_the_flow_branch():
    pr = {"head_branch": "data/x", "pull_requests": [{"base": {"ref": "demo/live"}}]}
    other = {"head_branch": "feat/y", "pull_requests": [{"base": {"ref": "main"}}]}
    assert hub.belongs(pr, "demo/live") and not hub.belongs(other, "demo/live")
    assert hub.belongs({"head_branch": "ct/m-v2", "pull_requests": []}, "demo/live")
