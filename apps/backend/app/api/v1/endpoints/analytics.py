from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db
from app.models.supply_chain import (
    DemandForecast, InventoryItem, Product, ReplenishmentRecommendation, SalesTransaction, Store,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
async def get_overview(
    days: int = Query(30, ge=1, le=365),
    store_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    # Total sales value
    sales_query = select(func.sum(SalesTransaction.total_amount)).where(
        SalesTransaction.transaction_date >= start,
        SalesTransaction.transaction_date <= end,
    )
    if store_id:
        sales_query = sales_query.where(SalesTransaction.store_id == store_id)
    total_sales = (await db.execute(sales_query)).scalar_one() or 0.0

    # Inventory value
    inv_query = select(
        func.sum(InventoryItem.quantity_on_hand * InventoryItem.unit_cost)
    )
    if store_id:
        inv_query = inv_query.where(InventoryItem.store_id == store_id)
    inventory_value = (await db.execute(inv_query)).scalar_one() or 0.0

    # Stockout risk count
    stockout_query = select(func.count(InventoryItem.id)).where(
        InventoryItem.quantity_on_hand <= InventoryItem.reorder_point
    )
    if store_id:
        stockout_query = stockout_query.where(InventoryItem.store_id == store_id)
    stockout_risk_count = (await db.execute(stockout_query)).scalar_one() or 0

    # Overstock count
    overstock_query = select(func.count(InventoryItem.id)).where(
        InventoryItem.quantity_on_hand > InventoryItem.max_stock * 0.9
    )
    if store_id:
        overstock_query = overstock_query.where(InventoryItem.store_id == store_id)
    excess_count = (await db.execute(overstock_query)).scalar_one() or 0

    # Open replenishment recommendations
    reco_count = (
        await db.execute(
            select(func.count(ReplenishmentRecommendation.id)).where(
                ReplenishmentRecommendation.status == "pending"
            )
        )
    ).scalar_one() or 0

    # Forecast accuracy
    forecast_query = select(DemandForecast).where(
        DemandForecast.actual_value.isnot(None),
        DemandForecast.generated_at >= start,
    )
    forecasts = (await db.execute(forecast_query.limit(500))).scalars().all()
    if forecasts:
        import numpy as np
        actuals = [f.actual_value for f in forecasts]
        preds = [f.forecast_value for f in forecasts]
        mape = float(
            100
            - 100 * float(
                sum(abs(a - p) / max(a, 0.001) for a, p in zip(actuals, preds)) / len(actuals)
            )
        )
        forecast_accuracy = round(max(0.0, min(100.0, mape)), 1)
    else:
        forecast_accuracy = 0.0

    return {
        "total_sales_value": round(float(total_sales), 2),
        "forecasted_demand_units": 0.0,
        "inventory_value": round(float(inventory_value), 2),
        "inventory_turnover": round(float(total_sales) / max(float(inventory_value), 1) * 12, 2),
        "stockout_risk_count": stockout_risk_count,
        "excess_inventory_count": excess_count,
        "forecast_accuracy_pct": forecast_accuracy,
        "open_recommendations": reco_count,
        "period_days": days,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
    }


@router.get("/demand")
async def get_demand_trends(
    days: int = Query(90, ge=7, le=730),
    store_id: Optional[uuid.UUID] = None,
    product_id: Optional[uuid.UUID] = None,
    granularity: str = Query("day", pattern="^(day|week|month)$"),
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    trunc = func.date_trunc(granularity, SalesTransaction.transaction_date)
    query = (
        select(
            trunc.label("period"),
            func.sum(SalesTransaction.quantity).label("units"),
            func.sum(SalesTransaction.total_amount).label("revenue"),
        )
        .where(
            SalesTransaction.transaction_date >= start,
            SalesTransaction.transaction_date <= end,
        )
        .group_by("period")
        .order_by("period")
    )

    if store_id:
        query = query.where(SalesTransaction.store_id == store_id)
    if product_id:
        query = query.where(SalesTransaction.product_id == product_id)

    rows = (await db.execute(query)).all()

    return {
        "trends": [
            {
                "period": r.period.isoformat() if r.period else None,
                "units": int(r.units or 0),
                "revenue": round(float(r.revenue or 0), 2),
            }
            for r in rows
        ],
        "granularity": granularity,
        "period_days": days,
    }


@router.get("/inventory")
async def get_inventory_analytics(
    store_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    query = select(InventoryItem)
    if store_id:
        query = query.where(InventoryItem.store_id == store_id)

    items = (await db.execute(query.limit(10000))).scalars().all()

    total_value = sum(float(i.quantity_on_hand) * float(i.unit_cost) for i in items)
    healthy = sum(1 for i in items if i.reorder_point < i.quantity_on_hand <= i.max_stock * 0.9)
    at_risk = sum(1 for i in items if i.quantity_on_hand <= i.reorder_point)
    overstocked = sum(1 for i in items if i.quantity_on_hand > i.max_stock * 0.9)
    zero_stock = sum(1 for i in items if i.quantity_on_hand == 0)

    return {
        "total_skus": len(items),
        "total_inventory_value": round(total_value, 2),
        "healthy_count": healthy,
        "at_risk_count": at_risk,
        "overstocked_count": overstocked,
        "zero_stock_count": zero_stock,
        "distribution": {
            "healthy_pct": round(healthy / max(len(items), 1) * 100, 1),
            "at_risk_pct": round(at_risk / max(len(items), 1) * 100, 1),
            "overstocked_pct": round(overstocked / max(len(items), 1) * 100, 1),
            "zero_stock_pct": round(zero_stock / max(len(items), 1) * 100, 1),
        },
    }
