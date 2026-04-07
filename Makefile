.DEFAULT_GOAL := help
SHELL := /bin/bash

# ---------------------------------------------------------------------------
# Variables
# ---------------------------------------------------------------------------
PYTHON        := python3.11
PIP           := pip
SRC           := src/incidentiq
TESTS         := tests
DOCKER_COMPOSE := docker compose

# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------
.PHONY: help
help: ## Show this help message
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} \
	     /^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# ---------------------------------------------------------------------------
# Local development
# ---------------------------------------------------------------------------
.PHONY: install
install: ## Install all dependencies (dev + dashboard)
	$(PIP) install -e ".[dev,dashboard]" aiosqlite
	pre-commit install --install-hooks

.PHONY: dev
dev: ## Start all services via Docker Compose + hot-reload API
	cp -n .env.example .env || true
	$(DOCKER_COMPOSE) up --build -d postgres redis
	@echo "Waiting for Postgres to be ready..."
	@until $(DOCKER_COMPOSE) exec postgres pg_isready -U incidentiq; do sleep 1; done
	$(MAKE) migrate
	uvicorn incidentiq.api.main:app --reload --host 0.0.0.0 --port 8000

.PHONY: dev-full
dev-full: ## Start ALL services (API, worker, dashboard, postgres, redis) via Docker Compose
	cp -n .env.example .env || true
	$(DOCKER_COMPOSE) up --build

.PHONY: dev-down
dev-down: ## Stop all Docker Compose services
	$(DOCKER_COMPOSE) down

.PHONY: dev-logs
dev-logs: ## Tail Docker Compose logs
	$(DOCKER_COMPOSE) logs -f

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
.PHONY: migrate
migrate: ## Run Alembic migrations (head)
	alembic upgrade head

.PHONY: migration
migration: ## Generate a new Alembic migration (usage: make migration MSG="add foo table")
	alembic revision --autogenerate -m "$(MSG)"

.PHONY: db-reset
db-reset: ## Drop and recreate the database (DESTRUCTIVE — dev only)
	@echo "WARNING: This will drop all data. Press Ctrl-C to abort..."
	@sleep 3
	alembic downgrade base
	alembic upgrade head

# ---------------------------------------------------------------------------
# Testing
# ---------------------------------------------------------------------------
.PHONY: test
test: ## Run the full test suite
	pytest $(TESTS) -v

.PHONY: test-unit
test-unit: ## Run only unit tests (no external services)
	pytest $(TESTS)/unit -v

.PHONY: test-integration
test-integration: ## Run integration tests (requires running Postgres + Redis)
	pytest $(TESTS)/integration -v

.PHONY: test-cov
test-cov: ## Run tests with HTML coverage report
	pytest $(TESTS) --cov=$(SRC) --cov-report=html --cov-report=term-missing
	@echo "Coverage report: htmlcov/index.html"

# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
.PHONY: eval
eval: ## Run the agent evaluation pipeline
	$(PYTHON) -c "import asyncio; from incidentiq.eval.pipeline import EvalPipeline; asyncio.run(EvalPipeline().run())"

.PHONY: eval-report
eval-report: ## Run eval and save results to eval_results.json
	$(PYTHON) -c "\
import asyncio, json; \
from incidentiq.eval.pipeline import EvalPipeline; \
from dataclasses import asdict; \
results = asyncio.run(EvalPipeline().run()); \
json.dump([asdict(r) for r in results], open('eval_results.json', 'w'), indent=2); \
print('Saved to eval_results.json')"

# ---------------------------------------------------------------------------
# Code quality
# ---------------------------------------------------------------------------
.PHONY: lint
lint: ## Run ruff linter
	ruff check $(SRC) $(TESTS)

.PHONY: format
format: ## Auto-format code with ruff
	ruff format $(SRC) $(TESTS)
	ruff check --fix $(SRC) $(TESTS)

.PHONY: typecheck
typecheck: ## Run mypy type checker
	mypy $(SRC)

.PHONY: check
check: lint typecheck ## Run all static analysis checks

# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
.PHONY: dashboard
dashboard: ## Start the Streamlit dashboard
	streamlit run dashboard/app.py --server.port 8501

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
.PHONY: worker
worker: ## Start a Celery worker
	celery -A incidentiq.workers.tasks worker --loglevel=info --concurrency=4

.PHONY: flower
flower: ## Start Flower (Celery monitoring UI) at http://localhost:5555
	celery -A incidentiq.workers.tasks flower --port=5555

# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------
.PHONY: clean
clean: ## Remove build artifacts and cache
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov .coverage coverage.xml dist build

.PHONY: docker-build
docker-build: ## Build the production Docker image
	docker build -f docker/Dockerfile -t incidentiq:latest .

.PHONY: docker-push
docker-push: ## Push Docker image to registry (set REGISTRY env var)
	docker tag incidentiq:latest $(REGISTRY)/incidentiq:latest
	docker push $(REGISTRY)/incidentiq:latest
