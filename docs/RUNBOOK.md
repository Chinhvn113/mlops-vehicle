# Runbook

All commands from the repository root on the operator machine unless stated otherwise.
`<repo>` = `owner/name`. Hosts (`terraform -chdir=infra output instance_ids`): `ci` = Jenkins, Harbor, Caddy;
`k8s` = k3s with Argo CD, MLflow. Ansible runs from `make ansible-play` (Windows: pinned container).

| URL | What | Login |
|---|---|---|
| `https://jenkins.<ci-domain>` | Jenkins | `admin` / SSM `/mlops/jenkins_admin_password` |
| `https://harbor.<ci-domain>` | Harbor (projects `mlops`, `platform`) | `admin` / SSM `/mlops/harbor_admin_password` |
| `https://argocd.<k8s-domain>` | Argo CD | `admin` / secret `argocd-initial-admin-secret` (see below) |
| `https://mlflow.<k8s-domain>` | MLflow (basic auth) | SSM `/mlops/mlflow_user`, `/mlops/mlflow_password` |
| `https://grafana.<k8s-domain>` | Grafana (dashboard *MLOps*, alerts from Prometheus) | `admin` / SSM `/mlops/grafana_admin_password` |
| `https://api.<k8s-domain>` | Vehicle detection API (`/predict`, `/ready`, `/metrics`) | header `X-API-Key`: SSM `/mlops/api_key` |
| `https://portal.<k8s-domain>` | Delivery portal (every change: CI → CD, CT → gate → deploy) | same as MLflow |

One page for all of this: `make hub` → `http://127.0.0.1:8095` (local only): start/stop the hosts, health of every service, copy-password buttons, live pipeline, MLflow versions, alerts, predict. It reads `terraform output` and SSM with your lab credentials.

Read a secret without printing it in a shared terminal: `aws ssm get-parameter --with-decryption --name /mlops/<name> --query Parameter.Value --output text | clip`.
Argo CD: `aws ssm start-session --target <k8s-id>`, then
`sudo k3s kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d`.

## 1. Start a lab session

1. Canvas → Learner Lab → **Start Lab**, wait for the green dot.
2. **AWS Details → AWS CLI → Show**, paste into `%USERPROFILE%\.aws\credentials` (`~/.aws/credentials`) under `[default]`. New keys every session.
3. `aws sts get-caller-identity --region us-east-1` must print the `voclabs` role.
4. The lab restarts instances it stopped; EIPs keep the addresses. Within a few minutes everything is back
   (k3s and Docker are enabled services; containers `restart: unless-stopped`). Check:
   `curl -s -o /dev/null -w '%{http_code}' https://jenkins.<ci-domain>/login` and `https://argocd.<k8s-domain>`.
5. Not working this session? Stop both hosts again (section 6).

## 2. First-time provisioning

```bash
cp infra/terraform.tfvars.example infra/terraform.tfvars    # github_repo, bucket_name, create_bucket
terraform -chdir=infra init
terraform -chdir=infra plan -out tfplan                     # review
terraform -chdir=infra apply tfplan
python scripts/bootstrap_secrets.py --repo <repo> --domain <k8s-domain>   # SSM secrets (+ GitHub MLflow secrets)
make ansible-play                                           # both hosts; run again: must report changed=0
```

If Terraform fails on the bucket (this lab: SCP denies `s3:GetBucketObjectLockConfiguration`): `bash scripts/create_bucket.sh <name>`,
then set `create_bucket = false` in `terraform.tfvars`.

Only one host / dry run: `make ansible-play ARGS="--limit k8s --check --diff"`.
Harbor robot secrets live in SSM (`/mlops/harbor_robot_jenkins`, `/mlops/harbor_robot_k3s`); delete one to have Ansible recreate that robot.

Another AWS account (a new lab): `mlops_bucket` in `group_vars/all.yml` is the original account's bucket, so pass
yours: `make ansible-play ARGS="-e mlops_bucket=<name>"`. Then point GitHub at the new Harbor (the release workflow
pushes there) and the cluster at the new domains:

```bash
gh variable set HARBOR_HOST --body harbor.<ci-domain>
gh secret set HARBOR_USERNAME --body 'robot$github'
aws ssm get-parameter --with-decryption --name /mlops/harbor_robot_github --query Parameter.Value --output text | gh secret set HARBOR_PASSWORD
# domains in deploy/helm/api/values-prod.yaml (repository, host) and deploy/monitoring/grafana.yaml
```

## 3. Deploy (GitOps: GitHub Actions → Harbor → PR → Argo CD)

Releases run on GitHub Actions until Jenkins takes them over (#4). Argo CD deploys whatever
`deploy/helm/api/values-prod.yaml` on `main` says (root Application `root` → `deploy/argocd` → app `api`).

1. **New model:** CT passes the gate and opens `release: <module> model v<N>` (bumps `deploy/release.env`) → CI green → merge.
   **New serving code:** merge a change under `app/`, `modules/`, `Dockerfile`, `requirements/serve.txt`.
2. *Build & release* (`build-release.yml`) fetches that model version from MLflow, builds, smoke-tests,
   pushes `harbor.<ci-domain>/mlops/api:<git-sha>`, waits for Harbor's Trivy scan (stops on any CRITICAL:
   Harbor would refuse the pull), then opens `deploy: <module> v<N> (<sha>)` bumping `values-prod.yaml`.
3. CI green → **merge the deploy PR = approval.** Argo CD syncs within ~3 min (or *Refresh* in the UI);
   the rolling update (`maxUnavailable: 0`) keeps the old pod until the new one passes `/ready`.

Check: `curl https://api.<k8s-domain>/ready` → `{"module": ..., "model_version": ..., "ready": true}`.
Release from a branch (testing): `gh workflow run build-release.yml --ref <branch>`; its deploy PR targets that
branch, and Argo CD follows it only if the root app was set to it:
`make ansible-play ARGS="--limit k8s -e gitops_revision=<branch>"` (set it back to `main` afterwards).

Secrets used by the workflow: `HARBOR_USERNAME` (`robot$github`), `HARBOR_PASSWORD` (from SSM
`/mlops/harbor_robot_github`), `MLFLOW_TRACKING_*`; repository variable `HARBOR_HOST`.

## 3b. One-host demo VM (no platform needed)

For a demo or a smoke test of a release when the two hosts are stopped: one EC2 runs the API image with
Docker. Separate Terraform state (`infra/demo-vm`); nothing is shared with `infra/`.

```bash
make fetch-model MODULE=<module> VERSION=<n>   # models/<module>/ for deploy/release.env
bash scripts/demo_vm.sh up       # EC2 t3.medium + ECR mlops-vehicle/api + SSM /mlops-demo/api_key
bash scripts/demo_vm.sh push     # build, push :demo and :<sha> to ECR, restart the service on the host
bash scripts/demo_vm.sh status   # http://<ip>/demo and /ready
bash scripts/demo_vm.sh key      # API key for the demo page (do not run in a shared terminal)
bash scripts/demo_vm.sh down     # destroy when done
```

The host pulls the image on boot and retries every 20 s until it exists (systemd `mlops-demo`), so `up`
before the first `push` is fine. Port 80 only, plain HTTP; `/predict` still needs `X-API-Key`.

## 3c. Watch every phase live (demo branch)

`HUB_FLOW_BRANCH=<branch> make hub` → `http://127.0.0.1:8095/flow`: one page with every phase and where it runs
(operator laptop, GitHub runner, EC2 ci, EC2 k8s). Phase 0 shows `terraform state` and the Ansible run (set
`HUB_ANSIBLE_LOG=<file>` to the playbook output); then the newest CI run per job and step, the Jenkins build per stage
(`jenkins/Jenkinsfile.ci`, job `mlops-ci`), the two newest CT runs with the MLflow version and gate, and the release
path: build-release jobs, Harbor tag + Trivy summary, the deploy PR, Argo CD sync/health (read with kubectl over SSM)
and `/ready` of the API. Sources refresh every 5-20 s; a broken source shows its error and does not blank the page.

To run the whole pipeline without touching `main` (as in the demo video of 2026-12-15): a branch such as
`demo/live` that adds itself to the push triggers of `ct.yml` and `build-release.yml`, with the lab domains in
`values-prod.yaml`; point Argo CD at it (`-e gitops_revision=demo/live`). CT and build-release open their PRs against
the branch they ran on.

## 4. Rollback

- **Bad image or model never takes traffic:** if the new pod cannot pull or never becomes Ready, the rollout
  stalls and the old pod keeps serving (tested: broken digest → `ErrImagePull`, public `/ready` unchanged).
- **Go back:** revert the deploy PR (GitHub → PR → *Revert* → merge). Argo CD syncs the previous image;
  no rebuild. To go back to an older *model*, revert the `release:` PR as well so the next build uses it.
- **Emergency (Argo CD UI):** app `api` → *History and rollback* → pick a revision. Auto-sync puts `main`
  back on the next change, so follow with a revert in git.

## 5. Backup and restore

- Daily 03:05 UTC CronJob `mlflow/mlflow-backup` → `s3://<bucket>/backups/mlflow/mlflow-<ts>.db.gz` and `latest.db.gz` (30-day expiry). Model artifacts are already on S3 (`mlflow-artifacts/`, versioned bucket).
- Manual (on `k8s`): `sudo k3s kubectl -n mlflow create job backup-now --from=cronjob/mlflow-backup`.
- Restore is automatic: when the MLflow volume is empty (new cluster, lost volume) the init container downloads `latest.db.gz`. To force a restore of the latest backup: scale MLflow to 0, delete the PVC `mlflow-data` (**deletes the current database**), rerun `make ansible-play ARGS="--limit k8s"`.
- Copy to the operator machine (do this before the course ends): `aws s3 sync s3://<bucket> ./backup-<date>/`

## 6. Save budget

- Stop both hosts when not working:
  `aws ec2 stop-instances --region us-east-1 --instance-ids $(terraform -chdir=infra output -json instance_ids | jq -r '.[]')`.
  Attached EIPs of stopped instances are billed (small); they keep the HTTPS hostnames stable.
- CT fails fast with "MLflow is not reachable" while `k8s` is stopped. Re-run it after the lab is started.

## 7. Destroy (irreversible)

```bash
aws ssm send-command --instance-ids <id> --document-name AWS-RunShellScript \
  --parameters 'commands=["systemctl start mlops-backup.service"]'     # fresh MLflow DB backup
aws s3 sync s3://<bucket> ./backup-<date>/
terraform -chdir=infra destroy        # bucket has force_destroy=false: empty it first if you really want it gone
```

## 8. Troubleshooting

| Symptom | Cause | Fix / check |
|---|---|---|
| `ExpiredToken` from aws, Ansible or Terraform | Learner Lab session ended | Start Lab, paste the new credentials into `~/.aws/credentials` |
| CT fails at "check MLflow (EC2) is up" | `k8s` host stopped or MLflow pod not ready | start the hosts (§1); `k3s kubectl -n mlflow get pods` |
| `make ansible-play` fails immediately on Windows | Docker Desktop not running | start Docker Desktop, rerun |
| Release PR / deploy PR has no checks, merge BLOCKED | PR opened by a workflow with `GITHUB_TOKEN`: its CI waits for approval | set secret `RELEASE_PR_TOKEN`, or push an empty commit to the PR branch |
| *Build & release* stops at the Harbor scan | image has a CRITICAL finding (Harbor would refuse the pull) | update the base image digest in `Dockerfile`; CI's Trivy shows the same finding |
| New pod `ErrImagePull` / `ImagePullBackOff` | wrong tag/digest in `values-prod.yaml`, or Harbor down | old pod keeps serving; revert the deploy PR (§4); check `https://harbor.<ci-domain>/api/v2.0/ping` |
| Harbor `registry` / `jobservice` Exited after a reboot | started before `harbor-log` | `sudo systemctl restart harbor` on `ci` (the unit normally does this at boot) |
| Certificate not issued (`kubectl get certificate -A` False) | Let's Encrypt HTTP-01 pending or rate limit | wait 1-2 min; `kubectl describe challenge -A`; ports 80/443 open, EIP attached |
| Drift alert fires but CT does not start | no `/mlops/github_dispatch_token` (dispatcher logs `token MISSING`) | put a repo-scoped token in SSM, rerun `make ansible-play ARGS="--limit k8s"` |
| Disk full on `ci` | old images / build cache | `docker image prune -a`, `docker builder prune` (Harbor data is in its own volume) |
