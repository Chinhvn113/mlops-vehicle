# MLOps platform (CI / CD / CT) on AWS Academy — demo: vehicle detection with YOLO11n

The focus is the **process**. The AI module is a plug-in: it can be replaced without
changing the API, the infrastructure or the pipelines (see `modules/base.py`).

```mermaid
flowchart LR
  dev[git push / PR] --> CI[CI: ruff, pytest, contract tests,<br/>train smoke, terraform validate,<br/>image + integration test, Trivy, gitleaks]
  trig[manifest / params / module change<br/>weekly schedule · manual · drift] --> CT[CT: data → validate → train →<br/>evaluate → export → register → gate]
  CT -->|challenger / champion| MLF[(MLflow on EC2<br/>artifacts on S3)]
  CT -->|gate passed| PR[PR: deploy/release.env MODEL_VERSION]
  PR -->|merge| BR[build-release: fetch model → build →<br/>test → push GHCR :sha]
  BR -->|approval: environment production| REL[branch release<br/>deploy/release.lock]
  REL -->|systemd timer, 2 min| EC2[EC2: pull → compose up →<br/>smoke test → rollback on failure]
  EC2 --> API[FastAPI + ONNX Runtime] --> PROM[Prometheus] --> GRAF[Grafana]
  PROM -->|drift alert| AM[Alertmanager → dispatcher] -->|repository_dispatch, cooldown| CT
```

| Concern | Tool |
|---|---|
| CI, CT, build | GitHub Actions (GitHub-hosted runners) |
| Registry | GHCR (`ghcr.io/<owner>/<repo>:<git sha>`) |
| CD | Pull-based: systemd timer on EC2 follows branch `release` |
| Runtime | Docker Compose on one EC2 `t3.large` |
| IaC | Terraform (VPC, SG 80/443 only, EC2, EIP, S3) — no IAM, uses `LabInstanceProfile` |
| Tracking / registry | MLflow 3 (SQLite on volume, artifacts proxied to S3), aliases `champion` / `challenger` |
| Monitoring | Prometheus + Alertmanager + Grafana + node-exporter |
| HTTPS / auth | Caddy (ACME on `*.<eip>.sslip.io`), basic auth on MLflow, API key on `/predict` |
| Model | YOLO11n fine-tuned on 5 vehicle classes, served with ONNX Runtime CPU |

## Repository layout

```
app/                 FastAPI service (/predict /health /ready /metrics, upload page)
modules/base.py      module contract; modules/<name>/{module.yaml,train,evaluate,export,predictor,testing}.py
modules/vehicle_yolo11n, modules/dummy
ml/data/             dataset build (from data/manifest.json) + validation
ml/pipeline/         CT pipeline (ct.py), quality gate (gate.py), fetch_model.py
data/manifest.json   500 COCO val2017 images: id, split, sha256, YOLO labels (committed)
data/pool.json       reserved batches to simulate new data
infra/               Terraform
deploy/              production compose, Caddy, Prometheus, Grafana, deploy/backup scripts, systemd
.github/workflows/   ci.yml, ct.yml, build-release.yml
docs/                DECISIONS.md, RUNBOOK.md, REPORT_OUTLINE.md
```

## Quick start (local)

```bash
make setup                      # installs tools if missing + .venv (scripts/setup.ps1 | setup.sh)
cp .env.example .env            # set API_KEY
make lint test                  # ruff + pytest (unit, contract, API)
make data                       # rebuild dataset from data/manifest.json
make train                      # CT pipeline with local MLflow (sqlite:///mlflow.db)
make fetch-model VERSION=@champion
make up && make smoke           # API on http://localhost:8000
make dummy-model && make up ACTIVE_MODULE=dummy   # swap module, no core change
make monitor-up                 # + Prometheus :9090, Grafana :3000 (GRAFANA_ADMIN_PASSWORD in .env)
make demo-drift                 # dark images -> InputDriftDark after ~2 min
make alerts-test                # promtool check + unit tests of the alert rules (Docker)
```

## Swapping the AI module

1. Create `modules/<new>/` implementing the contract (copy `modules/dummy`). `pytest tests/test_contract.py` must pass.
2. Run CT for it: *Actions → CT → Run workflow → module=<new>*. It registers `<new>` in MLflow; a different task means a new baseline (no comparison with the old champion).
3. Open a PR setting `ACTIVE_MODULE=<new>` and `MODEL_VERSION=<n>` in `deploy/release.env`. Merge → build → approve → deployed. Nothing in `app/`, `infra/`, workflows or dashboards changes.

## Dataset

Images and annotations come from **COCO 2017 val** (<https://cocodataset.org>). COCO annotations
are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); the images are
from Flickr and remain under their individual licences listed in the COCO annotation files
(see the [COCO terms of use](https://cocodataset.org/#termsofuse)). This repository commits only
image IDs, hashes and derived bounding boxes; images are downloaded from the COCO servers at
build time. Classes kept: bicycle, car, motorcycle, bus, truck.

Demo videos (`make videos`, not used for training): ~20 min of road-traffic clips from
Wikimedia Commons, CC0 / public domain / CC BY / CC BY-SA only, listed in `data/videos.json`
with author and licence; `datasets/videos/ATTRIBUTION.md` is written on download.

## Licence

AGPL-3.0, because the project uses [Ultralytics](https://github.com/ultralytics/ultralytics) (AGPL-3.0).

Operator hub (one local page for machines, every service, pipeline, models and a predict box): `make hub` → <http://127.0.0.1:8095> (needs the lab credentials).

Operations: see [docs/RUNBOOK.md](docs/RUNBOOK.md). Design decisions and measured numbers: [docs/DECISIONS.md](docs/DECISIONS.md).
