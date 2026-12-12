"""Portal: tool links + delivery pipeline view.

Local: ``make portal`` -> http://localhost:8090 (mock data). In the cluster: ``PORTAL_SOURCE=live``
(chart ``deploy/helm/portal``), reading GitHub, MLflow, Argo CD and the API.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from portal.pipeline import snapshot

STATIC = Path(__file__).parent / "static"
TOOLS = ["jenkins", "harbor", "argocd", "mlflow", "grafana", "api", "github"]

app = FastAPI(title="MLOps portal", docs_url=None, redoc_url=None)


def tool_links() -> dict[str, str]:
    """Base URLs from env (PORTAL_<TOOL>_URL, e.g. in .env); empty when not configured."""
    return {t: os.environ.get(f"PORTAL_{t.upper()}_URL", "").rstrip("/") for t in TOOLS}


def stage_links(tools: dict[str, str]) -> dict[str, str]:
    return {
        "ci": tools["github"],
        "ct": tools["github"],
        "registry": tools["mlflow"],
        "release_pr": tools["github"],
        "image": tools["harbor"],
        "deploy_pr": tools["github"],
        "deploy": tools["argocd"],
        "live": tools["api"],
        "source": tools["github"],
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "pipeline.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/links")
def links() -> dict[str, str]:
    return tool_links()


@app.get("/api/pipeline")
def pipeline() -> dict:
    try:
        return snapshot(os.environ.get("PORTAL_SOURCE", "mock"), stage_links(tool_links()))
    except ValueError as e:
        raise HTTPException(status_code=501, detail=str(e)) from e
