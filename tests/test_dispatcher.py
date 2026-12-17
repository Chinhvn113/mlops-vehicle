"""Drift dispatcher (deploy/dispatcher/dispatcher.py): cooldown, token, firing vs resolved."""

import importlib.util
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "deploy" / "dispatcher" / "dispatcher.py"


@pytest.fixture
def disp(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_REPO", "owner/repo")
    monkeypatch.setenv("GITHUB_DISPATCH_TOKEN", "test-token")
    monkeypatch.setenv("COOLDOWN_HOURS", "6")
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    spec = importlib.util.spec_from_file_location("dispatcher_under_test", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeResponse:
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def calls(monkeypatch):
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append(req)
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return sent


def test_sends_repository_dispatch_and_starts_cooldown(disp, calls):
    result = disp.dispatch(["InputDriftDark"])
    assert "HTTP 204" in result
    (req,) = calls
    assert req.full_url == "https://api.github.com/repos/owner/repo/dispatches"
    assert req.get_method() == "POST"
    assert req.get_header("Authorization") == "Bearer test-token"
    assert json.loads(req.data) == {"event_type": "drift", "client_payload": {"alerts": ["InputDriftDark"]}}
    assert disp.STATE.exists()
    assert disp.in_cooldown() > 5.9 * 3600


def test_second_alert_within_cooldown_does_not_retrain(disp, calls):
    disp.dispatch(["InputDriftDark"])
    result = disp.dispatch(["InputDriftBlurry"])
    assert result.startswith("cooldown:")
    assert len(calls) == 1


def test_dispatches_again_after_cooldown(disp, calls):
    disp.STATE.write_text(str(time.time() - 7 * 3600))
    assert disp.in_cooldown() == 0
    disp.dispatch(["InputDriftDark"])
    assert len(calls) == 1


def test_corrupt_state_file_is_not_a_cooldown(disp):
    disp.STATE.write_text("not a timestamp")
    assert disp.in_cooldown() == 0


def test_missing_token_only_logs(disp, calls, monkeypatch):
    monkeypatch.setattr(disp, "TOKEN", "")
    assert "not set" in disp.dispatch(["InputDriftDark"])
    assert calls == []
    assert not disp.STATE.exists()


def test_github_error_keeps_no_cooldown(disp, monkeypatch):
    def failing(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", failing)
    assert "error 401" in disp.dispatch(["InputDriftDark"])
    assert not disp.STATE.exists()  # the next alert retries


@pytest.fixture
def server(disp, monkeypatch):
    seen = []
    monkeypatch.setattr(disp, "dispatch", lambda alerts: seen.append(alerts) or "sent")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), disp.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", seen
    httpd.shutdown()
    httpd.server_close()


def post(url, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310 (local test server)
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def alert(name, status):
    return {"status": status, "labels": {"alertname": name, "severity": "drift"}}


def test_firing_drift_alerts_trigger_once_with_unique_names(server):
    url, seen = server
    payload = {
        "alerts": [
            alert("PredictionDriftEmpty", "firing"),
            alert("InputDriftDark", "firing"),
            alert("InputDriftDark", "firing"),
            alert("InputDriftBlurry", "resolved"),
        ]
    }
    assert post(url + "/drift", payload) == (200, "sent")
    assert seen == [["InputDriftDark", "PredictionDriftEmpty"]]


def test_resolved_only_and_log_route_never_trigger(server):
    url, seen = server
    assert post(url + "/drift", {"alerts": [alert("InputDriftDark", "resolved")]}) == (200, "logged")
    assert post(url + "/log", {"alerts": [alert("ApiDown", "firing")]}) == (200, "logged")
    assert seen == []


def test_bad_requests(server):
    url, seen = server
    assert post(url + "/drift", b"{not json") == (400, "bad json")
    assert post(url + "/other", {"alerts": []})[0] == 404
    with urllib.request.urlopen(url + "/health", timeout=5) as resp:  # noqa: S310
        assert resp.read() == b"ok"
    assert seen == []
