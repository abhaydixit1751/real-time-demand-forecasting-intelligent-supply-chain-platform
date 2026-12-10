# Development Log

Chronological record of implementation decisions, obstacles, and resolutions.

---

## Phase 1 — Backend Core

### Decision: Pydantic v2 + SQLAlchemy 2 async
Used `sqlalchemy.ext.asyncio` with `AsyncSessionLocal` and `asyncpg` driver. All database I/O is non-blocking.
Pydantic v2 `model_config = ConfigDict(from_orm=True)` replaces the v1 `orm_mode = True`.

### Decision: 5-role RBAC via FastAPI dependencies
`require_role(allowed_roles)` returns a dependency that raises HTTP 403 when the current user's role is not in the allowed set. Roles are stored as a PostgreSQL enum (`userrole`).

### Obstacle: JWT decode after Pydantic v2 migration
`python-jose` `jwt.decode` returns a plain dict; Pydantic's `model_validate` replaces the deprecated `parse_obj`. Fixed by calling `TokenPayload.model_validate(payload)`.

---

## Phase 2 — Synthetic Data Generator

### Decision: Deterministic seed for reproducibility
`np.random.default_rng(seed)` threads through all generation steps. Running with `--seed 42` always produces the same dataset, enabling reproducible benchmark comparisons.

### Design: Realistic demand patterns
Demand combines:
- Weekly seasonality (weekend dip factors per category)
- Annual seasonality (smooth sinusoidal curve over 365 days)
- US holiday lifts (Thanksgiving, Christmas, etc.)
- Promotional uplift windows (randomly sampled from promotion calendar)
- Stochastic noise (Poisson sampling, truncated to non-negative)
- Synthetic stockout periods (demand zeroed when simulated stock runs out)

### Note: All data is synthetic
Every store, product, transaction, and inventory record is procedurally generated. No real commercial data was used. Labels on the frontend distinguish synthetic from "real" data.

---

## Phase 3 — Feature Engineering

### Decision: Shift-1 on rolling features to prevent leakage
All rolling windows use `.shift(1)` before `.rolling(window)` so that features at time t only use data up to t-1. This is critical for honest backtesting.

### Design: Full date spine
`aggregate_daily()` creates a complete date spine with `pd.date_range`, then left-joins actual sales. Zero-fills ensure no gaps in lag/rolling features.

---

## Phase 4 — Forecasting Models

### Decision: Rolling-window backtest instead of random train/test split
Time-series data is not i.i.d. Using an expanding window (trained on t=0..i, evaluated on i+1..i+horizon for each fold) prevents temporal data leakage. Random splits are disallowed.

### Obstacle: Hyphenated service directories
Python cannot import from `services/inventory-optimization` or `services/feature-engineering` (hyphens invalid in module names). Resolution: each test file uses `sys.path.insert(0, ...)` to add the hyphenated directory to the path, then imports with the flat module name (`from optimizer import ...`).

### Decision: PyTorch for LSTM/GRU (optional dependency)
Deep learning models require PyTorch. The model registry uses `try/except ImportError` to skip LSTM/GRU gracefully when PyTorch is not installed. The benchmark reports "skipped (torch unavailable)" in that case.

### Obstacle: WAPE with all-zero actuals
When a time series has zero demand across the evaluation window, `WAPE = Σ|e| / Σactual` divides by zero. Resolution: cap WAPE at 1.0 when `Σactual = 0` and there is nonzero error; return 0.0 when both are zero. This is semantically correct (100% error when all demand is missed, 0% error when both are zero).

---

## Phase 5 — Inventory Optimization

### Design: Three safety stock formulas
1. **Basic**: z × σ_d × √L — appropriate when lead time is constant
2. **Variable lead time**: z × √(L × σ_d² + d̄² × σ_L²) — when both demand and lead time vary
3. **Forecast error**: z × RMSE_forecast × √(L + R) — when a demand forecast is available

The optimizer selects (3) when forecast RMSE is provided, otherwise falls back to (2) or (1).

### Decision: scipy.stats.norm for z-scores
Service-level z-scores are computed analytically via `scipy.stats.norm.ppf`. Common values: 90% → 1.282, 95% → 1.645, 99% → 2.326.

---

## Phase 6 — Kafka Streaming

### Decision: Idempotent producer with acks=all
`enable_idempotence=True` and `acks="all"` ensure exactly-once delivery semantics for sales events. The consumer uses manual offset commits every 1000 events to avoid re-processing on restart.

### Design: Dead Letter Queue
Events failing schema validation are routed to `sales-events-dlq` with the original event and a failure reason. This prevents bad data from blocking the main consumer while preserving auditability.

### Design: In-memory deduplication
Consumer tracks recent event IDs (evicted beyond 100K) to handle duplicate messages. For production, this should be replaced with Redis-backed dedup with a TTL.

---

## Phase 7 — Airflow Pipeline

### Decision: `max_active_runs=1`, no catchup
Demand forecasting runs once per day. Backfill (catchup) is disabled to prevent multiple concurrent pipeline runs. Each task has `retries=2` and a 2-hour timeout.

### Design: Task dependency chain
`generate_synthetic_data → data_quality_check → feature_engineering → model_training → generate_forecasts → inventory_optimization → drift_monitoring`

Data quality check is a gate: if it fails, downstream tasks do not run.

---

## Phase 8 — Frontend

### Decision: Axios with auto-refresh interceptor
On 401, the interceptor attempts a token refresh, retries the original request, and redirects to `/login` only on second failure. This provides seamless session management.

### Decision: API client returns `.data` directly
All `apiClient.get/post` calls are wrapped in thin `get()`/`post()` helpers that call `.then(r => r.data)`. Pages receive plain objects, not Axios response wrappers. This simplifies query functions.

### Obstacle: `getDemandTrends` renamed to `getDemandTrend`
During the API refactor, `analyticsApi.getDemandTrends(days, granularity)` was replaced with `analyticsApi.getDemandTrend({ days, granularity })` (object argument for extensibility). All existing call sites updated.

---

## Phase 9 — Testing

### Test coverage
- `tests/unit/test_inventory/test_optimizer.py`: 19 tests — safety stock formulas, ROP, stockout probability, EOQ, full optimizer plan
- `tests/unit/test_forecasting/test_metrics.py`: 8 tests — MAE/RMSE/MAPE/sMAPE/WAPE/MASE/Bias computation, NaiveSeasonalForecaster fit/predict/CI
- **Total: 27/27 passing**

### Design: No mocking of core math
Unit tests for inventory and forecast metrics call the actual formula functions with known inputs and assert outputs. No mocking — the tests validate correctness of the math, not interactions.

---

## Open Items / Known Limitations

1. **LSTM/GRU training speed**: Without a GPU, training is slow (~5 min per model on CPU). The benchmark skips deep learning models if `torch` is unavailable.
2. **Feast materialization**: The feature store is configured but offline materialization requires a running Feast server. For local dev, features are computed on-the-fly in the feature pipeline.
3. **Alembic migrations**: The backend currently uses `Base.metadata.create_all()` on startup. Proper Alembic migrations are scaffolded but not fully populated — suitable for development, not production schema management.
4. **External signals**: Weather and macroeconomic features (OpenWeather API, FRED API) are stubbed — API keys are not configured and their effect is not measured.
5. **Report downloads**: Report generation is managed by Airflow. File downloads require MinIO/S3 to be configured and the pipeline to have run successfully.
6. **Promotional lift estimates are correlational**: The simulation uses a demand multiplier derived from historical promo periods. This is an observational estimate — it cannot distinguish promotional causation from confounders (e.g., seasonal timing).
