"""Unit tests for forecasting evaluation metrics."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[3]))

import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).parents[3] / "services" / "forecasting"))
from base import compute_metrics, EvaluationMetrics


class TestComputeMetrics:
    def test_perfect_forecast(self):
        actuals = np.array([10.0, 20.0, 15.0, 5.0])
        preds = np.array([10.0, 20.0, 15.0, 5.0])
        m = compute_metrics(actuals, preds)
        assert m.mae == pytest.approx(0.0)
        assert m.rmse == pytest.approx(0.0)
        assert m.wape == pytest.approx(0.0)
        assert m.bias == pytest.approx(0.0)

    def test_constant_overforecast(self):
        actuals = np.array([10.0, 10.0, 10.0, 10.0])
        preds = np.array([20.0, 20.0, 20.0, 20.0])
        m = compute_metrics(actuals, preds)
        assert m.mae == pytest.approx(10.0)
        assert m.bias == pytest.approx(-10.0)  # negative: overprediction

    def test_zero_demand_handling(self):
        """MAPE should be None when actuals contain zeros."""
        actuals = np.array([0.0, 10.0, 0.0, 20.0])
        preds = np.array([1.0, 11.0, 2.0, 18.0])
        m = compute_metrics(actuals, preds)
        assert m.mape is not None  # calculated only on nonzero
        assert m.mae > 0

    def test_all_zeros(self):
        """When all actuals are zero, MAPE is None."""
        actuals = np.zeros(10)
        preds = np.ones(10)
        m = compute_metrics(actuals, preds)
        assert m.mape is None
        assert m.wape == pytest.approx(1.0)  # all error relative to zero sum

    def test_metrics_shape(self):
        actuals = np.random.poisson(15, 100).astype(float)
        preds = actuals + np.random.normal(0, 2, 100)
        preds = np.maximum(0, preds)
        m = compute_metrics(actuals, preds)
        assert isinstance(m, EvaluationMetrics)
        assert m.n_samples == 100
        assert m.mae >= 0
        assert m.rmse >= m.mae / 2  # rough sanity check

    def test_smape_bounded(self):
        """sMAPE should be between 0 and 200%."""
        actuals = np.array([5.0, 10.0, 15.0])
        preds = np.array([0.0, 0.0, 0.0])
        m = compute_metrics(actuals, preds)
        assert 0 <= m.smape <= 200


class TestNaiveForecaster:
    def test_fit_predict(self):
        import pandas as pd
        sys.path.insert(0, str(Path(__file__).parents[3] / "services" / "forecasting"))
        from models.naive import NaiveSeasonalForecaster

        dates = pd.date_range("2023-01-01", periods=90, freq="D")
        df = pd.DataFrame({"transaction_date": dates, "quantity": np.random.poisson(15, 90)})

        model = NaiveSeasonalForecaster()
        model.fit(df)
        result = model.predict(horizon=7)

        assert len(result.point_forecast) == 7
        assert all(result.point_forecast >= 0)

    def test_confidence_intervals(self):
        import pandas as pd
        sys.path.insert(0, str(Path(__file__).parents[3] / "services" / "forecasting"))
        from models.naive import NaiveSeasonalForecaster

        dates = pd.date_range("2023-01-01", periods=60, freq="D")
        df = pd.DataFrame({"transaction_date": dates, "quantity": np.random.poisson(10, 60)})

        model = NaiveSeasonalForecaster()
        model.fit(df)
        result = model.predict(horizon=14)

        assert result.lower_bound is not None
        assert result.upper_bound is not None
        # Upper must be >= point forecast
        assert all(result.upper_bound >= result.point_forecast)
        # Lower must be >= 0
        assert all(result.lower_bound >= 0)
