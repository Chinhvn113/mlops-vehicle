#!/usr/bin/env bash
# Idempotent workstation setup for macOS (brew) / Debian-Ubuntu (apt). Safe to run repeatedly.
set -euo pipefail

have() { command -v "$1" >/dev/null 2>&1; }
OS="$(uname -s)"

install_brew() { brew list --formula "$1" >/dev/null 2>&1 || brew install "$@"; }
install_cask() { brew list --cask "$1" >/dev/null 2>&1 || brew install --cask "$1"; }

if [ "$OS" = "Darwin" ]; then
  have brew || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
  have git       || install_brew git
  have python3.11 || install_brew python@3.11
  have docker    || install_cask docker
  have aws       || install_brew awscli
  have session-manager-plugin || install_cask session-manager-plugin
  have terraform || { brew tap hashicorp/tap; install_brew hashicorp/tap/terraform; }
  have gh        || install_brew gh
  have make      || install_brew make
  have kubectl   || install_brew kubernetes-cli
  have helm      || install_brew helm
else
  SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
  $SUDO apt-get update -y
  have git  || $SUDO apt-get install -y git
  have make || $SUDO apt-get install -y make
  have curl || $SUDO apt-get install -y curl
  have unzip || $SUDO apt-get install -y unzip
  if ! have python3.11; then
    $SUDO apt-get install -y software-properties-common
    $SUDO add-apt-repository -y ppa:deadsnakes/ppa
    $SUDO apt-get update -y
    $SUDO apt-get install -y python3.11 python3.11-venv
  fi
  have docker || { curl -fsSL https://get.docker.com | $SUDO sh; }
  if ! have aws; then
    tmp="$(mktemp -d)"
    curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$(uname -m).zip" -o "$tmp/awscli.zip"
    unzip -q "$tmp/awscli.zip" -d "$tmp" && $SUDO "$tmp/aws/install"
    rm -rf "$tmp"
  fi
  if ! have session-manager-plugin; then
    arch="64bit"; [ "$(uname -m)" = "aarch64" ] && arch="arm64"
    curl -fsSL "https://s3.amazonaws.com/session-manager-downloads/plugin/latest/ubuntu_${arch}/session-manager-plugin.deb" -o /tmp/smp.deb
    $SUDO dpkg -i /tmp/smp.deb && rm -f /tmp/smp.deb
  fi
  if ! have terraform; then
    curl -fsSL https://apt.releases.hashicorp.com/gpg | $SUDO gpg --dearmor --yes -o /usr/share/keyrings/hashicorp.gpg
    echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(. /etc/os-release && echo "$VERSION_CODENAME") main" \
      | $SUDO tee /etc/apt/sources.list.d/hashicorp.list >/dev/null
    $SUDO apt-get update -y && $SUDO apt-get install -y terraform
  fi
  if ! have gh; then
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | $SUDO dd of=/usr/share/keyrings/githubcli.gpg status=none
    echo "deb [signed-by=/usr/share/keyrings/githubcli.gpg] https://cli.github.com/packages stable main" \
      | $SUDO tee /etc/apt/sources.list.d/github-cli.list >/dev/null
    $SUDO apt-get update -y && $SUDO apt-get install -y gh
  fi
  if ! have kubectl; then  # official pkgs.k8s.io repo, minor version pinned
    curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.37/deb/Release.key | $SUDO gpg --dearmor --yes -o /usr/share/keyrings/kubernetes.gpg
    echo "deb [signed-by=/usr/share/keyrings/kubernetes.gpg] https://pkgs.k8s.io/core:/stable:/v1.37/deb/ /"       | $SUDO tee /etc/apt/sources.list.d/kubernetes.list >/dev/null
    $SUDO apt-get update -y && $SUDO apt-get install -y kubectl
  fi
  if ! have helm; then  # official release tarball, version pinned
    tmp="$(mktemp -d)"
    curl -fsSL "https://get.helm.sh/helm-v4.3.3-linux-$(dpkg --print-architecture).tar.gz" | tar -xz -C "$tmp"
    $SUDO install -m 0755 "$tmp"/linux-*/helm /usr/local/bin/helm && rm -rf "$tmp"
  fi
fi

git --version
python3.11 --version
docker --version
aws --version
terraform version | head -n1
gh --version | head -n1
make --version | head -n1
kubectl version --client
helm version --short
bash scripts/ansible.sh ansible --version | head -n1

cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || python3.11 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements/torch-cpu.txt
.venv/bin/python -m pip install -q -r requirements/dev.txt
echo "setup complete"
