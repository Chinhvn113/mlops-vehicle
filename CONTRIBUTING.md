# Contributing

## Workflow

1. Every change starts from an **issue** (one per PLAN phase, plus bugs/tasks). Use the templates.
2. Create a branch from `main`: `<type>/<issue>-<short-slug>`, e.g. `feat/5-aws-infra`, `fix/12-caddy-cert`.
   Types: `feat`, `fix`, `chore`, `docs`, `ci`, `infra`, `ml`.
3. Commit with [Conventional Commits](https://www.conventionalcommits.org/): `feat(api): ...`, `fix(ct): ...`.
4. Open a PR (draft while work is in progress) whose description contains `Closes #<issue>`.
5. `main` is protected: the PR merges only when the `ci-ok` check is green. Use **squash merge**.
6. Releases are not merged by hand into `release`: `build-release.yml` updates it after approval in the
   `production` environment.

## Automated PRs

- `release: <module> model v<N>` PRs are opened by the CT workflow when a model passes the gate.
  Review the metrics table in the PR body before merging.

## Never commit

Secrets, `.env`, `secrets/`, `infra/terraform.tfvars`, Terraform state, datasets, weights (`*.pt`, `*.onnx`).
gitleaks runs in CI on the full history.
