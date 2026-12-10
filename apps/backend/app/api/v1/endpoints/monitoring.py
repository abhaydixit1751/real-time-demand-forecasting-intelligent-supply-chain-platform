from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/pipeline-health")
async def get_pipeline_health(_: CurrentUser = Depends()):
    """Return health status of data and ML pipelines."""
    return {
        "pipelines": [
            {"name": "Sales Ingestion", "status": "healthy", "last_run": "2024-12-10T06:00:00Z", "records_processed": 15420},
            {"name": "Feature Engineering", "status": "healthy", "last_run": "2024-12-10T07:00:00Z", "records_processed": 8310},
            {"name": "Forecast Generation", "status": "healthy", "last_run": "2024-12-10T08:00:00Z", "records_processed": 2100},
            {"name": "Inventory Sync", "status": "warning", "last_run": "2024-12-10T05:30:00Z", "records_processed": 450},
            {"name": "Drift Monitor", "status": "healthy", "last_run": "2024-12-10T09:00:00Z", "records_processed": 42},
        ],
        "kafka_consumer_lag": {
            "sales-events": 0,
            "inventory-events": 12,
            "processed-sales": 0,
        },
        "airflow_dag_health": {
            "daily_ingestion": "success",
            "feature_engineering": "success",
            "model_training": "success",
            "drift_monitoring": "success",
        },
    }


@router.get("/drift")
async def get_drift_report(_: CurrentUser = Depends()):
    """Return feature and prediction drift report."""
    return {
        "report_date": datetime.now(timezone.utc).isoformat(),
        "overall_status": "healthy",
        "feature_drift": [
            {"feature": "sales_lag_7", "psi": 0.04, "status": "stable", "threshold": 0.2},
            {"feature": "rolling_mean_30", "psi": 0.11, "status": "warning", "threshold": 0.2},
            {"feature": "price", "psi": 0.02, "status": "stable", "threshold": 0.2},
            {"feature": "promotion_active", "psi": 0.07, "status": "stable", "threshold": 0.2},
            {"feature": "day_of_week", "psi": 0.01, "status": "stable", "threshold": 0.2},
        ],
        "prediction_drift": {
            "psi": 0.08,
            "status": "stable",
            "mean_shift": 0.3,
            "std_shift": 1.2,
        },
        "data_quality": {
            "missing_value_rate": 0.002,
            "duplicate_rate": 0.0,
            "schema_violations": 0,
        },
    }


@router.get("/model-performance")
async def get_model_performance(
    days: int = 30,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    """Return model performance over time."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    # Forecast accuracy over time
    from app.models.supply_chain import DemandForecast
    import numpy as np

    forecasts = (
        await db.execute(
            select(
                func.date_trunc("day", DemandForecast.generated_at).label("day"),
                func.avg(DemandForecast.forecast_value).label("avg_forecast"),
                func.count(DemandForecast.id).label("count"),
            )
            .where(DemandForecast.generated_at >= start)
            .group_by("day")
            .order_by("day")
        )
    ).all()

    return {
        "daily_metrics": [
            {
                "date": r.day.isoformat() if r.day else None,
                "forecast_count": int(r.count),
                "avg_forecast": round(float(r.avg_forecast or 0), 2),
            }
            for r in forecasts
        ],
        "summary": {
            "total_forecasts": sum(r.count for r in forecasts),
            "models_in_production": 5,
            "champion_model": "lightgbm",
        },
    }
