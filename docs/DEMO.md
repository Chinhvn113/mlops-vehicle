# Demo: DevOps + MLOps for the vehicle detector (15 min)

Everything below runs on the real platform; numbers are from the rehearsal on 2026-12-12
(`docs/DECISIONS.md`). Recorded version, every pipeline node explained with captions: [`docs/demo/`](demo/README.md).

Open these tabs before starting (logins in `docs/RUNBOOK.md`):

| Tab | URL | Shows |
|---|---|---|
| Portal | `https://portal.<k8s-domain>` | every change as one row: CI → CD, CT → gate → deploy |
| GitHub | `https://github.com/<repo>/pulls`, `/actions` | PRs, workflow runs |
| MLflow | `https://mlflow.<k8s-domain>` | model versions, metrics, aliases `champion` / `challenger` |
| Argo CD | `https://argocd.<k8s-domain>` | app `root` → `api`, `prometheus`, `grafana`, `monitoring` |
| Harbor | `https://harbor.<ci-domain>` | project `mlops`, repository `api`, Trivy results |
| Grafana | `https://grafana.<k8s-domain>` | dashboard *MLOps* (model version, latency, drift signals) |
| API | `https://api.<k8s-domain>` | upload page; `/ready` shows module + model version |

Before the demo: Start Lab, start both instances (`docs/RUNBOOK.md` §1), wait until every tab loads,
and check `/ready`. Each scenario is a PR; merging is the only manual action (it is the approval).

## 0. Architecture (1 min)

Two EC2 hosts provisioned by Terraform, configured by Ansible over SSM (no SSH):
`ci` = Jenkins, Harbor (+Trivy), Caddy; `k8s` = k3s with Argo CD, MLflow, the API, Prometheus/Grafana, the portal.
Pipelines run on GitHub Actions for now (Jenkins takes over later, #4). Production follows git:
Argo CD deploys whatever `deploy/helm/api/values-prod.yaml` on `main` says.

## 1. Predict (1 min)

Open the API tab, upload a street photo: boxes are drawn; the JSON shows `module` and `model_version`.
Portal header tiles show the same version and the image tag.

## 2. Code change → CI → CD (3 min)

1. Open a PR that changes serving code (any file under `app/`). CI runs: lint, unit + contract tests,
   1-epoch train smoke, image build + integration test, Trivy (fails on any CRITICAL, like Harbor), gitleaks.
2. Merge. *Build & release* fetches the released model from MLflow, builds the image, smoke-tests it,
   pushes `harbor.<ci-domain>/mlops/api:<git-sha>`, waits for Harbor's scan, then opens
   **`deploy: <module> v<N> (<sha>)`**.
3. Merge the deploy PR (= approval). Argo CD rolls out: `maxUnavailable: 0`, the old pod serves until the
   new one passes `/ready`. Portal row turns green column by column.

Safety shown on the way (rehearsed): an image with a CRITICAL CVE never gets a deploy PR (first release,
Debian 12 base, 2 CRITICAL); a broken image never takes traffic (old pod kept serving); rollback =
revert the deploy PR.

## 3. New data, good → CT → deploy (4 min)

```bash
git switch -c data/batch-01-normal
make data-batch VARIANT=normal        # next reserved batch (50 labelled images) into the test set
git commit -am "data: add batch-01 (50 images, normal)" && git push -u origin HEAD   # open PR, merge
```

- Merge starts **CT** on the active module: build dataset from the manifest → validate → train (pretrained:
  load) → export ONNX → evaluate on the test set → register in MLflow → **quality gate**
  (mAP50 ≥ 0.45, at most 0.02 below the champion on the same test set, p95 ≤ 300 ms).
- Rehearsal: `vehicle_yolo11n_coco` **v5, mAP50 0.494** on 125 images, p95 36 ms → **passed** (CT 2 min 16 s) →
  PR `release: vehicle_yolo11n_coco model v5` (metrics table in the PR body).
- Merge it → *Build & release* → deploy PR → merge → Argo CD → `/ready` = v5.
- MLflow: v5 has alias `champion`, tag `gate=passed`.

## 4. New data, bad → reject → retrain with a new method → deploy (5 min)

```bash
git switch -c data/batch-02-night
make data-batch VARIANT=night         # 50 low-light images (brightness x0.12 + sensor noise)
git commit -am "data: add batch-02 (50 images, low-light)" && git push -u origin HEAD   # open PR, merge
```

- CT evaluates the active model on the new data: **REJECTED** (rehearsal: `vehicle_yolo11n_coco` v6,
  mAP50 **0.396 < 0.45** on 175 images; CT run 1 min 40 s).
  Production is untouched: `/ready` still shows v5. Portal: the row stops at *CT · quality gate* (red).
- The CT job `retrain` starts CT again with the module's **fallback method** (`fallback:` in
  `modules/vehicle_yolo11n_coco/module.yaml` → `vehicle_yolo11s_coco`, a larger COCO-pretrained base).
- Rehearsal: the retrain run started 0 s after the rejection (`workflow_dispatch`, reason in the run title);
  `vehicle_yolo11s_coco` v1 **mAP50 0.525**, p95 63 ms → **passed** (2 min 1 s) →
  PR **`release: switch vehicle_yolo11n_coco -> vehicle_yolo11s_coco model v1`** (`release.env` changes both
  `ACTIVE_MODULE` and `MODEL_VERSION`).
- Merge → build → deploy PR → merge → Argo CD → `/ready` = `vehicle_yolo11s_coco` v1.
- Point out: yolo11m would pass on accuracy (0.535) but fails the latency gate (p95 341 ms > 300 ms).

## Measured timeline (rehearsal 2026-12-12, GitHub-hosted runners)

| Step | Scenario 1 (normal) | Scenario 2 (night) |
|---|---|---|
| CT (data PR merged → gate result) | 2 min 16 s, passed | 1 min 40 s, rejected |
| Retrain with fallback method | - | 2 min 1 s, passed |
| Release PR → *Build & release* (build, test, push, Harbor scan) | 2 min 0 s | 1 min 34 s |
| Deploy PR merged → new pod serving | - | 17 s |
| Harbor scan of the image | 0 CRITICAL (58 High) | 0 CRITICAL (58 High) |

Waiting time for reviews and the PR checks (about 3-4 min per PR) comes on top. Workflow-opened PRs need a
human-triggered CI run unless the `RELEASE_PR_TOKEN` secret is set (`docs/RUNBOOK.md`).

## 5. Monitoring and drift (1 min)

```bash
make demo-normal URL=https://api.<k8s-domain> API_KEY=...   # normal traffic
make demo-drift  URL=https://api.<k8s-domain> API_KEY=...   # dark images, 60 over 5 min
```

Start `demo-drift` about 5 min before this step (rehearsal: traffic 13:52:51, alert active 13:55:11, firing
and delivered 13:57:41). Grafana: *Input brightness* drops; `InputDriftDark` (and `InputDriftBlurry`) fire;
Alertmanager → drift dispatcher → GitHub `repository_dispatch: drift` → CT (needs the dispatcher token,
see RUNBOOK; without it the dispatcher logs the alert).

## Reset after the demo

Revert the two data PRs and the module switch (GitHub *Revert*), or keep them: the pool has 2 more batches.
