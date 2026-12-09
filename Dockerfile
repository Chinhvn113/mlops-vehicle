# syntax=docker/dockerfile:1.7
# Serving image: FastAPI + ONNX Runtime (CPU). No torch. Model artifacts are baked in at build time.
# Debian 13 (trixie): bookworm carries 2 CRITICAL CVEs without a fix (zlib CVE-2023-45853, sqlite CVE-2025-7458)
# and Harbor project `mlops` blocks pulls of images with any CRITICAL finding.
FROM python:3.11.18-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements/serve.txt requirements/serve.txt
RUN pip install -r requirements/serve.txt \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app

COPY app/ app/
COPY modules/ modules/

ARG ACTIVE_MODULE=vehicle_yolo11n
ARG MODEL_VERSION=unknown
ARG GIT_SHA=unknown
# Artifacts fetched from MLflow (ml/pipeline/fetch_model.py) into models/<module>/
COPY models/${ACTIVE_MODULE}/ /app/model/

ENV ACTIVE_MODULE=${ACTIVE_MODULE} \
    MODEL_VERSION=${MODEL_VERSION} \
    GIT_SHA=${GIT_SHA} \
    MODEL_DIR=/app/model

LABEL org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      io.mlops.module="${ACTIVE_MODULE}" \
      io.mlops.model-version="${MODEL_VERSION}"

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
