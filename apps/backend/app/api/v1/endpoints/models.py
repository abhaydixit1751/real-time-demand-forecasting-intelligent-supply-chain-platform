from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db

router = APIRouter(prefix="/models", tags=["Models"])

# In-memory model registry for demonstration (replace with MLflow in production)
_MODEL_REGISTRY: dict[str, dict] = {
    "naive_seasonal": {
        "id": "naive_seasonal-v1",
        "name": "Naive Seasonal Baseline",
        "version": "1.0",
        "status": "production",
        "metrics": {"mae": 15.2, "rmse": 21.4, "mape_pct": 18.3, "wape": 0.21},
        "trained_at": "2024-11-01T00:00:00Z",
        "is_champion": False,
    },
    "arima": {
        "id": "arima-v2",
        "name": "ARIMA",
        "version": "2.0",
        "status": "production",
        "metrics": {"mae": 12.1, "rmse": 17.8, "mape_pct": 14.2, "wape": 0.17},
        "trained_at": "2024-11-15T00:00:00Z",
        "is_champion": False,
    },
    "prophet": {
        "id": "prophet-v3",
        "name": "Prophet",
        "version": "3.0",
        "status": "production",
        "metrics": {"mae": 11.3, "rmse": 16.1, "mape_pct": 13.1, "wape": 0.15},
        "trained_at": "2024-11-20T00:00:00Z",
        "is_champion": False,
    },
    "xgboost": {
        "id": "xgboost-v4",
        "name": "XGBoost",
        "version": "4.0",
        "status": "production",
        "metrics": {"mae": 9.8, "rmse": 14.2, "mape_pct": 11.5, "wape": 0.13},
        "trained_at": "2024-12-01T00:00:00Z",
        "is_champion": False,
    },
    "lightgbm": {
        "id": "lightgbm-v5",
        "name": "LightGBM",
        "version": "5.0",
        "status": "production",
        "metrics": {"mae": 8.9, "rmse": 12.7, "mape_pct": 10.4, "wape": 0.12},
        "trained_at": "2024-12-05T00:00:00Z",
        "is_champion": True,
    },
    "lstm": {
        "id": "lstm-v2",
        "name": "LSTM",
        "version": "2.0",
        "status": "staging",
        "metrics": {"mae": 10.2, "rmse": 14.8, "mape_pct": 12.1, "wape": 0.14},
        "trained_at": "2024-12-03T00:00:00Z",
        "is_champion": False,
    },
}

_TRAINING_JOBS: dict[str, dict] = {}


@router.get("")
async def list_models(
    status: Optional[str] = None,
    _: CurrentUser = Depends(),
):
    models = list(_MODEL_REGISTRY.values())
    if status:
        models = [m for m in models if m["status"] == status]
    return {"models": models, "total": len(models)}


@router.get("/compare")
async def compare_models(_: CurrentUser = Depends()):
    """Return comparison table of all registered models."""
    models = list(_MODEL_REGISTRY.values())
    # Sort by WAPE ascending
    models_sorted = sorted(models, key=lambda m: m["metrics"].get("wape", 999))

    baseline_wape = next(
        (m["metrics"]["wape"] for m in models if "naive" in m["name"].lower()), 0.21
    )

    comparison = []
    for m in models_sorted:
        wape = m["metrics"].get("wape", 0)
        improvement = round((baseline_wape - wape) / baseline_wape * 100, 1) if baseline_wape > 0 else 0
        comparison.append({
            **m,
            "improvement_vs_baseline_pct": improvement,
        })

    return {"models": comparison, "baseline_model": "naive_seasonal"}


@router.post("/train")
async def trigger_training(
    model_name: str,
    background_tasks: BackgroundTasks,
    _: CurrentUser = Depends(),
):
    """Trigger a model training job (runs in background)."""
    job_id = str(uuid.uuid4())

    async def _mock_training():
        import asyncio
        await asyncio.sleep(2)
        _TRAINING_JOBS[job_id]["status"] = "running"
        await asyncio.sleep(5)
        _TRAINING_JOBS[job_id]["status"] = "completed"
        _TRAINING_JOBS[job_id]["completed_at"] = datetime.now(timezone.utc).isoformat()

    _TRAINING_JOBS[job_id] = {
        "job_id": job_id,
        "model_name": model_name,
        "status": "queued",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
    }

    background_tasks.add_task(_mock_training)
    return {"job_id": job_id, "model_name": model_name, "status": "queued"}


@router.get("/jobs/{job_id}")
async def get_training_job(job_id: str, _: CurrentUser = Depends()):
    if job_id not in _TRAINING_JOBS:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Training job not found")
    return _TRAINING_JOBS[job_id]


@router.post("/{model_name}/promote")
async def promote_model(
    model_name: str,
    target_stage: str = "production",
    _: CurrentUser = Depends(),
):
    if model_name not in _MODEL_REGISTRY:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Model not found")

    _MODEL_REGISTRY[model_name]["status"] = target_stage
    if target_stage == "production":
        for k, v in _MODEL_REGISTRY.items():
            if k != model_name:
                v["is_champion"] = False
        _MODEL_REGISTRY[model_name]["is_champion"] = True

    return {"message": f"Model {model_name} promoted to {target_stage}"}
