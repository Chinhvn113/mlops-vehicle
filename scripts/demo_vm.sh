#!/usr/bin/env bash
# One-host demo on EC2 (infra/demo-vm): build the API image here, push to ECR, run it on the host.
#   bash scripts/demo_vm.sh up        # terraform apply (EC2 + ECR + SSM API key)
#   bash scripts/demo_vm.sh push      # build image for deploy/release.env (models/<module>/ must exist), push, restart
#   bash scripts/demo_vm.sh status    # URL, /ready
#   bash scripts/demo_vm.sh key       # print the API key (do not run in a shared terminal)
#   bash scripts/demo_vm.sh down      # terraform destroy
# Needs Learner Lab credentials in ~/.aws/credentials. Docker: `docker`, or `docker.exe` from WSL.
set -euo pipefail
cd "$(dirname "$0")/.."
TF="terraform -chdir=infra/demo-vm"
REGION="${AWS_REGION:-us-east-1}"
DOCKER=docker
docker info >/dev/null 2>&1 || DOCKER=docker.exe

out() { $TF output -raw "$1"; }

case "${1:-}" in
  up)
    $TF init -input=false
    $TF apply -input=false -auto-approve
    ;;
  push)
    # shellcheck disable=SC1091
    source deploy/release.env
    [ -d "models/$ACTIVE_MODULE" ] || { echo "models/$ACTIVE_MODULE missing: make fetch-model MODULE=$ACTIVE_MODULE VERSION=$MODEL_VERSION"; exit 1; }
    repo="$(out ecr_repository)"
    sha="$(git rev-parse --short HEAD)"
    $DOCKER build --build-arg ACTIVE_MODULE="$ACTIVE_MODULE" --build-arg MODEL_VERSION="$MODEL_VERSION" \
      --build-arg GIT_SHA="$sha" -t "$repo:demo" -t "$repo:$sha" .
    aws ecr get-login-password --region "$REGION" | $DOCKER login --username AWS --password-stdin "${repo%%/*}"
    $DOCKER push "$repo:demo"
    $DOCKER push "$repo:$sha"
    aws ssm send-command --region "$REGION" --instance-ids "$(out instance_id)" \
      --document-name AWS-RunShellScript --parameters 'commands=["systemctl restart mlops-demo"]' \
      --query Command.CommandId --output text
    ;;
  status)
    url="$(out url)"
    echo "$url/demo"
    curl -s -m 5 "$url/ready" || echo "not up yet (first boot pulls the image; retry in a minute)"
    echo
    ;;
  key)
    aws ssm get-parameter --region "$REGION" --with-decryption --name "$(out api_key_parameter)" \
      --query Parameter.Value --output text
    ;;
  down)
    $TF destroy -input=false -auto-approve
    ;;
  *)
    sed -n 2,9p "$0"; exit 1 ;;
esac
