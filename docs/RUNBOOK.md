# Runbook

All commands from the repository root on the operator machine unless stated otherwise.
`<repo>` = `owner/name`, `<id>` = EC2 instance id (`terraform -chdir=infra output -raw instance_id`).

## 1. Start a lab session

1. Canvas → Learner Lab → **Start Lab**, wait for the green dot.
2. **AWS Details → AWS CLI → Show**, paste into `%USERPROFILE%\.aws\credentials` (`~/.aws/credentials`) under `[default]`.
3. `aws sts get-caller-identity --region us-east-1` must print the `voclabs` role.
4. The lab restarts instances it stopped; the EIP keeps the same address. Within ~3 min every
   service is back (docker + `restart: unless-stopped`, `mlops-deploy.timer`). Check:
   `curl -s https://api.<domain>/ready`.

## 2. First-time provisioning

```bash
cp infra/terraform.tfvars.example infra/terraform.tfvars    # github_repo, bucket_name
terraform -chdir=infra init
terraform -chdir=infra plan -out tfplan                     # review
terraform -chdir=infra apply tfplan
python scripts/bootstrap_secrets.py --repo <repo> --domain "$(terraform -chdir=infra output -raw domain)"
aws ssm start-session --target <id>                         # then: sudo FORCE=1 bash /opt/mlops/repo/deploy/deploy.sh
bash scripts/github_setup.sh <repo>                         # branch protection, environment, Actions permissions
```

If Terraform fails on the bucket (this lab: SCP denies `s3:GetBucketObjectLockConfiguration`): `bash scripts/create_bucket.sh <name>`,
then set `create_bucket = false` in `terraform.tfvars`.

Drift trigger token (optional): create a fine-grained PAT restricted to `<repo>` with
*Contents: Read and write*, then `python scripts/bootstrap_secrets.py --repo <repo> --dispatch-token-stdin < token.txt`
and redeploy (`sudo FORCE=1 bash /opt/mlops/repo/deploy/deploy.sh`). Delete `token.txt`.

## 3. Deploy

Normal path: CT opens a PR `release: <module> model v<N>` → CI green → merge → *Build & release*
builds/pushes `ghcr.io/<repo>:<sha>` → approve the **production** environment → the host deploys within ~2 min.

Manual / forced (on the host via SSM):

```bash
sudo FORCE=1 bash /opt/mlops/repo/deploy/deploy.sh
sudo journalctl -t mlops-deploy -n 50          # deploy log
sudo cat /opt/mlops/state/history              # OK / FAILED history
```

## 4. Rollback

- **Automatic:** a release whose smoke test fails is rolled back to the previous good commit and added to `/opt/mlops/state/bad_commits` (never retried).
- **To a previous model:** revert the release PR on `main` (GitHub → PR → Revert → merge). build-release rebuilds with the old `MODEL_VERSION`; approve; deployed.
- **Emergency (host):** `cd /opt/mlops/repo && git log --oneline origin/release` then
  `sudo git checkout <good-commit> && echo <good-commit> | sudo tee /opt/mlops/state/current_commit`
  and `sudo docker compose -f deploy/compose.prod.yaml --env-file /opt/mlops/state/runtime.env --env-file deploy/release.lock --profile app up -d`.
- **Retry a commit marked bad:** remove it from `/opt/mlops/state/bad_commits`, then `sudo FORCE=1 bash .../deploy.sh`.

## 5. Backup and restore

- Daily 03:00 UTC `mlops-backup.timer` → `s3://<bucket>/backups/mlflow/mlflow-<ts>.db.gz` and `latest.db.gz` (30-day expiry). Model artifacts are already on S3 (`mlflow-artifacts/`, versioned bucket).
- Manual: `sudo systemctl start mlops-backup.service`.
- Copy to the operator machine (do this before the course ends):
  `aws s3 sync s3://<bucket> ./backup-<date>/`
- Restore on a fresh host: stop mlflow, copy `latest.db.gz` → gunzip → `docker cp` to `mlflow:/mlflow/mlflow.db`, start mlflow.

## 6. Save budget

- Stop the instance when not working: `aws ec2 stop-instances --instance-ids <id>`. EIP attached to a stopped instance is billed (small) — acceptable; it keeps the HTTPS hostnames stable.
- CT fails fast with "MLflow is not reachable" while the instance is stopped. Re-run it after the lab is started.

## 7. Destroy (irreversible)

```bash
aws ssm send-command --instance-ids <id> --document-name AWS-RunShellScript \
  --parameters 'commands=["systemctl start mlops-backup.service"]'     # fresh MLflow DB backup
aws s3 sync s3://<bucket> ./backup-<date>/
terraform -chdir=infra destroy        # bucket has force_destroy=false: empty it first if you really want it gone
```
