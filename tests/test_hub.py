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
