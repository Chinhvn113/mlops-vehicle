#!/usr/bin/env bash
# Daily MLflow backend backup (consistent SQLite snapshot) to S3. Run by mlops-backup.timer.
set -euo pipefail
STATE=/opt/mlops/state
# shellcheck disable=SC1091
source "$STATE/host.env"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
container=$(docker compose -p mlops ps -q mlflow)
[ -n "$container" ] || { echo "mlflow container not running" >&2; exit 1; }

docker exec "$container" python -c "
import sqlite3
src = sqlite3.connect('/mlflow/mlflow.db'); dst = sqlite3.connect('/mlflow/backup.db')
src.backup(dst); dst.close(); src.close()
"
docker cp "$container:/mlflow/backup.db" "$STATE/mlflow-$stamp.db"
docker exec "$container" rm -f /mlflow/backup.db
gzip -f "$STATE/mlflow-$stamp.db"
aws s3 cp --only-show-errors "$STATE/mlflow-$stamp.db.gz" "s3://$S3_BUCKET/backups/mlflow/mlflow-$stamp.db.gz"
aws s3 cp --only-show-errors "$STATE/mlflow-$stamp.db.gz" "s3://$S3_BUCKET/backups/mlflow/latest.db.gz"
rm -f "$STATE/mlflow-$stamp.db.gz"
echo "backup ok: s3://$S3_BUCKET/backups/mlflow/mlflow-$stamp.db.gz"
