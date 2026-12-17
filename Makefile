# Cross-platform (Windows cmd via ezwinports make, macOS, Linux).
ifeq ($(OS),Windows_NT)
PY := .venv\Scripts\python.exe
else
PY := .venv/bin/python
endif

MODULE ?= vehicle_yolo11n_coco
-include .env
export API_KEY
COMPOSE := docker compose -f compose.yaml --env-file deploy/release.env --env-file .env

.PHONY: help setup lint format test contract data data-batch data-ci train fetch-model dummy-model up down logs smoke demo-normal demo-drift videos monitor-up monitor-down alerts-test tf-validate ansible-play portal hub

help:
	@echo "setup | lint | format | test | contract | data | data-ci | train | up | down | logs | smoke | monitor-up | monitor-down | alerts-test | tf-validate"

setup:
ifeq ($(OS),Windows_NT)
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1
else
	bash scripts/setup.sh
endif

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .
	$(PY) scripts/lint_extra.py

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

test:
	$(PY) -m pytest -q -m "not integration"

contract:
	$(PY) -m pytest -q tests/test_contract.py

# Rebuild dataset from the committed manifest (no AWS credentials needed)
data:
	$(PY) -m ml.data.make_dataset fetch --out datasets/vehicles

# "New data arrives" (demo): next reserved batch into the test split. VARIANT=normal|night
VARIANT ?= normal
data-batch:
	$(PY) -m ml.data.make_dataset add-batch --split test --variant $(VARIANT)

data-ci:
	$(PY) -m ml.data.make_dataset fetch --out datasets/vehicles-ci --tiny 20

# Full CT run against the MLflow server in MLFLOW_TRACKING_URI (local: sqlite file)
train:
	$(PY) -m ml.pipeline.ct --module $(MODULE) --data datasets/vehicles

# Pull a registered model version from MLflow into models/<module>/ (baked into the image)
VERSION ?= @champion
fetch-model:
	$(PY) -m ml.pipeline.fetch_model --module $(MODULE) --version $(VERSION) --out models/$(MODULE)

dummy-model:
	$(PY) -c "from pathlib import Path; from modules.base import ModuleSpec; from modules.dummy.testing import make_test_artifacts as m; m(Path('models/dummy'), ModuleSpec.load('dummy'))"

# ACTIVE_MODULE / MODEL_VERSION come from deploy/release.env; override: make up ACTIVE_MODULE=dummy
up:
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f api

# API + Prometheus/Alertmanager/Grafana/dispatcher locally: Grafana http://127.0.0.1:3000, Prometheus :9090
MONITOR := $(COMPOSE) -f compose.monitoring.yaml
monitor-up:
	$(MONITOR) up -d --build --wait

monitor-down:
	$(MONITOR) down

# promtool check + unit tests for both rule sets (compose and k3s), in the pinned Prometheus image
alerts-test:
	$(PY) scripts/check_alert_rules.py

smoke:
	$(PY) scripts/smoke_test.py --url http://localhost:8000 --api-key $(API_KEY)

# Traffic for dashboards / drift alerts (scripts/drift_demo.py). URL=https://api.<domain> for production
URL ?= http://localhost:8000
demo-normal:
	$(PY) scripts/drift_demo.py --url $(URL) --api-key $(API_KEY) --mode normal --count 60 --rate 0.5

demo-drift:
	$(PY) scripts/drift_demo.py --url $(URL) --api-key $(API_KEY) --mode dark --count 60 --rate 0.2

# Licensed road-traffic clips from Wikimedia Commons (data/videos.json) + frames for drift_demo --images
videos:
	$(PY) scripts/demo_videos.py fetch
	$(PY) scripts/demo_videos.py frames

# Ansible (Windows: pinned container, Linux/macOS: .venv-ansible). Example: make ansible ARGS="--version"
ifeq ($(OS),Windows_NT)
ANSIBLE := powershell -NoProfile -ExecutionPolicy Bypass -File scripts/ansible.ps1
else
ANSIBLE := bash scripts/ansible.sh
endif
ansible:
	$(ANSIBLE) ansible $(ARGS)

# Configure all hosts (idempotent). Example: make ansible-play ARGS="--limit k8s --check --diff"
ansible-play:
	$(ANSIBLE) ansible-playbook site.yml $(ARGS)

tf-validate:
	terraform -chdir=infra init -backend=false -input=false
	terraform -chdir=infra validate

# Local portal on mock data (in the cluster: PORTAL_SOURCE=live, https://portal.<k8s-domain>). Links: PORTAL_<TOOL>_URL
PORTAL_PORT ?= 8090
portal:
	$(PY) -m uvicorn portal.app:app --port $(PORTAL_PORT) --reload

# Local operator hub: every service, machines, pipeline, models, predict on one page (needs AWS credentials)
HUB_PORT ?= 8095
hub:
	$(PY) -m uvicorn hub.app:app --host 127.0.0.1 --port $(HUB_PORT)
