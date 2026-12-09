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

## 3. Deploy (v1 flow, replaced in Phase 5 by Jenkins → Harbor → Argo CD)

Normal path: CT opens a PR `release: <module> model v<N>` → CI green → merge → *Build & release*
builds/pushes `ghcr.io/<repo>:<sha>` → approve the **production** environment → the host deploys within ~2 min.

Manual / forced (on the host via SSM):

```bash
sudo FORCE=1 bash /opt/mlops/repo/deploy/deploy.sh
sudo journalctl -t mlops-deploy -n 50          # deploy log
sudo cat /opt/mlops/state/history              # OK / FAILED history
```

## 4. Rollback (v1 flow, replaced in Phase 5: revert the release commit, Argo CD syncs)

- **Automatic:** a release whose smoke test fails is rolled back to the previous good commit and added to `/opt/mlops/state/bad_commits` (never retried).
- **To a previous model:** revert the release PR on `main` (GitHub → PR → Revert → merge). build-release rebuilds with the old `MODEL_VERSION`; approve; deployed.
- **Emergency (host):** `cd /opt/mlops/repo && git log --oneline origin/release` then
  `sudo git checkout <good-commit> && echo <good-commit> | sudo tee /opt/mlops/state/current_commit`
  and `sudo docker compose -f deploy/compose.prod.yaml --env-file /opt/mlops/state/runtime.env --env-file deploy/release.lock --profile app up -d`.
- **Retry a commit marked bad:** remove it from `/opt/mlops/state/bad_commits`, then `sudo FORCE=1 bash .../deploy.sh`.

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
