"""Phase 6 config: copies the Helm chart needs stay identical to their sources; wiring is consistent."""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "deploy" / "helm" / "monitoring" / "files"


def test_chart_copies_match_sources():
    assert (CHART / "dispatcher.py").read_bytes() == (ROOT / "deploy/dispatcher/dispatcher.py").read_bytes()
    assert (CHART / "mlops.json").read_bytes() == (ROOT / "deploy/grafana/dashboards/mlops.json").read_bytes()


def test_dashboard_uses_the_provisioned_datasource():
    grafana = yaml.safe_load((ROOT / "deploy/monitoring/grafana.yaml").read_text(encoding="utf-8"))
    uid = grafana["datasources"]["datasources.yaml"]["datasources"][0]["uid"]
    dashboard = json.loads((CHART / "mlops.json").read_text(encoding="utf-8"))
    used = {p["datasource"]["uid"] for p in dashboard["panels"] if "datasource" in p}
    assert used == {uid}


def test_alerts_route_drift_to_the_dispatcher():
    prom = yaml.safe_load((ROOT / "deploy/monitoring/prometheus.yaml").read_text(encoding="utf-8"))
    groups = prom["serverFiles"]["alerting_rules.yml"]["groups"]
    rules = [r for g in groups for r in g["rules"] if "alert" in r]
    drift = {r["alert"] for r in rules if r["labels"]["severity"] == "drift"}
    assert drift == {
        "InputDriftDark",
        "InputDriftBlurry",
        "PredictionDriftEmpty",
        "PredictionDriftLowConfidence",
    }
    am = prom["alertmanager"]["config"]
    route = next(r for r in am["route"]["routes"] if r["matchers"] == ['severity="drift"'])
    receiver = next(r for r in am["receivers"] if r["name"] == route["receiver"])
    assert receiver["webhook_configs"][0]["url"].endswith("/drift")
