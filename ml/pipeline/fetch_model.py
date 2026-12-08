"""Download a registered model version's artifacts from MLflow into a directory.

Used by build-release (bake the exact MODEL_VERSION into the image) and locally.
``--version`` accepts a number or an alias prefixed with ``@`` (e.g. ``@champion``).
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from ml.pipeline.ct import check_mlflow, tracking_uri


def fetch(module: str, version: str, out: Path) -> Path:
    import mlflow
    from mlflow import MlflowClient

    uri = tracking_uri()
    check_mlflow(uri)
    mlflow.set_tracking_uri(uri)
    client = MlflowClient()
    if version.startswith("@"):
        mv = client.get_model_version_by_alias(module, version[1:])
    else:
        mv = client.get_model_version(module, version)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    local = mlflow.artifacts.download_artifacts(
        run_id=mv.run_id, artifact_path="model", dst_path=str(out.parent / "_dl")
    )
    for item in Path(local).iterdir():
        shutil.move(str(item), out / item.name)
    shutil.rmtree(out.parent / "_dl", ignore_errors=True)
    (out / "VERSION").write_text(f"{module} {mv.version}\n", encoding="utf-8")
    print(f"fetched {module} v{mv.version} (run {mv.run_id}) -> {out}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--module", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--out", default="models/current")
    a = p.parse_args()
    fetch(a.module, a.version, Path(a.out))


if __name__ == "__main__":
    main()
