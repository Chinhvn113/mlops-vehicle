# Report outline (#14)

Every claim points to its evidence: a file, a PR or run, a `docs/DECISIONS.md` entry (by date and title),
or a screenshot from the figure list. Numbers come only from DECISIONS. A cell marked `TBD` has no
measurement yet.

## 1. Introduction
- Problem: model quality decays when the input data changes, and deploying by hand is error-prone.
- Goal: a CI/CD/CT platform where the AI module can be replaced without changing the core code. → `modules/base.py`, README "Swapping the AI module"
- Scope: vehicle detection (car, motorcycle, bus, truck, bicycle) on COCO images; CPU only.
- Limits: AWS Academy Learner Lab (no IAM, session credentials, ~4 h sessions, $50 budget), and an SCP that denies `s3:GetBucketObjectLockConfiguration`. → DECISIONS "Phase 2 / 3 results"

## 2. Background
- MLOps maturity levels, with this project placed at level 2 (automated CT plus a model registry).
- CI vs CD vs CT; GitOps with pull-based CD.
- Model registry concepts: versions, the `champion` and `challenger` aliases, and gate tags.
- Drift: data drift vs concept drift. Without labels, only indirect signals are available (brightness, sharpness, confidence, empty predictions).
- ArgoCD vs Flux, a short comparison: UI, app-of-apps vs Kustomization/HelmRelease, multi-source. Flux was researched only. → `docs/PLAN.md` §9

## 3. Requirements and constraints
- Lecturer's stack: Jenkins, Harbor, k3s, Helm, ArgoCD, Ansible. → `docs/PLAN.md`, issue #16
- Interim decision: GitHub Actions runs CI/CT/release until Jenkins pipelines are ready (#4). → PLAN Phase 4/5 notes
- No secrets in git or in GitHub for AWS; secrets live in SSM. → `.gitignore`, `ansible/roles/apps`
- Versions are pinned everywhere: base image digest, charts, actions SHAs. → `Dockerfile`, `deploy/argocd`, `.github/workflows`
- 40 GB disk per host and no GPU → no training on EC2. → DECISIONS "Pretrained default module…"

## 4. Architecture
- Two t3.large hosts from Terraform. `ci` runs Jenkins, Harbor + Trivy and Caddy. `k8s` runs k3s with Traefik, cert-manager, Argo CD, MLflow, the API, monitoring and the portal. → `infra/`, figure F1
- Configured by Ansible over SSM (no SSH, port 22 closed); the second run reports `changed=0`. → `ansible/`, DECISIONS "Phase 3 v2 acceptance"
- GitOps: a root app-of-apps (`deploy/argocd`); production state is `deploy/helm/api/values-prod.yaml` on `main`.
- Security: SG 80/443 only, IMDSv2, Let's Encrypt TLS, basic auth, API key, non-root read-only container, Trivy in CI plus a Harbor policy that blocks CRITICAL, gitleaks, Harbor robot accounts per consumer.
- Why k3s rather than Compose: v1 used Compose and v2 was asked for k3s. → DECISIONS "Replan to the lecturer's stack (#16)"
- Resilience: stop/start of both hosts recovers without intervention (needed the `harbor.service` fix). → DECISIONS "Phase 3 v2 acceptance"

## 5. Pluggable AI module
- Contract: `modules/base.py` defines train, export, evaluate and predict; the JSON output format is standard. Contract tests check it. → `tests/test_contract.py`
- Modules: `dummy` (proof that a module can be swapped), `vehicle_yolo11n` (fine-tuned), `vehicle_yolo11n_coco` (pretrained, the default), `vehicle_yolo11s_coco` (fallback).
- The `fallback:` field in `module.yaml` is the "retrain with a new method" mechanism, so the method is reviewed code, not a free parameter. → PR #30
- Comparison rules: same task and same test-set hash for the challenger and the champion. → `ml/pipeline/ct.py`
- Why the default module is pretrained: fine-tuning on 350 images lowered mAP50 from 0.538 to 0.366. Why no INT8: whole-model INT8 collapses to 0.042. → DECISIONS "#19" table

## 6. Data
- A subset of COCO val2017. The manifest records hashes; the test split is fixed. → `data/manifest.json`, `ml/data/validate.py`
- Reserved batches simulate newly arriving labelled data (`make data-batch`). The `night` variant applies brightness ×0.12 and noise σ 10, seeded. → PR #28
- Licences: COCO annotations CC BY 4.0; Ultralytics is AGPL-3.0, so the repo is AGPL. → README "Licence"

## 7. Pipelines
- **CI:** ruff, pytest, contract tests, a 1-epoch train smoke run, terraform validate, image build + integration test, Trivy (fails on any CRITICAL), gitleaks; required check `ci-ok`. → `.github/workflows/ci.yml`, broken PR #1 (blocked)
- **CT:** triggered by data, module or params changes, weekly, by hand, or by drift. Steps: build data → validate → train (skipped for pretrained) → export → evaluate → register → gate (mAP50 ≥ 0.45, regression ≤ 0.02, p95 ≤ 300 ms) → release PR, or retrain with the fallback. → `ct.yml`, runs 48976577917 / 48980371072 / 48980522661
- **Release:** fetch the exact model version from MLflow → build → smoke test → push to Harbor (tag = git SHA) → wait for the Harbor scan → deploy PR. → `build-release.yml`
- **CD:** Argo CD auto-sync with self-heal; rolling update with `maxUnavailable: 0`; a broken image never takes traffic; rollback = revert the deploy PR. → DECISIONS "Phase 5…", RUNBOOK §3–4
- Workflow-opened PRs and required checks: the `RELEASE_PR_TOKEN` trade-off. → DECISIONS "CT scenarios…"

## 8. Monitoring
- Prometheus, Alertmanager and Grafana as Argo CD apps with pinned charts; the dashboard is provisioned from git. → `deploy/monitoring`, `deploy/argocd/templates/monitoring.yaml`
- 9 alert rules: availability and drift. → `deploy/monitoring/prometheus.yaml`
- Drift path: Alertmanager → dispatcher → `repository_dispatch: drift` → CT, with a 6 h cooldown. → `deploy/dispatcher`
- Delivery portal: one row per change across CI → CD and CT → gate → deploy, with live data. → `portal/`, figure F3

## 9. Evaluation and results (measured numbers only)
| Number | Value | Source |
|---|---|---|
| Fine-tuned baseline mAP50 / p95 (75 images) | 0.366 / 39.7 ms | DECISIONS "Phase 1 baseline" |
| Pretrained yolo11n mAP50 (75 images) | 0.538 | DECISIONS "#19" |
| Scenario 1 (normal batch, 125 images): yolo11n v5 | 0.494, p95 36 ms, passed | CT run 48976577917, PR #39 |
| Scenario 2 (night batch, 175 images): yolo11n v6 | 0.396, rejected | CT run 48980371072 |
| Scenario 2 retrain: yolo11s v1 | 0.525, p95 63 ms, passed | CT run 48980522661, PR #42 |
| yolo11m 640 (rejected on latency) | 0.535, p95 341 ms | DECISIONS "CT scenarios" (local) |
| CT duration (pretrained, GitHub runner) | 1 min 40 s – 2 min 16 s | `docs/DEMO.md` timeline |
| Release build to deploy PR | 1 min 34 s – 2 min 0 s | `docs/DEMO.md` timeline |
| Deploy PR merged → new pod serving | 17 s | `docs/DEMO.md` timeline |
| Image scan after the trixie base | 0 Critical / 58 High | DECISIONS "Phase 5…" |
| Drift alert latency (dark traffic → firing) | see DECISIONS "Demo rehearsal" | rehearsal 2026-12-12 |
| Cost per 4 h session | ≈ 0.7 USD (list price) | `docs/PLAN.md` §8 |

## 10. Discussion
- Limitations:
  - two single-node hosts, no high availability;
  - CPU only; small test set (175 images), so mAP has a wide variance;
  - drift is detected only through indirect signals;
  - Actions stand in for Jenkins pipelines for now.
- Lessons from incidents:
  - SCP denial; `set -e` inside an `if`;
  - Harbor syslog race at boot;
  - CRITICAL CVEs in the base image;
  - bot PRs and required checks.
  → DECISIONS
- Cost: EBS and EIP are billed while the hosts are stopped.

## 11. Conclusion and future work
- Move CI/CT/release to Jenkins (`Jenkinsfile.*`) and make `jenkins/ci` the required check.
- Add a labelled feedback loop for real drift; train on a GPU agent; use a canary or shadow deploy before switching modules.

## Figure list
| # | Figure | Captured by | When |
|---|---|---|---|
| F1 | Architecture diagram (hosts, k3s namespaces, flows) | MINHMHNIM | before the demo |
| F2 | Argo CD app tree (root → api, prometheus, grafana, monitoring) | MINHMHNIM | demo rehearsal |
| F3 | Portal with the three rows: normal passed, night rejected, retrain passed | MINHMHNIM | demo rehearsal |
| F4 | MLflow: `vehicle_yolo11s_coco` v1 champion, `vehicle_yolo11n_coco` v6 `gate=rejected` | mankhoitran | demo rehearsal |
| F5 | Release PR #42 body (metrics table) | Chinhvn113 | done (PR) |
| F6 | Harbor scan of `mlops/api` (0 Critical) | Chinhvn113 | demo rehearsal |
| F7 | Grafana MLOps dashboard during dark traffic, plus the `InputDriftDark` alert | mankhoitran | demo rehearsal |
| F8 | Blocked PR #1 (`ci-ok` failed) | Chinhvn113 | done (PR) |
| F9 | Rollback: broken digest → old pod serving → revert | Chinhvn113 | DECISIONS "Phase 5" |
