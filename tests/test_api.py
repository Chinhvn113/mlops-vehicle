import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from modules.base import ModuleSpec
from modules.dummy.testing import make_test_artifacts

KEY = "test-key"


def _jpeg(size=(320, 240), color=(100, 120, 140)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    make_test_artifacts(tmp_path, ModuleSpec.load("dummy"))
    monkeypatch.setenv("ACTIVE_MODULE", "dummy")
    monkeypatch.setenv("MODEL_VERSION", "3")
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setenv("MAX_UPLOAD_BYTES", str(200_000))
    with TestClient(app) as c:
        yield c


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready")
    assert r.status_code == 200
    # /ready says which code (git sha) serves which model, "unknown" outside an image build
    assert r.json() == {"module": "dummy", "model_version": "3", "git_sha": "unknown", "ready": True}


def test_predict_requires_key(client):
    files = {"file": ("a.jpg", _jpeg(), "image/jpeg")}
    assert client.post("/predict", files=files).status_code == 401
    assert client.post("/predict", files=files, headers={"X-API-Key": "nope"}).status_code == 401


def test_predict_ok(client):
    r = client.post("/predict", files={"file": ("a.jpg", _jpeg(), "image/jpeg")}, headers={"X-API-Key": KEY})
    assert r.status_code == 200
    body = r.json()
    assert body["module"] == "dummy" and body["model_version"] == "3"
    assert body["detections"][0]["label"] == "car"


def test_predict_too_large(client):
    big = b"\xff" * 300_000
    r = client.post("/predict", files={"file": ("a.jpg", big, "image/jpeg")}, headers={"X-API-Key": KEY})
    assert r.status_code == 413


def test_predict_not_an_image(client):
    r = client.post("/predict", files={"file": ("a.txt", b"hello", "text/plain")}, headers={"X-API-Key": KEY})
    assert r.status_code == 415


def test_metrics_exposed(client):
    client.post("/predict", files={"file": ("a.jpg", _jpeg(), "image/jpeg")}, headers={"X-API-Key": KEY})
    text = client.get("/metrics").text
    for name in [
        "api_requests_total",
        "model_predictions_total",
        "model_top_confidence_bucket",
        "input_image_brightness_bucket",
        'model_info{model_version="3",module="dummy"}',
        "model_ready 1.0",
    ]:
        assert name in text


def test_upload_page(client):
    r = client.get("/")
    assert r.status_code == 200 and "<form" in r.text


def test_demo_page(client):
    r = client.get("/demo")
    assert r.status_code == 200 and 'fetch("predict"' in r.text


def test_ready_reports_load_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("ACTIVE_MODULE", "vehicle_yolo11n")
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("API_KEY", KEY)
    with TestClient(app) as c:
        r = c.get("/ready")
        assert r.status_code == 503 and r.json()["ready"] is False
        assert c.get("/health").status_code == 200
