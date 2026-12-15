"""Serving API. Knows only the module contract in modules/base.py."""

from __future__ import annotations

import hmac
import io
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image, UnidentifiedImageError
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.concurrency import run_in_threadpool

from app import metrics as m
from app.config import Settings
from modules.base import BasePredictor
from modules.registry import load_predictor

log = logging.getLogger("api")
STATIC = Path(__file__).parent / "static"
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


class State:
    settings: Settings
    predictor: BasePredictor | None = None
    load_error: str | None = None


state = State()


@asynccontextmanager
async def lifespan(app: FastAPI):
    state.settings = Settings.from_env()
    s = state.settings
    try:
        state.predictor = load_predictor(s.active_module, s.model_dir, s.model_version)
        state.load_error = None
        m.MODEL_READY.set(1)
        log.info("loaded module=%s version=%s", s.active_module, s.model_version)
    except Exception as exc:  # keep process alive so /health and /metrics work; /ready says why
        state.predictor, state.load_error = None, f"{type(exc).__name__}: {exc}"
        m.MODEL_READY.set(0)
        log.exception("model load failed")
    m.MODEL_INFO.labels(module=s.active_module, model_version=s.model_version).set(1)
    yield


app = FastAPI(title="MLOps inference API", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    path = request.url.path
    endpoint = path if path in {"/predict", "/health", "/ready", "/", "/demo"} else "other"
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        if request.url.path != "/metrics":
            m.REQUESTS.labels(endpoint=endpoint, method=request.method, status=str(status)).inc()
            m.REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.perf_counter() - start)


def _image_stats(image: Image.Image) -> tuple[float, float]:
    grey = np.asarray(image.convert("L").resize((128, 128)), dtype=np.float32)
    brightness = float(grey.mean() / 255.0)
    sharpness = float(np.abs(np.diff(grey, axis=0)).mean() + np.abs(np.diff(grey, axis=1)).mean()) / 2
    return brightness, sharpness


def _check_key(x_api_key: str | None) -> None:
    expected = state.settings.api_key
    if not expected:
        raise HTTPException(503, "API_KEY not configured on server")
    if not x_api_key or not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "invalid or missing X-API-Key")


@app.post("/predict")
async def predict(
    request: Request,
    file: UploadFile = File(...),
    x_api_key: str | None = Header(default=None),
):
    _check_key(x_api_key)
    limit = state.settings.max_upload_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit + 1024 * 64:
        raise HTTPException(413, f"upload larger than {limit} bytes")
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"upload larger than {limit} bytes")
    if state.predictor is None:
        raise HTTPException(503, f"model not ready: {state.load_error}")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(415, "file is not a supported image") from exc

    image = image.convert("RGB")
    result = await run_in_threadpool(state.predictor.predict, image)

    brightness, sharpness = _image_stats(image)
    m.IMAGE_BRIGHTNESS.observe(brightness)
    m.IMAGE_SHARPNESS.observe(sharpness)
    m.PREDICTIONS.inc()
    m.INFERENCE_LATENCY.observe(result["latency_ms"] / 1000.0)
    detections = result["detections"]
    if not detections:
        m.EMPTY_PREDICTIONS.inc()
    m.TOP_CONFIDENCE.observe(max((d["confidence"] for d in detections), default=0.0))
    for d in detections:
        m.DETECTIONS.labels(label=d["label"]).inc()
    return result


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    s = state.settings
    body = {"module": s.active_module, "model_version": s.model_version, "git_sha": s.git_sha}
    if state.predictor is None or not state.predictor.ready:
        return JSONResponse({**body, "ready": False, "error": state.load_error}, status_code=503)
    return {**body, "ready": True}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/demo")
def demo():
    """Live demo: images or video frames to /predict, with drift simulation (same origin, no CORS)."""
    return FileResponse(STATIC / "demo.html")
