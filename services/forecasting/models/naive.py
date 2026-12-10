"""Naive seasonal baseline forecaster."""
from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecaster, ForecastResult


class NaiveSeasonalForecaster(BaseForecaster):
    """
    Naive seasonal baseline: forecast = same weekday value from previous week.
    If weekly pattern unavailable, falls back to seasonal average.
    """

    def __init__(self, seasonal_period: int = 7, n_seasons: int = 4):
        super().__init__(name="naive_seasonal")
        self.seasonal_period = seasonal_period
        self.n_seasons = n_seasons
        self._history: Optional[np.ndarray] = None
        self._last_date: Optional[pd.Timestamp] = None

    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "NaiveSeasonalForecaster":
        self._history = df[target_col].values.astype(float)
        if "transaction_date" in df.columns:
            self._last_date = pd.to_datetime(df["transaction_date"].iloc[-1])
        elif "date" in df.columns:
            self._last_date = pd.to_datetime(df["date"].iloc[-1])
        self._is_fitted = True
        self._fit_metadata = {"n_obs": len(self._history), "seasonal_period": self.seasonal_period}
        return self

    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self._is_fitted or self._history is None:
            raise RuntimeError("Model not fitted")

        preds = []
        h = self._history

        for i in range(horizon):
            # Average of same weekday across last n_seasons
            indices = []
            for s in range(1, self.n_seasons + 1):
                idx = len(h) - self.seasonal_period * s + (i % self.seasonal_period)
                if 0 <= idx < len(h):
                    indices.append(h[idx])

            if indices:
                pred = float(np.mean(indices))
            else:
                pred = float(np.mean(h[-self.seasonal_period:])) if len(h) >= self.seasonal_period else float(np.mean(h))

            preds.append(max(0.0, pred))

        preds_arr = np.array(preds)
        # Simple prediction interval: ±1 std of recent history
        std = float(np.std(h[-28:]) if len(h) >= 28 else np.std(h))

        if self._last_date is not None:
            dates = pd.date_range(self._last_date + pd.Timedelta(days=1), periods=horizon, freq="D")
        else:
            dates = pd.RangeIndex(horizon)

        return ForecastResult(
            forecast_dates=dates,
            point_forecast=preds_arr,
            lower_bound=np.maximum(0, preds_arr - 1.645 * std),
            upper_bound=preds_arr + 1.645 * std,
            model_name=self.name,
        )

    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"history": self._history, "last_date": self._last_date, "config": self.config}, f)

    def load(self, path: str) -> "NaiveSeasonalForecaster":
        with open(path, "rb") as f:
            state = pickle.load(f)
        self._history = state["history"]
        self._last_date = state["last_date"]
        self.config = state["config"]
        self._is_fitted = True
        return self
