"""
Inventory Optimization Engine
Implements safety stock, reorder points, and replenishment recommendations.
All formulas are mathematically documented. No black-box calculations.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)


# ── Input/Output types ─────────────────────────────────────────────────────


@dataclass
class ProductInventoryContext:
    """All inputs needed to compute replenishment for one product-store."""
    product_sku: str
    store_id: str
    # Current inventory state
    current_stock: int
    reserved_stock: int = 0
    on_order_qty: int = 0
    # Demand forecast
    daily_forecast: float = 0.0
    forecast_std: float = 0.0  # std dev of daily demand
    # Supplier parameters
    lead_time_days: int = 7
    lead_time_std_days: float = 1.0
    min_order_qty: int = 1
    order_multiple: int = 1
    # Service & cost parameters
    service_level_pct: float = 95.0
    unit_cost: float = 1.0
    holding_cost_pct_annual: float = 0.25
    stockout_cost_per_unit: float = 5.0
    # Constraints
    max_stock: int = 10000
    review_period_days: int = 1


@dataclass
class ReplenishmentPlan:
    """Computed replenishment recommendation for one product-store."""
    product_sku: str
    store_id: str
    # Computed inventory metrics
    available_stock: int
    safety_stock: int
    reorder_point: int
    # Recommendation
    should_reorder: bool
    recommended_qty: int
    expected_stockout_days: Optional[float]
    stockout_risk_pct: float
    # Cost
    estimated_order_cost: float
    annual_holding_cost: float
    # Explanation
    calculation_breakdown: Dict[str, float]


# ── Service level → Z-score ────────────────────────────────────────────────


def service_level_to_z(service_level_pct: float) -> float:
    """
    Convert service level percentage to normal distribution z-score.
    Example: 95% → 1.645, 99% → 2.326
    """
    return float(stats.norm.ppf(service_level_pct / 100))


# ── Safety stock calculations ──────────────────────────────────────────────


def safety_stock_basic(
    demand_std_daily: float,
    lead_time_days: int,
    service_level_pct: float = 95.0,
) -> int:
    """
    Basic safety stock formula:
    SS = z × σ_d × √L

    Where:
    - z      = service level z-score
    - σ_d    = daily demand standard deviation
    - L      = supplier lead time in days

    Assumption: demand is normally distributed; lead time is deterministic.
    Reference: Chopra & Meindl (2016), Supply Chain Management, Ch. 11
    """
    z = service_level_to_z(service_level_pct)
    ss = z * demand_std_daily * math.sqrt(lead_time_days)
    return max(0, math.ceil(ss))


def safety_stock_variable_lead_time(
    demand_mean_daily: float,
    demand_std_daily: float,
    lead_time_mean: float,
    lead_time_std: float,
    service_level_pct: float = 95.0,
) -> int:
    """
    Safety stock accounting for both demand and lead-time variability:
    SS = z × √(L × σ_d² + d² × σ_L²)

    Where:
    - L      = average lead time (days)
    - σ_d    = daily demand std dev
    - d      = average daily demand
    - σ_L    = lead time std dev (days)

    Assumption: demand and lead time are independent random variables.
    """
    z = service_level_to_z(service_level_pct)
    combined_variance = (
        lead_time_mean * demand_std_daily**2
        + demand_mean_daily**2 * lead_time_std**2
    )
    ss = z * math.sqrt(combined_variance)
    return max(0, math.ceil(ss))


def safety_stock_forecast_error(
    forecast_error_std: float,
    lead_time_days: int,
    review_period_days: int = 1,
    service_level_pct: float = 95.0,
) -> int:
    """
    Safety stock based on forecast error (RMSE-based):
    SS = z × RMSE_forecast × √(L + R)

    Where R = review period in days.
    Use when forecast RMSE is available from model evaluation.
    """
    z = service_level_to_z(service_level_pct)
    ss = z * forecast_error_std * math.sqrt(lead_time_days + review_period_days)
    return max(0, math.ceil(ss))


# ── Reorder point ──────────────────────────────────────────────────────────


def reorder_point(
    demand_mean_daily: float,
    lead_time_days: int,
    safety_stock: int,
) -> int:
    """
    ROP = d × L + SS

    Where:
    - d  = average daily demand
    - L  = lead time in days
    - SS = safety stock

    This is the inventory level at which a replenishment order is triggered.
    """
    return max(0, math.ceil(demand_mean_daily * lead_time_days + safety_stock))


# ── Economic order quantity ────────────────────────────────────────────────


def economic_order_quantity(
    annual_demand: float,
    unit_cost: float,
    ordering_cost: float = 50.0,
    holding_cost_pct: float = 0.25,
) -> int:
    """
    Wilson EOQ formula:
    EOQ = √(2 × D × S / (h × c))

    Where:
    - D = annual demand (units)
    - S = ordering cost per order ($)
    - h = annual holding cost as fraction of unit value
    - c = unit cost

    Assumption: Constant demand, deterministic lead time, no quantity discounts.
    """
    if annual_demand <= 0 or unit_cost <= 0:
        return 1
    numerator = 2 * annual_demand * ordering_cost
    denominator = holding_cost_pct * unit_cost
    if denominator <= 0:
        return 1
    eoq = math.sqrt(numerator / denominator)
    return max(1, math.ceil(eoq))


# ── Stockout probability ───────────────────────────────────────────────────


def stockout_probability(
    current_stock: int,
    demand_mean_daily: float,
    demand_std_daily: float,
    lead_time_days: int,
) -> float:
    """
    Probability of stockout during lead time given current stock level.
    Models lead-time demand as Normal(μ_LT, σ_LT²):
      μ_LT = d × L
      σ_LT = σ_d × √L
    """
    mu_lt = demand_mean_daily * lead_time_days
    sigma_lt = demand_std_daily * math.sqrt(max(lead_time_days, 1))
    if sigma_lt <= 0:
        return 0.0 if current_stock >= mu_lt else 1.0
    prob = 1 - stats.norm.cdf(current_stock, loc=mu_lt, scale=sigma_lt)
    return max(0.0, min(1.0, float(prob)))


# ── Core optimizer ─────────────────────────────────────────────────────────


class InventoryOptimizer:
    """
    Computes replenishment recommendations for a list of product-store contexts.
    Uses forecast output as demand input.
    """

    def compute_plan(self, ctx: ProductInventoryContext) -> ReplenishmentPlan:
        d_mean = max(0.001, ctx.daily_forecast)
        d_std = max(0.001, ctx.forecast_std)
        lead = max(1, ctx.lead_time_days)

        # Safety stock (use variable lead time formula when σ_L is available)
        if ctx.lead_time_std_days > 0:
            ss = safety_stock_variable_lead_time(
                d_mean, d_std, lead, ctx.lead_time_std_days, ctx.service_level_pct
            )
        else:
            ss = safety_stock_basic(d_std, lead, ctx.service_level_pct)

        # Reorder point
        rop = reorder_point(d_mean, lead, ss)

        # Available stock (net of reserved)
        available = max(0, ctx.current_stock - ctx.reserved_stock)

        # Expected days until stockout
        if d_mean > 0:
            days_to_stockout = available / d_mean
        else:
            days_to_stockout = float("inf")

        # Should we reorder?
        # Trigger when available + on-order < ROP
        position = available + ctx.on_order_qty
        should_reorder = position <= rop

        # Recommended order quantity
        if should_reorder:
            # Target = ROP + (review_period × daily_demand) + SS
            target = rop + ctx.review_period_days * d_mean + ss
            raw_qty = max(0, math.ceil(target - position))
            # Apply min order quantity and order multiple
            raw_qty = max(raw_qty, ctx.min_order_qty)
            raw_qty = math.ceil(raw_qty / ctx.order_multiple) * ctx.order_multiple
            # Respect warehouse capacity
            raw_qty = min(raw_qty, ctx.max_stock - available)
            recommended_qty = max(0, raw_qty)
        else:
            recommended_qty = 0

        # Stockout risk
        risk = stockout_probability(available, d_mean, d_std, lead)

        # Cost estimates
        order_cost = recommended_qty * ctx.unit_cost if recommended_qty > 0 else 0.0
        avg_inventory = (rop + recommended_qty) / 2 if recommended_qty > 0 else available / 2
        annual_holding = avg_inventory * ctx.unit_cost * ctx.holding_cost_pct_annual

        return ReplenishmentPlan(
            product_sku=ctx.product_sku,
            store_id=ctx.store_id,
            available_stock=available,
            safety_stock=ss,
            reorder_point=rop,
            should_reorder=should_reorder,
            recommended_qty=recommended_qty,
            expected_stockout_days=days_to_stockout if days_to_stockout != float("inf") else None,
            stockout_risk_pct=round(risk * 100, 1),
            estimated_order_cost=round(order_cost, 2),
            annual_holding_cost=round(annual_holding, 2),
            calculation_breakdown={
                "daily_demand": round(d_mean, 3),
                "demand_std": round(d_std, 3),
                "lead_time_days": lead,
                "z_score": round(service_level_to_z(ctx.service_level_pct), 3),
                "safety_stock": ss,
                "reorder_point": rop,
                "inventory_position": position,
                "days_to_stockout": round(days_to_stockout, 1) if days_to_stockout != float("inf") else 9999,
            },
        )

    def bulk_optimize(
        self, contexts: List[ProductInventoryContext]
    ) -> List[ReplenishmentPlan]:
        """Compute replenishment plans for all contexts."""
        plans = []
        for ctx in contexts:
            try:
                plan = self.compute_plan(ctx)
                plans.append(plan)
            except Exception as e:
                logger.error(f"Failed to compute plan for {ctx.product_sku}/{ctx.store_id}: {e}")
        return plans

    def to_dataframe(self, plans: List[ReplenishmentPlan]) -> pd.DataFrame:
        rows = []
        for p in plans:
            row = {
                "product_sku": p.product_sku,
                "store_id": p.store_id,
                "available_stock": p.available_stock,
                "safety_stock": p.safety_stock,
                "reorder_point": p.reorder_point,
                "should_reorder": p.should_reorder,
                "recommended_qty": p.recommended_qty,
                "days_to_stockout": p.expected_stockout_days,
                "stockout_risk_pct": p.stockout_risk_pct,
                "estimated_order_cost": p.estimated_order_cost,
                "annual_holding_cost": p.annual_holding_cost,
            }
            row.update({f"calc_{k}": v for k, v in p.calculation_breakdown.items()})
            rows.append(row)
        return pd.DataFrame(rows)


# ── Demand segmentation ────────────────────────────────────────────────────


class DemandSegmenter:
    """
    Classifies products by demand pattern:
    - Fast moving: high average demand
    - Slow moving: low average demand
    - Intermittent: frequent zero demand periods
    - Seasonal: strong seasonal pattern
    - High volatility: CV > threshold
    - Stable: low CV
    """

    def segment(self, daily_df: pd.DataFrame, target_col: str = "quantity") -> pd.Series:
        """
        Input:  daily demand DataFrame (one product)
        Output: segment label
        """
        y = daily_df[target_col].values
        if len(y) < 14:
            return "unknown"

        mean_demand = float(np.mean(y))
        std_demand = float(np.std(y))
        cv = std_demand / (mean_demand + 1e-6)
        zero_pct = float(np.mean(y == 0))

        # Intermittent demand (Syntetos-Boylan classification)
        if zero_pct > 0.5:
            # Further classify intermittent as lumpy vs intermittent
            nonzero = y[y > 0]
            if len(nonzero) > 1:
                demand_cv = float(np.std(nonzero) / (np.mean(nonzero) + 1e-6))
                if demand_cv > 0.49:
                    return "lumpy"
            return "intermittent"

        # Check for strong seasonality (compare 7-day std to baseline)
        if len(y) >= 28:
            dow_means = [np.mean(y[i::7]) for i in range(7)]
            seasonal_range = max(dow_means) - min(dow_means)
            if seasonal_range > mean_demand * 0.3:
                return "seasonal"

        if cv > 0.5:
            return "high_volatility"

        if mean_demand >= 20:
            return "fast_moving"
        elif mean_demand >= 5:
            return "medium_moving"
        else:
            return "slow_moving"

    def segment_bulk(
        self, daily_df: pd.DataFrame, group_cols: List[str], target_col: str = "quantity"
    ) -> pd.DataFrame:
        """Segment all product-store combinations in a DataFrame."""
        result = []
        for keys, group in daily_df.groupby(group_cols):
            segment = self.segment(group, target_col)
            row = {col: k for col, k in zip(group_cols, (keys if isinstance(keys, tuple) else [keys]))}
            row["segment"] = segment
            row["mean_demand"] = float(group[target_col].mean())
            row["cv"] = float(group[target_col].std() / (group[target_col].mean() + 1e-6))
            row["zero_pct"] = float((group[target_col] == 0).mean())
            result.append(row)
        return pd.DataFrame(result)


# ── Anomaly detection ──────────────────────────────────────────────────────


class DemandAnomalyDetector:
    """
    Detects anomalous demand points using Isolation Forest.
    Reports anomaly scores and identifies likely causes.
    """

    def __init__(self, contamination: float = 0.05, random_state: int = 42):
        self.contamination = contamination
        self.random_state = random_state
        self._model = None

    def fit_predict(self, df: pd.DataFrame, feature_cols: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Fit Isolation Forest and return df with anomaly_score and is_anomaly columns.
        """
        try:
            from sklearn.ensemble import IsolationForest
        except ImportError:
            raise ImportError("scikit-learn required: pip install scikit-learn")

        if feature_cols is None:
            feature_cols = ["quantity"]

        X = df[feature_cols].fillna(0).values

        self._model = IsolationForest(
            contamination=self.contamination,
            random_state=self.random_state,
            n_estimators=100,
        )
        df = df.copy()
        df["anomaly_score"] = -self._model.fit_predict(X)  # 1=anomaly, -1=normal → flip
        df["is_anomaly"] = df["anomaly_score"] > 0
        df["anomaly_confidence"] = self._model.score_samples(X)  # lower = more anomalous
        return df


if __name__ == "__main__":
    # Test the optimizer
    from scipy import stats  # noqa

    ctx = ProductInventoryContext(
        product_sku="SKU001",
        store_id="STR001",
        current_stock=50,
        reserved_stock=5,
        daily_forecast=15.0,
        forecast_std=4.0,
        lead_time_days=7,
        lead_time_std_days=1.0,
        min_order_qty=12,
        order_multiple=12,
        service_level_pct=95.0,
        unit_cost=5.0,
        holding_cost_pct_annual=0.25,
        max_stock=500,
    )

    optimizer = InventoryOptimizer()
    plan = optimizer.compute_plan(ctx)

    print("\nInventory Optimization Plan:")
    print(f"  Product: {plan.product_sku} @ {plan.store_id}")
    print(f"  Available stock: {plan.available_stock}")
    print(f"  Safety stock: {plan.safety_stock}")
    print(f"  Reorder point: {plan.reorder_point}")
    print(f"  Should reorder: {plan.should_reorder}")
    print(f"  Recommended qty: {plan.recommended_qty}")
    print(f"  Days to stockout: {plan.expected_stockout_days:.1f}" if plan.expected_stockout_days else "  Days to stockout: N/A")
    print(f"  Stockout risk: {plan.stockout_risk_pct}%")
    print(f"  Order cost: ${plan.estimated_order_cost:.2f}")
    print(f"\nCalculation breakdown:")
    for k, v in plan.calculation_breakdown.items():
        print(f"    {k}: {v}")
