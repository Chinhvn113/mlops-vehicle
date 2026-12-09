#!/usr/bin/env bash
# Run Ansible tools on Linux/macOS from .venv-ansible (created on first use).
#   scripts/ansible.sh ansible --version
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv-ansible/bin/ansible ]; then
  python3.11 -m venv .venv-ansible
  .venv-ansible/bin/pip install -q -r requirements/ansible.txt
  .venv-ansible/bin/ansible-galaxy collection install -r ansible/requirements.yml -p .ansible/collections
fi
export ANSIBLE_COLLECTIONS_PATH="$PWD/.ansible/collections" ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
bin="$PWD/.venv-ansible/bin"
cd ansible
exec "$bin/$1" "${@:2}"
