## What & why

Closes #

## How it was verified

<!-- commands run, workflow links, measured numbers (no estimates) -->

## Checklist

- [ ] Branch named `<type>/<issue>-<slug>`, commits follow Conventional Commits
- [ ] `make lint test` passes locally; `ci-ok` is green
- [ ] No secrets, `.env`, datasets or weights committed
- [ ] Module contract unchanged, or contract tests updated for **all** modules
- [ ] `docs/DECISIONS.md` updated for decisions / problems found
- [ ] Infra change: `terraform plan` reviewed (no unexpected replace/destroy)
