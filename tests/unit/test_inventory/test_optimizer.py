"""Unit tests for inventory optimization engine."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[3]))

import pytest
import importlib, sys
sys.path.insert(0, str(Path(__file__).parents[3] / "services" / "inventory-optimization"))
from optimizer import (
    InventoryOptimizer,
    ProductInventoryContext,
    safety_stock_basic,
    safety_stock_variable_lead_time,
    reorder_point,
    service_level_to_z,
    stockout_probability,
    economic_order_quantity,
)


class TestSafetyStockFormulas:
    def test_basic_safety_stock_increases_with_service_level(self):
        ss_95 = safety_stock_basic(5.0, 7, 95.0)
        ss_99 = safety_stock_basic(5.0, 7, 99.0)
        assert ss_99 > ss_95

    def test_basic_safety_stock_increases_with_volatility(self):
        ss_low = safety_stock_basic(2.0, 7, 95.0)
        ss_high = safety_stock_basic(10.0, 7, 95.0)
        assert ss_high > ss_low

    def test_basic_safety_stock_non_negative(self):
        ss = safety_stock_basic(0.0, 7, 95.0)
        assert ss >= 0

    def test_variable_lead_time_vs_basic(self):
        """Variable lead time SS should exceed basic SS when σ_L > 0."""
        basic = safety_stock_basic(5.0, 7, 95.0)
        variable = safety_stock_variable_lead_time(10.0, 5.0, 7, 2.0, 95.0)
        assert variable >= basic

    def test_z_score_values(self):
        z_95 = service_level_to_z(95.0)
        z_99 = service_level_to_z(99.0)
        assert z_95 == pytest.approx(1.645, abs=0.01)
        assert z_99 == pytest.approx(2.326, abs=0.01)
        assert z_99 > z_95


class TestReorderPoint:
    def test_rop_formula(self):
        # ROP = d × L + SS
        d, L, ss = 10.0, 7, 15
        rop = reorder_point(d, L, ss)
        assert rop == pytest.approx(d * L + ss, abs=1)

    def test_rop_non_negative(self):
        rop = reorder_point(0.0, 0, 0)
        assert rop >= 0


class TestStockoutProbability:
    def test_high_stock_low_probability(self):
        prob = stockout_probability(1000, 10.0, 2.0, 7)
        assert prob < 0.01

    def test_zero_stock_high_probability(self):
        prob = stockout_probability(0, 10.0, 2.0, 7)
        assert prob > 0.9

    def test_probability_between_0_and_1(self):
        for stock in [0, 10, 50, 100, 500]:
            prob = stockout_probability(stock, 15.0, 5.0, 7)
            assert 0.0 <= prob <= 1.0


class TestEOQ:
    def test_eoq_decreases_with_higher_holding_cost(self):
        eoq_low = economic_order_quantity(1000, 5.0, 50.0, 0.1)
        eoq_high = economic_order_quantity(1000, 5.0, 50.0, 0.5)
        assert eoq_low > eoq_high

    def test_eoq_increases_with_higher_demand(self):
        eoq_low = economic_order_quantity(500, 5.0)
        eoq_high = economic_order_quantity(5000, 5.0)
        assert eoq_high > eoq_low

    def test_eoq_minimum_one(self):
        eoq = economic_order_quantity(0, 0)
        assert eoq >= 1


class TestInventoryOptimizer:
    def _make_context(self, stock: int = 50) -> ProductInventoryContext:
        return ProductInventoryContext(
            product_sku="SKU001",
            store_id="STR001",
            current_stock=stock,
            reserved_stock=5,
            on_order_qty=0,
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
            review_period_days=1,
        )

    def test_low_stock_triggers_reorder(self):
        ctx = self._make_context(stock=5)
        optimizer = InventoryOptimizer()
        plan = optimizer.compute_plan(ctx)
        assert plan.should_reorder is True
        assert plan.recommended_qty > 0

    def test_adequate_stock_no_reorder(self):
        ctx = self._make_context(stock=500)
        optimizer = InventoryOptimizer()
        plan = optimizer.compute_plan(ctx)
        assert plan.should_reorder is False
        assert plan.recommended_qty == 0

    def test_recommended_qty_respects_min_order(self):
        ctx = self._make_context(stock=0)
        optimizer = InventoryOptimizer()
        plan = optimizer.compute_plan(ctx)
        if plan.recommended_qty > 0:
            assert plan.recommended_qty >= ctx.min_order_qty

    def test_recommended_qty_respects_order_multiple(self):
        ctx = self._make_context(stock=0)
        optimizer = InventoryOptimizer()
        plan = optimizer.compute_plan(ctx)
        if plan.recommended_qty > 0:
            assert plan.recommended_qty % ctx.order_multiple == 0

    def test_calculation_breakdown_present(self):
        ctx = self._make_context(stock=10)
        optimizer = InventoryOptimizer()
        plan = optimizer.compute_plan(ctx)
        breakdown = plan.calculation_breakdown
        assert "daily_demand" in breakdown
        assert "safety_stock" in breakdown
        assert "reorder_point" in breakdown
        assert "z_score" in breakdown

    def test_stockout_risk_between_0_100(self):
        for stock in [0, 10, 50, 100, 500]:
            ctx = self._make_context(stock=stock)
            optimizer = InventoryOptimizer()
            plan = optimizer.compute_plan(ctx)
            assert 0.0 <= plan.stockout_risk_pct <= 100.0
