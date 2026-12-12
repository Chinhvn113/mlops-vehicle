"""Generate deploy/grafana/dashboards/mlops.json (keeps the dashboard reviewable as code)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deploy" / "grafana" / "dashboards" / "mlops.json"
# k3s (Phase 6): the monitoring chart ships the same JSON as a ConfigMap (Helm reads files in the chart only).
COPIES = [ROOT / "deploy" / "helm" / "monitoring" / "files" / "mlops.json"]
DS = {"type": "prometheus", "uid": "prometheus"}

_id = 0


def panel(title, exprs, x, y, w=8, h=7, kind="timeseries", unit=None, legend=None, opts=None, overrides=None):
    global _id
    _id += 1
    targets = [
        {
            "datasource": DS,
            "expr": e,
            "legendFormat": (legend[i] if legend else "__auto"),
            "refId": chr(65 + i),
        }
        for i, e in enumerate(exprs)
    ]
    p = {
        "id": _id,
        "type": kind,
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": targets,
        "fieldConfig": {"defaults": {"unit": unit} if unit else {}, "overrides": overrides or []},
        "options": opts or {},
    }
    return p


def stat(title, expr, x, y, w=4, h=4, unit=None, legend=None, text_mode="value"):
    return panel(
        title,
        [expr],
        x,
        y,
        w,
        h,
        kind="stat",
        unit=unit,
        legend=[legend] if legend else None,
        opts={
            "textMode": text_mode,
            "colorMode": "none",
            "graphMode": "none",
            "reduceOptions": {"calcs": ["lastNotNull"]},
        },
    )


PREDICT = 'endpoint="/predict"'
panels = [
    stat("Module", "max by (module) (model_info)", 0, 0, legend="{{module}}", text_mode="name"),
    stat(
        "Model version",
        "max by (model_version) (model_info)",
        4,
        0,
        legend="v{{model_version}}",
        text_mode="name",
    ),
    stat("Model ready", "max(model_ready)", 8, 0),
    stat("Requests / min", f"sum(rate(api_requests_total{{{PREDICT}}}[5m])) * 60", 12, 0, unit="short"),
    stat(
        "Error rate (5m)",
        f'sum(rate(api_requests_total{{{PREDICT},status=~"5.."}}[5m])) / clamp_min(sum(rate(api_requests_total{{{PREDICT}}}[5m])), 1e-9)',
        16,
        0,
        unit="percentunit",
    ),
    stat(
        "p95 latency (5m)",
        f"histogram_quantile(0.95, sum by (le) (rate(api_request_latency_seconds_bucket{{{PREDICT}}}[5m])))",
        20,
        0,
        unit="s",
    ),
    panel(
        "Requests by status",
        ['sum by (status) (rate(api_requests_total{endpoint="/predict"}[5m]))'],
        0,
        4,
        legend=["{{status}}"],
        unit="reqps",
    ),
    panel(
        "Latency p50 / p95 / p99",
        [
            f"histogram_quantile({q}, sum by (le) (rate(api_request_latency_seconds_bucket{{{PREDICT}}}[5m])))"
            for q in (0.5, 0.95, 0.99)
        ],
        8,
        4,
        legend=["p50", "p95", "p99"],
        unit="s",
    ),
    panel(
        "Model version over time",
        ["max by (module, model_version) (model_info)"],
        16,
        4,
        legend=["{{module}} v{{model_version}}"],
    ),
    panel(
        "Mean top confidence",
        ["rate(model_top_confidence_sum[10m]) / rate(model_top_confidence_count[10m])"],
        0,
        11,
        legend=["mean top confidence"],
        unit="percentunit",
    ),
    panel(
        "Images without detection",
        [
            "increase(model_empty_predictions_total[10m]) / clamp_min(increase(model_predictions_total[10m]), 1)"
        ],
        8,
        11,
        legend=["empty ratio (10m)"],
        unit="percentunit",
    ),
    panel(
        "Input brightness / sharpness (drift signals)",
        [
            "rate(input_image_brightness_sum[10m]) / rate(input_image_brightness_count[10m])",
            "rate(input_image_sharpness_sum[10m]) / rate(input_image_sharpness_count[10m]) / 50",
        ],
        16,
        11,
        legend=["brightness (0-1)", "sharpness / 50"],
    ),
    panel(
        "Detections by label",
        ["sum by (label) (rate(model_detections_total[5m]))"],
        0,
        18,
        legend=["{{label}}"],
        unit="short",
    ),
    panel(
        "CPU / RAM",
        [
            '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))',
            "1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes",
        ],
        8,
        18,
        legend=["CPU", "RAM"],
        unit="percentunit",
    ),
    panel(
        "Disk used (/)",
        [
            '1 - node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes{mountpoint="/",fstype!~"tmpfs|overlay"}'
        ],
        16,
        18,
        legend=["disk used"],
        unit="percentunit",
    ),
    panel(
        "Firing alerts",
        ['ALERTS{alertstate="firing"}'],
        0,
        25,
        w=24,
        h=6,
        kind="table",
        opts={"showHeader": True},
    ),
]

dashboard = {
    "uid": "mlops-overview",
    "title": "MLOps - inference overview",
    "tags": ["mlops"],
    "timezone": "browser",
    "schemaVersion": 41,
    "refresh": "30s",
    "time": {"from": "now-3h", "to": "now"},
    "panels": panels,
}

if __name__ == "__main__":
    for out in [OUT, *COPIES]:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(dashboard, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out}")
