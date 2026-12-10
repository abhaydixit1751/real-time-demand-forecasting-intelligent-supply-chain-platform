.PHONY: help up down build logs seed test lint format clean

COMPOSE = docker compose

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ── Infrastructure ──────────────────────────────────────────────────────────

up: ## Start all services (detached)
	$(COMPOSE) up -d

up-core: ## Start core services only (postgres, redis, kafka, minio, mlflow)
	$(COMPOSE) up -d postgres redis zookeeper kafka minio mlflow

down: ## Stop all services
	$(COMPOSE) down

down-volumes: ## Stop all services and remove volumes
	$(COMPOSE) down -v

build: ## Build all Docker images
	$(COMPOSE) build

build-backend: ## Build only the backend image
	$(COMPOSE) build backend

build-frontend: ## Build only the frontend image
	$(COMPOSE) build frontend

logs: ## Tail all logs
	$(COMPOSE) logs -f

logs-backend: ## Tail backend logs
	$(COMPOSE) logs -f backend

logs-frontend: ## Tail frontend logs
	$(COMPOSE) logs -f frontend

ps: ## Show running containers
	$(COMPOSE) ps

# ── Database ─────────────────────────────────────────────────────────────────

db-migrate: ## Run Alembic migrations
	$(COMPOSE) exec backend alembic upgrade head

db-reset: ## Drop and recreate all tables (WARNING: destroys data)
	$(COMPOSE) exec backend python -c "from app.db.base import engine; from app.models import Base; import asyncio; asyncio.run(engine.run_sync(Base.metadata.drop_all)); asyncio.run(engine.run_sync(Base.metadata.create_all))"

seed: ## Generate synthetic data and seed the database
	$(COMPOSE) exec backend python /app/services/ingestion/synthetic_generator.py \
	  --stores 10 --skus 200 --days 365 --seed 42 --seed-db

seed-large: ## Seed with larger dataset (500 SKUs, 2 years)
	$(COMPOSE) exec backend python /app/services/ingestion/synthetic_generator.py \
	  --stores 20 --skus 500 --days 730 --seed 42 --seed-db

# ── Development ───────────────────────────────────────────────────────────────

dev-backend: ## Run backend in dev mode (hot reload)
	$(COMPOSE) up -d postgres redis kafka minio mlflow
	cd apps/backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend: ## Run frontend in dev mode
	cd apps/frontend && npm run dev

# ── Testing ───────────────────────────────────────────────────────────────────

test: ## Run all unit tests
	python -m pytest tests/unit/ -v --tb=short

test-inventory: ## Run inventory optimization tests only
	python -m pytest tests/unit/test_inventory/ -v

test-forecasting: ## Run forecasting tests only
	python -m pytest tests/unit/test_forecasting/ -v

test-coverage: ## Run tests with coverage report
	python -m pytest tests/unit/ --cov=services --cov=apps/backend/app --cov-report=html

test-backend: ## Run backend tests inside Docker
	$(COMPOSE) exec backend pytest tests/ -v

# ── Code Quality ──────────────────────────────────────────────────────────────

lint: ## Run ruff linter on backend
	cd apps/backend && python -m ruff check app/ --fix

type-check: ## Run mypy type checking
	cd apps/backend && python -m mypy app/ --ignore-missing-imports

format: ## Format Python code with ruff
	cd apps/backend && python -m ruff format app/

lint-frontend: ## Lint frontend TypeScript
	cd apps/frontend && npm run lint

type-check-frontend: ## Type-check frontend
	cd apps/frontend && npx tsc --noEmit

# ── MLOps ────────────────────────────────────────────────────────────────────

benchmark: ## Run model benchmark on synthetic data
	python services/forecasting/model_registry.py

feature-pipeline: ## Run feature engineering pipeline
	python services/feature-engineering/feature_pipeline.py

# ── Monitoring ────────────────────────────────────────────────────────────────

grafana: ## Open Grafana in browser
	@echo "Grafana: http://localhost:3001 (admin/admin)"

mlflow: ## Open MLflow in browser
	@echo "MLflow: http://localhost:5000"

kafka-ui: ## Open Kafka UI in browser
	@echo "Kafka UI: http://localhost:8080"

airflow: ## Open Airflow in browser
	@echo "Airflow: http://localhost:8081 (airflow/airflow)"

minio: ## Open MinIO console
	@echo "MinIO: http://localhost:9001 (minioadmin/minioadmin)"

# ── Cleanup ───────────────────────────────────────────────────────────────────

clean: ## Remove Python caches
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true

clean-models: ## Remove saved model artifacts
	rm -rf models/saved/ 2>/dev/null || true
