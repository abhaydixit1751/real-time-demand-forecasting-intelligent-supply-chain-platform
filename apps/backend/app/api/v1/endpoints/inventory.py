from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db
from app.models.supply_chain import InventoryItem
from app.schemas.supply_chain import InventoryAdjustment, InventoryRead, PaginatedResponse

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get("", response_model=PaginatedResponse)
async def list_inventory(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    store_id: Optional[uuid.UUID] = None,
    low_stock_only: bool = False,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    query = select(InventoryItem)
    count_query = select(func.count(InventoryItem.id))

    if store_id:
        query = query.where(InventoryItem.store_id == store_id)
        count_query = count_query.where(InventoryItem.store_id == store_id)
    if low_stock_only:
        query = query.where(InventoryItem.quantity_on_hand <= InventoryItem.reorder_point)
        count_query = count_query.where(InventoryItem.quantity_on_hand <= InventoryItem.reorder_point)

    total = (await db.execute(count_query)).scalar_one()
    offset = (page - 1) * page_size
    items = (await db.execute(query.offset(offset).limit(page_size))).scalars().all()

    return PaginatedResponse(
        items=[InventoryRead.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.get("/risk")
async def get_inventory_risk(
    store_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    """Return inventory risk summary: stockout and overstock counts."""
    query = select(InventoryItem)
    if store_id:
        query = query.where(InventoryItem.store_id == store_id)

    items = (await db.execute(query)).scalars().all()

    stockout_risk = sum(1 for i in items if i.quantity_on_hand <= i.reorder_point)
    overstock = sum(1 for i in items if i.quantity_on_hand > i.max_stock * 0.9)
    healthy = len(items) - stockout_risk - overstock

    return {
        "total_skus": len(items),
        "stockout_risk": stockout_risk,
        "overstock_risk": overstock,
        "healthy": max(0, healthy),
        "stockout_risk_pct": round(stockout_risk / max(len(items), 1) * 100, 1),
        "overstock_risk_pct": round(overstock / max(len(items), 1) * 100, 1),
    }


@router.post("/adjustments", status_code=201)
async def create_adjustment(
    payload: InventoryAdjustment,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    result = await db.execute(
        select(InventoryItem).where(
            InventoryItem.product_id == payload.product_id,
            InventoryItem.store_id == payload.store_id,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Inventory item not found")

    item.quantity_on_hand = max(0, item.quantity_on_hand + payload.quantity_delta)
    await db.flush()
    return {"message": "Adjustment applied", "new_quantity": item.quantity_on_hand}
