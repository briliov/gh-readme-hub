.PHONY: help venv install run dry-run stack projects json test lint

VENV_BIN := .venv/bin
PYTHON := $(if $(wildcard $(VENV_BIN)/python),$(VENV_BIN)/python,python3)
PIP := $(if $(wildcard $(VENV_BIN)/pip),$(VENV_BIN)/pip,pip)
PYTEST := $(if $(wildcard $(VENV_BIN)/pytest),$(VENV_BIN)/pytest,pytest)
RUFF := $(if $(wildcard $(VENV_BIN)/ruff),$(VENV_BIN)/ruff,ruff)

ENV := PYTHONPATH=.:builders

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

venv: ## Create virtual environment and install dependencies
	python3 -m venv .venv
	$(VENV_BIN)/pip install -r requirements.txt

install: ## Install dependencies into current environment
	$(PIP) install -r requirements.txt

run: ## Run full README synchronization
	$(ENV) $(PYTHON) -m core

dry-run: ## Preview changes without modifying local files or remote repos
	$(ENV) $(PYTHON) -m core --dry-run

stack: ## Run only tech stack synchronization task
	$(ENV) $(PYTHON) -m core --task stack

projects: ## Run only projects showcase synchronization task
	$(ENV) $(PYTHON) -m core --task projects

json: ## Run synchronization and output machine-readable JSON report
	$(ENV) $(PYTHON) -m core --json

test: ## Run pytest unit and integration test suites
	$(ENV) $(PYTEST)

lint: ## Run Ruff linter and formatter checks
	$(RUFF) check .
	$(RUFF) format --check .
