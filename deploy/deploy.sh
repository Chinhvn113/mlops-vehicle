#!/usr/bin/env bash
# Pull-based CD, run by mlops-deploy.timer every 2 minutes (and at boot).
#
# Follows the `release` branch (written by build-release.yml after approval). When it
# points to a new commit: checkout -> render secrets -> pull image -> compose up ->
# smoke test (/ready with expected module+version, /predict on deploy/smoke.jpg).
# On failure: mark the commit bad (never retried), roll back to the last good commit.
# Before the first release exists it runs the platform services only (no API).
set -euo pipefail

# This script checks out other commits of the repo it lives in: run from a private copy so
# bash never reads a file that changed under it.
if [ -z "${MLOPS_DEPLOY_COPY:-}" ]; then
  copy=$(mktemp /tmp/mlops-deploy.XXXXXX)
  cp "$0" "$copy"
  MLOPS_DEPLOY_COPY="$copy" exec bash "$copy" "$@"
fi
trap 'rm -f "$MLOPS_DEPLOY_COPY"' EXIT

ROOT=/opt/mlops
REPO="$ROOT/repo"
STATE="$ROOT/state"
LOG_TAG=mlops-deploy
FORCE="${FORCE:-0}"
mkdir -p "$STATE"
touch "$STATE/bad_commits"

log() { echo "$*"; logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true; }

exec 9>"$STATE/deploy.lock"
flock -n 9 || { log "another deploy is running"; exit 0; }

compose() {
  local args=(-f "$REPO/deploy/compose.prod.yaml" --env-file "$STATE/runtime.env")
  if [ -f "$REPO/deploy/release.lock" ]; then
    args+=(--env-file "$REPO/deploy/release.lock" --profile app)
  fi
  docker compose "${args[@]}" "$@"
}

smoke() {
  # shellcheck disable=SC1091
  set -a; source "$REPO/deploy/release.lock"; source "$STATE/runtime.env"; set +a
  python3 "$REPO/scripts/smoke_test.py" --url http://127.0.0.1:8000 --api-key "$API_KEY" \
    --module "$ACTIVE_MODULE" --version "$MODEL_VERSION" --wait 120
}

# NOTE: called inside `if`, where bash ignores `set -e`: every step must fail explicitly.
up_and_check() {
  bash "$REPO/deploy/render-env.sh" || { log "render-env failed"; return 1; }
  if [ -f "$REPO/deploy/release.lock" ]; then
    compose pull --quiet api || { log "image pull failed"; return 1; }
  fi
  compose up -d --build --remove-orphans --wait --wait-timeout 300 || { log "compose up failed"; return 1; }
  if [ -f "$REPO/deploy/release.lock" ]; then
    smoke || { log "smoke test failed"; return 1; }
  fi
  # reload Prometheus rules/config in case they changed in this commit
  curl -fsS -X POST http://127.0.0.1:9090/-/reload >/dev/null 2>&1 || compose exec -T prometheus \
    wget -qO- --post-data='' http://localhost:9090/-/reload >/dev/null 2>&1 || true
}

cd "$REPO"
git fetch --quiet --prune origin
if [ -n "${DEPLOY_REF:-}" ]; then          # manual testing, e.g. DEPLOY_REF=origin/feat/5-aws-infra
  target=$(git rev-parse "$DEPLOY_REF")
elif git rev-parse --verify --quiet origin/release >/dev/null; then
  target=$(git rev-parse origin/release)
else
  target=$(git rev-parse origin/main)   # no release yet: platform services only
fi
current=$(cat "$STATE/current_commit" 2>/dev/null || echo none)

if [ "$target" = "$current" ] && [ "$FORCE" != 1 ]; then
  exit 0
fi
if grep -qx "$target" "$STATE/bad_commits"; then
  [ "$FORCE" = 1 ] || exit 0   # known bad: never retried automatically
fi

log "deploying $target (current: $current)"
git checkout --quiet --force "$target"
if up_and_check; then
  echo "$target" > "$STATE/current_commit"
  echo "$(date -u +%FT%TZ) OK $target $(grep -h '^API_IMAGE=' deploy/release.lock 2>/dev/null || echo platform-only)" >> "$STATE/history"
  log "deploy OK $target"
  docker image prune -af --filter "until=168h" >/dev/null 2>&1 || true
  exit 0
fi

log "deploy FAILED for $target; rolling back to $current"
echo "$target" >> "$STATE/bad_commits"
echo "$(date -u +%FT%TZ) FAILED $target" >> "$STATE/history"
if [ "$current" != none ]; then
  git checkout --quiet --force "$current"
  if up_and_check; then
    log "rollback to $current OK"
  else
    log "ROLLBACK FAILED for $current - manual intervention needed"
  fi
fi
exit 1
