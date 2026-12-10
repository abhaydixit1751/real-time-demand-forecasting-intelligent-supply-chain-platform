from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import CurrentUser
from app.db.base import get_db
from app.models.supply_chain import Product, ProductCategory
from app.schemas.supply_chain import PaginatedResponse, ProductCreate, ProductRead

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=PaginatedResponse)
async def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    category_id: Optional[uuid.UUID] = None,
    search: Optional[str] = None,
    is_active: Optional[bool] = True,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    query = select(Product)
    count_query = select(func.count(Product.id))

    if category_id:
        query = query.where(Product.category_id == category_id)
        count_query = count_query.where(Product.category_id == category_id)
    if search:
        like = f"%{search}%"
        query = query.where(Product.name.ilike(like) | Product.sku.ilike(like))
        count_query = count_query.where(Product.name.ilike(like) | Product.sku.ilike(like))
    if is_active is not None:
        query = query.where(Product.is_active == is_active)
        count_query = count_query.where(Product.is_active == is_active)

    total = (await db.execute(count_query)).scalar_one()
    offset = (page - 1) * page_size
    items = (await db.execute(query.offset(offset).limit(page_size).order_by(Product.sku))).scalars().all()

    return PaginatedResponse(
        items=[ProductRead.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=ProductRead, status_code=201)
async def create_product(
    payload: ProductCreate,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    existing = (await db.execute(select(Product).where(Product.sku == payload.sku))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail=f"SKU {payload.sku} already exists")

    product = Product(**payload.model_dump())
    db.add(product)
    await db.flush()
    return product


@router.get("/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(),
):
    product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
