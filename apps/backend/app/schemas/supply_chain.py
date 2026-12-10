from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


# ── Common ─────────────────────────────────────────────────────────────────


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    pages: int


# ── Store ──────────────────────────────────────────────────────────────────


class StoreCreate(BaseModel):
    code: str = Field(max_length=50)
    name: str = Field(max_length=255)
    region: str
    city: str
    state: Optional[str] = None
    country: str = "US"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    store_type: str = "retail"


class StoreRead(StoreCreate):
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Product ────────────────────────────────────────────────────────────────


class ProductCreate(BaseModel):
    sku: str = Field(max_length=100)
    name: str = Field(max_length=500)
    description: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    base_price: Decimal = Field(ge=0)
    unit_cost: Decimal = Field(ge=0)
    min_order_qty: int = Field(ge=1, default=1)
    order_multiple: int = Field(ge=1, default=1)
    lead_time_days: int = Field(ge=0, default=7)


class ProductRead(ProductCreate):
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Inventory ──────────────────────────────────────────────────────────────


class InventoryRead(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    store_id: uuid.UUID
    quantity_on_hand: int
    quantity_reserved: int
    quantity_on_order: int
    reorder_point: int
    safety_stock: int
    max_stock: int
    unit_cost: Decimal
    days_of_inventory: Optional[float] = None
    stockout_risk: Optional[float] = None
    updated_at: datetime
    model_config = {"from_attributes": True}


class InventoryAdjustment(BaseModel):
    product_id: uuid.UUID
    store_id: uuid.UUID
    quantity_delta: int
    reason: str
    notes: Optional[str] = None


# ── Forecast ───────────────────────────────────────────────────────────────


class ForecastRequest(BaseModel):
    product_id: uuid.UUID
    store_id: uuid.UUID
    model_name: str = "lightgbm"
    horizon_days: int = Field(ge=1, le=90, default=28)
    include_confidence: bool = True


class ForecastPoint(BaseModel):
    forecast_date: datetime
    forecast_value: float
    forecast_p10: Optional[float] = None
    forecast_p50: Optional[float] = None
    forecast_p90: Optional[float] = None


class ForecastResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    store_id: uuid.UUID
    model_name: str
    horizon_days: int
    generated_at: datetime
    forecasts: List[ForecastPoint]
    mae: Optional[float] = None
    rmse: Optional[float] = None
    model_config = {"from_attributes": True}


# ── Replenishment ──────────────────────────────────────────────────────────


class ReplenishmentRecommendationRead(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    store_id: uuid.UUID
    generated_at: datetime
    current_stock: int
    safety_stock: int
    reorder_point: int
    recommended_qty: int
    expected_stockout_date: Optional[datetime]
    stockout_risk_pct: float
    estimated_cost: Decimal
    status: str
    model_config = {"from_attributes": True}


class ReplenishmentApproval(BaseModel):
    recommendation_id: uuid.UUID
    action: str = Field(pattern="^(approve|reject|modify)$")
    modified_qty: Optional[int] = None
    notes: Optional[str] = None


# ── Analytics ──────────────────────────────────────────────────────────────


class AnalyticsOverview(BaseModel):
    total_sales_value: float
    forecasted_demand_units: float
    inventory_value: float
    inventory_turnover: float
    stockout_risk_count: int
    excess_inventory_count: int
    forecast_accuracy_pct: float
    open_recommendations: int
    period_start: datetime
    period_end: datetime


class DemandTrend(BaseModel):
    date: datetime
    actual_sales: float
    forecasted_demand: float
    store_id: Optional[uuid.UUID] = None
    product_id: Optional[uuid.UUID] = None


# ── Simulation ─────────────────────────────────────────────────────────────


class PromotionSimulationRequest(BaseModel):
    product_ids: List[uuid.UUID]
    store_ids: List[uuid.UUID]
    discount_pct: float = Field(ge=0, le=100)
    start_date: datetime
    duration_days: int = Field(ge=1, le=90)


class PromotionSimulationResult(BaseModel):
    baseline_units: float
    simulated_units: float
    lift_pct: float
    baseline_revenue: float
    simulated_revenue: float
    stockout_risk_increase: float
    inventory_impact_days: float
    assumptions: List[str]


class ScenarioRequest(BaseModel):
    name: str
    demand_growth_pct: float = 0.0
    lead_time_delta_days: int = 0
    service_level_pct: float = 95.0
    promotional_uplift_pct: float = 0.0
    budget_constraint: Optional[float] = None


class ScenarioResult(BaseModel):
    scenario_name: str
    forecasted_demand_change_pct: float
    inventory_level_change_pct: float
    stockout_probability_pct: float
    holding_cost_change_pct: float
    replenishment_qty_change_pct: float
    estimated_working_capital: float
