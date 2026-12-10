# Real-Time Demand Forecasting & Intelligent Supply Chain Platform

A production-grade, end-to-end platform for demand forecasting and supply chain optimization. Forecasts product demand across stores, warehouses, and regions using an ensemble of statistical and machine learning models. All data displayed is **synthetic demonstration data** generated deterministically from a fixed seed — not real business data.

> **Important disclaimers**
> - Forecasts are probabilistic estimates, not guaranteed demand outcomes.
> - Inventory recommendations are decision-support tools; no purchase orders are placed automatically.
> - Promotional lift estimates are observational (correlation-based), not causal.
> - Accuracy metrics reflect performance on synthetic data under controlled conditions.

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                          Data Layer                               │
│  Kafka (events) → PySpark → Bronze/Silver/Gold Parquet (MinIO)   │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                       ML / Feature Layer                          │
│  Feature Engineering → Feast Feature Store → MLflow Experiments   │
│  Models: Naive · ARIMA · Prophet · XGBoost · LightGBM · LSTM     │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                      Orchestration Layer                          │
│       Airflow DAG: ingest → quality → features → train →         │
│       forecast → optimize → drift monitor                        │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                       API / Backend Layer                         │
│  FastAPI · PostgreSQL · Redis · Celery · JWT Auth (5 roles)      │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                        Frontend Layer                             │
│  Next.js 14 · TanStack Query · Zustand · Recharts · Tailwind CSS │
└──────────────────────────────────────────────────────────────────┘
```

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker Desktop (with Compose v2)
- 8 GB RAM minimum (16 GB recommended for full stack)
- Ports available: 3000, 5000, 5432, 6379, 8000, 8080, 8081, 9000, 9001, 9092

### 1. Clone and configure

```bash
git clone <repo-url>
cd real-time-demand-forecasting
cp .env.example .env
# Edit .env — do NOT commit real credentials
```

### 2. Start infrastructure

```bash
# Start all 15 services
docker compose up -d

# Or start core services only (faster for development)
make up-core
```

### 3. Seed synthetic data

```bash
make seed          # 10 stores, 200 SKUs, 365 days
make seed-large    # 20 stores, 500 SKUs, 730 days
```

### 4. Access the platform

| Service | URL | Credentials |
|---------|-----|-------------|
| **Frontend** | http://localhost:3000 | demo / demo (dev mode) |
| **API Docs** | http://localhost:8000/docs | — |
| **MLflow** | http://localhost:5000 | — |
| **Kafka UI** | http://localhost:8080 | — |
| **Airflow** | http://localhost:8081 | airflow / airflow |
| **MinIO** | http://localhost:9001 | minioadmin / minioadmin |
| **Grafana** | http://localhost:3001 | admin / admin |

---

## Project Structure

```
real-time-demand-forecasting/
├── apps/
│   ├── backend/                 # FastAPI application
│   │   ├── app/
│   │   │   ├── api/v1/endpoints/ # REST endpoints (auth, products, inventory,
│   │   │   │                     #   forecasts, analytics, models, replenishment,
│   │   │   │                     #   monitoring)
│   │   │   ├── core/            # Config, security, logging
│   │   │   ├── db/              # SQLAlchemy async engine
│   │   │   ├── models/          # ORM models
│   │   │   ├── schemas/         # Pydantic v2 schemas
│   │   │   └── workers/         # Celery tasks
│   │   └── requirements.txt
│   └── frontend/                # Next.js 14 App Router
│       ├── app/dashboard/       # All dashboard pages
│       ├── components/          # Reusable components
│       ├── lib/                 # API client, utils
│       └── store/               # Zustand state
├── services/
│   ├── ingestion/               # Synthetic data generator
│   ├── feature-engineering/     # Feature pipeline (lag, rolling, EWM, holiday)
│   ├── forecasting/             # Model implementations + registry
│   │   └── models/              # naive, arima, prophet, xgboost, lightgbm, lstm
│   └── inventory-optimization/  # Safety stock, ROP, EOQ, stockout probability
├── kafka/
│   ├── producers/               # aiokafka sales/inventory producers
│   └── consumers/               # aiokafka consumer with deduplication + DLQ
├── airflow/
│   └── dags/                    # Daily demand pipeline DAG
├── infrastructure/
│   ├── docker/                  # Postgres init SQL, MLflow/Airflow Dockerfiles
│   ├── kubernetes/manifests/    # Backend deployment, service, HPA
│   └── terraform/modules/eks/   # AWS EKS cluster + node group
├── monitoring/
│   ├── prometheus/              # Scrape config
│   └── grafana/provisioning/    # Datasource + dashboard provisioning
├── tests/
│   └── unit/                    # 27 unit tests (inventory math + forecast metrics)
├── docker-compose.yml
├── Makefile
└── .env.example
```

---

## Forecasting Models

| Model | Type | Auto-param | Notes |
|-------|------|-----------|-------|
| **Naive Seasonal** | Statistical baseline | — | Same-weekday average, ±1.645σ PI |
| **ARIMA/SARIMA** | Statistical | AIC grid search | statsmodels SARIMAX, fallback ARIMA(1,1,1) |
| **Prophet** | Statistical/ML | — | US holidays, multiplicative seasonality |
| **XGBoost** | ML (tree) | — | Lag + rolling features, recursive multi-step |
| **LightGBM** | ML (tree) | — | Faster than XGBoost, comparable accuracy |
| **LSTM** | Deep learning | — | 2-layer, early stopping; requires GPU for speed |
| **GRU** | Deep learning | — | Lighter LSTM variant |

Champion model is selected by lowest WAPE on rolling-window backtest.

### Evaluation metrics

| Metric | Formula | Zero-demand handling |
|--------|---------|---------------------|
| MAE | mean(|actual − forecast|) | Always computed |
| RMSE | √mean((actual − forecast)²) | Always computed |
| MAPE | mean(|e| / actual) × 100 | Skips zero-demand periods |
| sMAPE | 2|e| / (|actual| + |forecast|) × 100 | ε = 1e-8 guard |
| WAPE | Σ|e| / Σactual | Capped at 1.0 when Σactual = 0 |
| MASE | MAE / naive_MAE | Fallback: naive 1-step |
| Bias | mean(actual − forecast) | Signed; positive = underforecast |

---

## Inventory Optimization

```
Safety Stock (basic)         = z × σ_d × √L
Safety Stock (variable LT)   = z × √(L × σ_d² + d̄² × σ_L²)
Safety Stock (forecast error) = z × RMSE × √(L + R)
Reorder Point                = d̄ × L + SS
Economic Order Quantity       = √(2 × D × S / H)
Stockout Probability          = P(X > on_hand) where X ~ N(d̄L, σ²L)
```

Where: z = service-level z-score, σ_d = demand std dev, L = lead time (days),
d̄ = mean daily demand, σ_L = lead time std dev, R = review period.

---

## API Reference

Full OpenAPI docs at **http://localhost:8000/docs** when the backend is running.

### Key endpoints

```
POST /api/v1/auth/login               Login, receive JWT tokens
POST /api/v1/forecasts/generate       Generate demand forecast
GET  /api/v1/forecasts/accuracy       Model accuracy summary
GET  /api/v1/inventory                List inventory with risk levels
GET  /api/v1/inventory/risk           Stockout / overstock counts
POST /api/v1/replenishment/optimize   Generate replenishment recommendations
POST /api/v1/replenishment/simulate   Scenario simulation
POST /api/v1/replenishment/approve    Approve / reject recommendations
GET  /api/v1/models                   Model registry
POST /api/v1/models/train             Trigger async training
GET  /api/v1/analytics/overview       Executive KPI summary
GET  /api/v1/analytics/demand         Demand trend time series
GET  /api/v1/monitoring/drift         Feature drift PSI values
```

---

## User Roles (RBAC)

| Role | Permissions |
|------|------------|
| `admin` | Full access + user management |
| `supply_chain_manager` | Approve replenishment, run scenarios |
| `demand_planner` | Generate forecasts, train models, promotions |
| `inventory_analyst` | View inventory, submit adjustments, reports |
| `viewer` | Read-only dashboard access |

---

## Running Tests

```bash
# All unit tests
make test

# Specific suites
make test-inventory     # Safety stock, ROP, EOQ, stockout probability (19 tests)
make test-forecasting   # Metrics, NaiveSeasonalForecaster (8 tests)

# With coverage
make test-coverage
```

Current: **27/27 unit tests passing**.

---

## Development

```bash
# Backend dev server (hot reload)
make dev-backend

# Frontend dev server
make dev-frontend

# Lint and format
make lint
make format
make type-check

# Run model benchmark on synthetic data
make benchmark
```

---

## Kubernetes Deployment

Kubernetes manifests are in `infrastructure/kubernetes/manifests/`.

```bash
# Apply backend
kubectl apply -f infrastructure/kubernetes/manifests/backend.yaml

# Backend HPA: 2–8 replicas, scales at 70% CPU / 80% memory
```

For production on AWS EKS, use the Terraform module:

```bash
cd infrastructure/terraform/modules/eks
terraform init
terraform plan
terraform apply
```

**Never store real credentials in Terraform state or manifests. Use AWS Secrets Manager or Kubernetes External Secrets.**

---

## Observability

- **Prometheus**: scrapes backend `/metrics`, Kafka JMX, Redis, Postgres, node-exporter
- **Grafana**: provisioned dashboards at http://localhost:3001
- **Structured logging**: JSON logs via `structlog` (level, timestamp, trace_id, span_id)
- **OpenTelemetry**: configured in `app/core/logging.py`

---

## Security

- All secrets in `.env` (never committed — use `.env.example` as template)
- JWT access tokens (30 min) + refresh tokens (7 days)
- Passwords hashed with bcrypt (passlib)
- RBAC enforced at endpoint level via FastAPI dependencies
- Trivy security scan in CI/CD pipeline

---

## License

This project is for educational and demonstration purposes.
All data is synthetic — no real commercial data is included.
