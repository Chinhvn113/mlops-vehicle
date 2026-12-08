#!/usr/bin/env bash
# Render /opt/mlops/state/runtime.env from SSM Parameter Store (SecureString, path /mlops/)
# plus /opt/mlops/state/host.env (DOMAIN, S3_BUCKET, GITHUB_REPO written by user_data).
# Secrets never live in git, user_data or Terraform state.
set -euo pipefail
STATE=/opt/mlops/state
OUT="$STATE/runtime.env"
CADDY_IMAGE="caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0"

# shellcheck disable=SC1091
source "$STATE/host.env"
REGION="${AWS_REGION:-us-east-1}"

get() {  # get <name> [default]
  local v
  if v=$(aws ssm get-parameter --region "$REGION" --name "/mlops/$1" --with-decryption \
           --query Parameter.Value --output text 2>/dev/null); then
    printf '%s' "$v"
  elif [ $# -ge 2 ]; then
    printf '%s' "$2"
  else
    echo "missing SSM parameter /mlops/$1" >&2; exit 1
  fi
}

API_KEY=$(get api_key)
MLFLOW_USER=$(get mlflow_user admin)
MLFLOW_PASSWORD=$(get mlflow_password)
GRAFANA_ADMIN_PASSWORD=$(get grafana_admin_password)
GITHUB_DISPATCH_TOKEN=$(get github_dispatch_token "")

# bcrypt hash for Caddy basic_auth; recomputed only when the password changes
fp=$(printf '%s' "$MLFLOW_PASSWORD" | sha256sum | cut -c1-16)
if [ ! -f "$STATE/mlflow_hash.$fp" ]; then
  rm -f "$STATE"/mlflow_hash.*
  docker run --rm "$CADDY_IMAGE" caddy hash-password --plaintext "$MLFLOW_PASSWORD" > "$STATE/mlflow_hash.$fp"
fi
MLFLOW_PASSWORD_HASH=$(cat "$STATE/mlflow_hash.$fp")

umask 077
tmp=$(mktemp "$STATE/runtime.env.XXXX")
{
  echo "DOMAIN=$DOMAIN"
  echo "S3_BUCKET=$S3_BUCKET"
  echo "AWS_REGION=$REGION"
  echo "GITHUB_REPO=$GITHUB_REPO"
  echo "API_KEY='$API_KEY'"
  echo "MLFLOW_USER='$MLFLOW_USER'"
  echo "MLFLOW_PASSWORD_HASH='$MLFLOW_PASSWORD_HASH'"
  echo "GRAFANA_ADMIN_PASSWORD='$GRAFANA_ADMIN_PASSWORD'"
  echo "GITHUB_DISPATCH_TOKEN='$GITHUB_DISPATCH_TOKEN'"
} > "$tmp"
mv "$tmp" "$OUT"
chmod 600 "$OUT"
