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
    DemandForecast, InventoryItem, Product, ReplenishmentRecommendation,
)
from app.schemas.supply_chain import (
    PaginatedResponse,
    ReplenishmentApproval,
    ReplenishmentRecommendationRead,
    ScenarioRequest,
    ScenarioResult,
)

router = APIRouter(prefix="/replenishment", tags=["Replenishment"])


@router.get("/recommendations", response_model=PaginatedResponse)
async def list_recommendations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    store_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    query = select(ReplenishmentRecommendation)
    count_query = select(func.count(ReplenishmentRecommendation.id))

    if store_id:
        query = query.where(ReplenishmentRecommendation.store_id == store_id)
        count_query = count_query.where(ReplenishmentRecommendation.store_id == store_id)
    if status:
        query = query.where(ReplenishmentRecommendation.status == status)
        count_query = count_query.where(ReplenishmentRecommendation.status == status)

    total = (await db.execute(count_query)).scalar_one()
    offset = (page - 1) * page_size
    items = (
        await db.execute(
            query.order_by(ReplenishmentRecommendation.stockout_risk_pct.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse(
        items=[ReplenishmentRecommendationRead.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("/optimize")
async def run_optimization(
    store_id: Optional[uuid.UUID] = None,
    service_level_pct: float = Query(95.0, ge=50, le=99.9),
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(),
):
    """Generate replenishment recommendations for all at-risk items."""
    inv_query = select(InventoryItem).where(
        InventoryItem.quantity_on_hand <= InventoryItem.reorder_point
    )
    if store_id:
        inv_query = inv_query.where(InventoryItem.store_id == store_id)

    items = (await inv_query.limit(500)).all() if False else (await db.execute(inv_query.limit(500))).scalars().all()

    created = 0
    for item in items:
        # Service-level z-score lookup (approximate)
        z_scores = {95.0: 1.645, 97.5: 1.960, 99.0: 2.326, 99.9: 3.090}
        z = min(z_scores.items(), key=lambda kv: abs(kv[0] - service_level_pct))[1]

        avg_demand = max(item.quantity_on_hand / 30, 1.0)
        lead_time = 7

        safety_stock = int(z * avg_demand * (lead_time ** 0.5))
        reorder_qty = max(item.min_order_qty if hasattr(item, "min_order_qty") else 1,
                          int(avg_demand * lead_time + safety_stock - item.quantity_on_hand))

        stockout_days = int(item.quantity_on_hand / max(avg_demand, 0.1))
        expected_stockout = datetime.now(timezone.utc) + timedelta(days=stockout_days)
        risk_pct = max(0.0, min(100.0, (1 - item.quantity_on_hand / max(item.reorder_point * 2, 1)) * 100))

        reco = ReplenishmentRecommendation(
            product_id=item.product_id,
            store_id=item.store_id,
            current_stock=item.quantity_on_hand,
            safety_stock=safety_stock,
            reorder_point=item.reorder_point,
            recommended_qty=reorder_qty,
            expected_stockout_date=expected_stockout,
            stockout_risk_pct=round(risk_pct, 1),
            estimated_cost=0,
            status="pending",
        )
        db.add(reco)
        created += 1

    await db.flush()
    return {"message": f"Generated {created} replenishment recommendations", "count": created}


@router.post("/approve")
async def approve_recommendation(
    payload: ReplenishmentApproval,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(),
):
    reco = (
        await db.execute(
            select(ReplenishmentRecommendation).where(
                ReplenishmentRecommendation.id == payload.recommendation_id
            )
        )
    ).scalar_one_or_none()

    if not reco:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Recommendation not found")

    reco.status = payload.action
    reco.approved_by = current_user.id
    reco.approved_at = datetime.now(timezone.utc)
    if payload.modified_qty and payload.action == "modify":
        reco.recommended_qty = payload.modified_qty
        reco.status = "approved"
    if payload.notes:
        reco.notes = payload.notes

    await db.flush()
    return {"message": f"Recommendation {payload.action}d successfully"}


@router.post("/simulate")
async def simulate_scenario(
    payload: ScenarioRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    """Simulate inventory scenario impact."""
    demand_multiplier = 1 + payload.demand_growth_pct / 100
    lead_time_factor = 1 + payload.lead_time_delta_days / 7
    promo_multiplier = 1 + payload.promotional_uplift_pct / 100

    combined_demand_change = demand_multiplier * promo_multiplier - 1

    z_scores = {95.0: 1.645, 97.5: 1.960, 99.0: 2.326}
    z = min(z_scores.items(), key=lambda kv: abs(kv[0] - payload.service_level_pct))[1]

    safety_stock_impact = z * lead_time_factor - z
    inventory_level_change = combined_demand_change * 1.2 + safety_stock_impact * 0.3

    stockout_prob = max(0, min(100, 100 - payload.service_level_pct + combined_demand_change * 10))
    holding_cost_change = inventory_level_change * 0.25

    return ScenarioResult(
        scenario_name=payload.name,
        forecasted_demand_change_pct=round(combined_demand_change * 100, 1),
        inventory_level_change_pct=round(inventory_level_change * 100, 1),
        stockout_probability_pct=round(stockout_prob, 1),
        holding_cost_change_pct=round(holding_cost_change * 100, 1),
        replenishment_qty_change_pct=round(combined_demand_change * 100 * lead_time_factor, 1),
        estimated_working_capital=payload.budget_constraint or 0.0,
    )
