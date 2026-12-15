"""Continuous-training pipeline, generic over modules.

check MLflow -> train -> export -> evaluate -> register version as ``challenger`` -> gate
-> (passed) alias ``champion``. With ``--compare-production`` the model that deploy/release.env
serves is evaluated on the same test set too, and the challenger must beat it. Writes a JSON
summary (``--result``) that the CT workflow uses to open the release PR.
Exit code: 0 = ran (passed or rejected), 1 = error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import asdict
from pathlib import Path

from ml.pipeline.gate import evaluate_gate
from modules.base import ModuleSpec
from modules.registry import training_parts

ROOT = Path(__file__).resolve().parents[2]
CHAMPION, CHALLENGER = "champion", "challenger"


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}")


def check_mlflow(uri: str, timeout: float = 10.0) -> None:
    """Fail fast with a clear message when the remote server (EC2) is down."""
    if not uri.startswith("http"):
        return
    req = urllib.request.Request(uri.rstrip("/") + "/health")  # noqa: S310 (http(s) checked above)
    user, pwd = os.environ.get("MLFLOW_TRACKING_USERNAME"), os.environ.get("MLFLOW_TRACKING_PASSWORD")
    if user and pwd:
        import base64

        req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (uri from trusted config)
            if resp.status != 200:
                raise RuntimeError(f"status {resp.status}")
    except Exception as exc:
        sys.exit(
            f"MLflow at {uri} is not reachable ({exc}). The EC2 instance is probably stopped "
            "(lab session ended). Start the lab / instance and re-run the workflow."
        )


def test_set_hash(manifest_path: Path) -> str:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # The variant is part of the identity only when not "normal", so existing hashes stay valid.
    test = sorted(
        (e["id"], e["sha256"], *([e["variant"]] if e.get("variant", "normal") != "normal" else []))
        for e in manifest["images"]
        if e["split"] == "test"
    )
    return hashlib.sha256(json.dumps(test).encode()).hexdigest()[:16]


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return os.environ.get("GITHUB_SHA", "unknown")


def champion_info(client, name: str) -> tuple[str | None, dict[str, float] | None, dict[str, str]]:
    from mlflow.exceptions import MlflowException

    try:
        mv = client.get_model_version_by_alias(name, CHAMPION)
    except MlflowException:
        return None, None, {}
    run = client.get_run(mv.run_id)
    return mv.version, dict(run.data.metrics), dict(mv.tags)


def production_model() -> tuple[str, str]:
    env = dict(
        line.split("=", 1)
        for line in (ROOT / "deploy" / "release.env").read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.startswith("#")
    )
    return env["ACTIVE_MODULE"].strip(), env["MODEL_VERSION"].strip()


def evaluate_production(data_dir: Path, work: Path) -> tuple[str, str, dict[str, float]]:
    """Benchmark the served model (module + version from deploy/release.env) on this test set."""
    from ml.pipeline.fetch_model import fetch

    module, version = production_model()
    model_dir = fetch(module, version, work / "production")
    metrics = training_parts(module)[1].evaluate(model_dir, data_dir, ModuleSpec.load(module))
    print(f"production {module} v{version} on this test set: {json.dumps(metrics)}", flush=True)
    return module, version, metrics


def run(args: argparse.Namespace) -> dict:
    import mlflow
    from mlflow import MlflowClient

    uri = tracking_uri()
    check_mlflow(uri)
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(f"ct-{args.module}")
    client = MlflowClient()

    spec = ModuleSpec.load(args.module)
    params = {**spec.train_params, **json.loads(args.params or "{}")}
    train_mod, eval_mod, export_mod = training_parts(args.module)
    data_dir = Path(args.data)
    manifest_path = Path(args.manifest)
    tset = test_set_hash(manifest_path)

    if not any(m.name == spec.name for m in client.search_registered_models(f"name = '{spec.name}'")):
        client.create_registered_model(spec.name, description=f"{spec.task}: {', '.join(spec.labels)}")

    work = Path(tempfile.mkdtemp(prefix="ct-"))
    try:
        with mlflow.start_run(run_name=f"{spec.name}-{git_sha()[:7]}") as active:
            mlflow.set_tags(
                {
                    "module": spec.name,
                    "task": spec.task,
                    "git_sha": git_sha(),
                    "trigger": os.environ.get("CT_TRIGGER", "manual"),
                    "test_set_hash": tset,
                    "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                }
            )
            mlflow.log_params(params)
            mlflow.log_artifact(str(manifest_path), "data")

            weights = train_mod.train(data_dir, work / "train", params)
            model_dir = work / "model"
            export_mod.export(weights, model_dir, spec)
            shutil.copyfile(ROOT / "modules" / spec.name / "module.yaml", model_dir / "module.yaml")
            metrics = eval_mod.evaluate(model_dir, data_dir, spec)
            shutil.rmtree(model_dir / "_val", ignore_errors=True)
            mlflow.log_metrics(metrics)
            mlflow.log_artifacts(str(model_dir), "model")
            prod = None
            if args.compare_production:
                prod_module, prod_version, prod = evaluate_production(data_dir, work)
                mlflow.log_metrics({f"production_{k}": v for k, v in prod.items()})
                mlflow.set_tags({"production_model": f"{prod_module} v{prod_version}"})
            artifact_uri = mlflow.get_artifact_uri("model")
            run_id = active.info.run_id

        mv = client.create_model_version(
            spec.name,
            source=artifact_uri,
            run_id=run_id,
            tags={"task": spec.task, "test_set_hash": tset, "git_sha": git_sha()},
        )
        version = mv.version
        client.set_registered_model_alias(spec.name, CHALLENGER, version)

        champ_version, champ_metrics, champ_tags = champion_info(client, spec.name)
        comparable = champ_tags.get("task") == spec.task and champ_tags.get("test_set_hash") == tset
        result = evaluate_gate(metrics, spec.gate, spec.primary_metric, champ_metrics, comparable, prod)

        client.set_model_version_tag(spec.name, version, "gate", "passed" if result.passed else "rejected")
        client.set_model_version_tag(spec.name, version, "gate_reasons", "; ".join(result.reasons) or "-")
        if result.passed:
            client.set_registered_model_alias(spec.name, CHAMPION, version)

        summary = {
            "module": spec.name,
            "version": version,
            "run_id": run_id,
            "metrics": metrics,
            "primary_metric": spec.primary_metric,
            "previous_champion": champ_version,
            "previous_champion_metrics": champ_metrics if comparable else None,
            "production": (
                {"module": prod_module, "version": prod_version, "metrics": prod}
                if prod is not None
                else None
            ),
            "gate": asdict(result),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print(json.dumps(summary, indent=2))
    if args.result:
        Path(args.result).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--module", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--manifest", default=str(ROOT / "data" / "manifest.json"))
    p.add_argument("--params", help="JSON overrides for train_params, e.g. '{\"epochs\": 1}'")
    p.add_argument("--result", help="write summary JSON here")
    p.add_argument(
        "--compare-production",
        action="store_true",
        help="benchmark the model in deploy/release.env on the same test set; the challenger must beat it",
    )
    run(p.parse_args(argv))


if __name__ == "__main__":
    main()
