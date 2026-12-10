from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db
from app.models.supply_chain import DemandForecast, InventoryItem, Product, Store
from app.schemas.supply_chain import ForecastRequest, ForecastResponse, ForecastPoint

router = APIRouter(prefix="/forecasts", tags=["Forecasts"])


async def _run_forecast(
    product_id: uuid.UUID,
    store_id: uuid.UUID,
    model_name: str,
    horizon_days: int,
    db: AsyncSession,
) -> list[DemandForecast]:
    """Generate forecasts using the services layer."""
    import sys
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))

    try:
        from services.forecasting.model_registry import ForecastModelRegistry
        registry = ForecastModelRegistry()
        forecasts = await registry.generate_forecast(
            product_id=product_id,
            store_id=store_id,
            model_name=model_name,
            horizon_days=horizon_days,
            db=db,
        )
        return forecasts
    except Exception as e:
        # Fallback to lightweight inline forecast
        return await _inline_forecast(product_id, store_id, model_name, horizon_days, db)


async def _inline_forecast(
    product_id: uuid.UUID,
    store_id: uuid.UUID,
    model_name: str,
    horizon_days: int,
    db: AsyncSession,
) -> list[DemandForecast]:
    """Lightweight forecast using historical average as baseline."""
    from sqlalchemy import text
    import numpy as np

    # Get recent 90-day history for this product+store
    history_result = await db.execute(
        select(
            func.date_trunc("day", __import__("app.models.supply_chain", fromlist=["SalesTransaction"]).SalesTransaction.transaction_date).label("day"),
            func.sum(__import__("app.models.supply_chain", fromlist=["SalesTransaction"]).SalesTransaction.quantity).label("qty"),
        )
        .where(
            __import__("app.models.supply_chain", fromlist=["SalesTransaction"]).SalesTransaction.product_id == product_id,
            __import__("app.models.supply_chain", fromlist=["SalesTransaction"]).SalesTransaction.store_id == store_id,
        )
        .group_by("day")
        .order_by("day")
        .limit(90)
    )
    rows = history_result.all()

    if rows:
        qtys = [r.qty for r in rows]
        mean_demand = float(np.mean(qtys))
        std_demand = float(np.std(qtys)) if len(qtys) > 1 else mean_demand * 0.2
    else:
        mean_demand = 10.0
        std_demand = 2.0

    base = datetime.now(timezone.utc)
    forecasts = []
    for i in range(1, horizon_days + 1):
        fdate = base + timedelta(days=i)
        # Simple seasonal adjustment: weekends 20% lower
        dow_factor = 0.8 if fdate.weekday() >= 5 else 1.0
        val = max(0.0, mean_demand * dow_factor)
        p10 = max(0.0, val - 1.65 * std_demand)
        p90 = val + 1.65 * std_demand

        forecast = DemandForecast(
            product_id=product_id,
            store_id=store_id,
            model_id=f"{model_name}-inline",
            model_name=model_name,
            forecast_date=fdate,
            forecast_value=round(val, 2),
            forecast_p10=round(p10, 2),
            forecast_p50=round(val, 2),
            forecast_p90=round(p90, 2),
            horizon_days=i,
        )
        db.add(forecast)
        forecasts.append(forecast)

    await db.flush()
    return forecasts


@router.post("/generate", response_model=ForecastResponse, status_code=201)
async def generate_forecast(
    payload: ForecastRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    forecasts = await _inline_forecast(
        payload.product_id, payload.store_id, payload.model_name, payload.horizon_days, db
    )

    points = [
        ForecastPoint(
            forecast_date=f.forecast_date,
            forecast_value=f.forecast_value,
            forecast_p10=f.forecast_p10,
            forecast_p50=f.forecast_p50,
            forecast_p90=f.forecast_p90,
        )
        for f in forecasts
    ]

    return ForecastResponse(
        id=forecasts[0].id if forecasts else uuid.uuid4(),
        product_id=payload.product_id,
        store_id=payload.store_id,
        model_name=payload.model_name,
        horizon_days=payload.horizon_days,
        generated_at=datetime.now(timezone.utc),
        forecasts=points,
    )


@router.get("", response_model=dict)
async def list_forecasts(
    product_id: Optional[uuid.UUID] = None,
    store_id: Optional[uuid.UUID] = None,
    model_name: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    query = select(DemandForecast)
    count_query = select(func.count(DemandForecast.id))

    if product_id:
        query = query.where(DemandForecast.product_id == product_id)
        count_query = count_query.where(DemandForecast.product_id == product_id)
    if store_id:
        query = query.where(DemandForecast.store_id == store_id)
        count_query = count_query.where(DemandForecast.store_id == store_id)
    if model_name:
        query = query.where(DemandForecast.model_name == model_name)
        count_query = count_query.where(DemandForecast.model_name == model_name)

    total = (await db.execute(count_query)).scalar_one()
    offset = (page - 1) * page_size
    items = (
        await db.execute(
            query.order_by(DemandForecast.generated_at.desc()).offset(offset).limit(page_size)
        )
    ).scalars().all()

    return {
        "items": [
            {
                "id": str(f.id),
                "product_id": str(f.product_id),
                "store_id": str(f.store_id),
                "model_name": f.model_name,
                "forecast_date": f.forecast_date.isoformat(),
                "forecast_value": f.forecast_value,
                "forecast_p10": f.forecast_p10,
                "forecast_p90": f.forecast_p90,
                "generated_at": f.generated_at.isoformat(),
            }
            for f in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/accuracy")
async def get_forecast_accuracy(
    model_name: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    """Calculate forecast accuracy for forecasts with actual values."""
    import numpy as np

    query = select(DemandForecast).where(DemandForecast.actual_value.isnot(None))
    if model_name:
        query = query.where(DemandForecast.model_name == model_name)

    forecasts = (await db.execute(query.limit(1000))).scalars().all()

    if not forecasts:
        return {"message": "No actuals available yet", "metrics": {}}

    actuals = np.array([f.actual_value for f in forecasts])
    preds = np.array([f.forecast_value for f in forecasts])

    mae = float(np.mean(np.abs(actuals - preds)))
    rmse = float(np.sqrt(np.mean((actuals - preds) ** 2)))

    nonzero = actuals != 0
    mape = float(np.mean(np.abs((actuals[nonzero] - preds[nonzero]) / actuals[nonzero])) * 100) if nonzero.any() else None
    bias = float(np.mean(preds - actuals))

    return {
        "model_name": model_name or "all",
        "n_forecasts": len(forecasts),
        "metrics": {
            "mae": round(mae, 3),
            "rmse": round(rmse, 3),
            "mape_pct": round(mape, 2) if mape is not None else None,
            "bias": round(bias, 3),
        },
    }
