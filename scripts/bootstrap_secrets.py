"""Generate platform secrets once and distribute them without printing or committing them.

* SSM Parameter Store (SecureString, /mlops/*): read by Ansible (lookup amazon.aws.ssm_parameter)
* GitHub Actions secrets (gh secret set, value via stdin): used by CT / build-release
* secrets/credentials.json (gitignored, local copy for the operator)

Idempotent: existing SSM values are reused, so re-running only re-syncs GitHub.

    python scripts/bootstrap_secrets.py --repo owner/name --domain 1-2-3-4.sslip.io
    python scripts/bootstrap_secrets.py --repo owner/name --dispatch-token-stdin < token.txt
"""

from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "secrets" / "credentials.json"
GENERATED = {
    "api_key": lambda: secrets.token_urlsafe(32),
    "mlflow_user": lambda: "mlops",
    "mlflow_password": lambda: secrets.token_urlsafe(24),
    "grafana_admin_password": lambda: secrets.token_urlsafe(18),
    "jenkins_admin_password": lambda: secrets.token_urlsafe(18),
    "harbor_admin_password": lambda: secrets.token_urlsafe(18),
    "harbor_db_password": lambda: secrets.token_urlsafe(24),
}


def aws(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["aws", *args], input=stdin, capture_output=True, text=True, check=False)


def ssm_get(name: str, region: str) -> str | None:
    r = aws(
        "ssm",
        "get-parameter",
        "--region",
        region,
        "--name",
        f"/mlops/{name}",
        "--with-decryption",
        "--query",
        "Parameter.Value",
        "--output",
        "text",
    )
    return r.stdout.strip() if r.returncode == 0 else None


def ssm_put(name: str, value: str, region: str) -> None:
    # value goes through a short-lived file in the gitignored secrets/ dir, never through argv
    payload = json.dumps(
        {"Name": f"/mlops/{name}", "Value": value, "Type": "SecureString", "Overwrite": True}
    )
    tmp = ROOT / "secrets" / f".ssm-put-{secrets.token_hex(4)}.json"
    tmp.write_text(payload, encoding="utf-8")
    try:
        r = aws("ssm", "put-parameter", "--region", region, "--cli-input-json", f"file://{tmp.as_posix()}")
    finally:
        tmp.unlink(missing_ok=True)
    if r.returncode != 0:
        sys.exit(f"ssm put-parameter /mlops/{name} failed: {r.stderr.strip()[:300]}")


def gh_secret(repo: str, name: str, value: str) -> None:
    r = subprocess.run(
        ["gh", "secret", "set", name, "--repo", repo],
        input=value,
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode != 0:
        sys.exit(f"gh secret set {name} failed: {r.stderr.strip()[:300]}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", required=True, help="owner/name")
    p.add_argument("--domain", help="<eip-with-dashes>.sslip.io (terraform output domain)")
    p.add_argument("--region", default="us-east-1")
    p.add_argument(
        "--dispatch-token-stdin",
        action="store_true",
        help="read a fine-grained PAT (Contents: read/write on this repo) from stdin",
    )
    a = p.parse_args()
    LOCAL.parent.mkdir(exist_ok=True)

    values: dict[str, str] = {}
    for name, gen in GENERATED.items():
        current = ssm_get(name, a.region)
        if current is None:
            current = gen()
            ssm_put(name, current, a.region)
            print(f"created  /mlops/{name}")
        else:
            print(f"reused   /mlops/{name}")
        values[name] = current

    if a.dispatch_token_stdin:
        token = sys.stdin.read().strip()
        if not token:
            sys.exit("empty token on stdin")
        ssm_put("github_dispatch_token", token, a.region)
        print("stored   /mlops/github_dispatch_token")

    gh_secret(a.repo, "MLFLOW_TRACKING_USERNAME", values["mlflow_user"])
    gh_secret(a.repo, "MLFLOW_TRACKING_PASSWORD", values["mlflow_password"])
    if a.domain:
        values["mlflow_url"] = f"https://mlflow.{a.domain}"
        values["grafana_url"] = f"https://grafana.{a.domain}"
        values["api_url"] = f"https://api.{a.domain}"
        gh_secret(a.repo, "MLFLOW_TRACKING_URI", values["mlflow_url"])
    print(
        "GitHub secrets set: MLFLOW_TRACKING_USERNAME, MLFLOW_TRACKING_PASSWORD"
        + (", MLFLOW_TRACKING_URI" if a.domain else "")
    )

    LOCAL.write_text(json.dumps(values, indent=2), encoding="utf-8")
    print(f"local copy (gitignored): {LOCAL.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
