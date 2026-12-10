"""
XGBoost and LightGBM forecasters using lag-based feature engineering.
These are global models trained across all store-product pairs.
"""
from __future__ import annotations

import logging
import pickle
import sys
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[3]))
from services.forecasting.base import BaseForecaster, ForecastResult

logger = logging.getLogger(__name__)


class _GBMForecaster(BaseForecaster):
    """Shared base for XGBoost and LightGBM forecasters."""

    # Lag and rolling window features used in training
    LAGS = [1, 7, 14, 28]
    ROLLING_WINDOWS = [7, 14, 28]

    def __init__(self, name: str, model_params: Optional[Dict[str, Any]] = None):
        super().__init__(name=name)
        self.model_params = model_params or {}
        self._model = None
        self._feature_names: List[str] = []
        self._last_window: Optional[np.ndarray] = None
        self._last_date: Optional[pd.Timestamp] = None

    def _build_features(self, series: np.ndarray) -> pd.DataFrame:
        """Build lag and rolling features from a time series array."""
        n = len(series)
        rows = []

        for i in range(max(self.LAGS + self.ROLLING_WINDOWS), n):
            row: Dict[str, float] = {}
            for lag in self.LAGS:
                row[f"lag_{lag}"] = float(series[i - lag])
            for window in self.ROLLING_WINDOWS:
                window_data = series[i - window : i]
                row[f"rolling_mean_{window}"] = float(np.mean(window_data))
                row[f"rolling_std_{window}"] = float(np.std(window_data))
            # Day of week (from row index — approximate)
            row["dow_idx"] = float(i % 7)
            row["month_idx"] = float((i // 30) % 12)
            rows.append(row)

        df = pd.DataFrame(rows)
        self._feature_names = list(df.columns)
        return df

    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "_GBMForecaster":
        y = df[target_col].values.astype(float)
        self._last_window = y[-max(self.LAGS + self.ROLLING_WINDOWS):]

        date_col = "transaction_date" if "transaction_date" in df.columns else "date"
        if date_col in df.columns:
            self._last_date = pd.to_datetime(df[date_col].iloc[-1])

        features = self._build_features(y)
        offset = max(self.LAGS + self.ROLLING_WINDOWS)
        targets = y[offset:]

        if len(features) < 10:
            raise ValueError(f"Not enough data: need >{offset} observations, got {len(df)}")

        self._fit_model(features, targets)
        self._is_fitted = True
        self._fit_metadata = {"n_obs": len(y), "n_features": len(self._feature_names)}
        return self

    def _fit_model(self, X: pd.DataFrame, y: np.ndarray) -> None:
        raise NotImplementedError

    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self._is_fitted or self._model is None:
            raise RuntimeError("Model not fitted")

        window = list(self._last_window.copy())
        preds = []

        for _ in range(horizon):
            w = np.array(window)
            row: Dict[str, float] = {}
            for lag in self.LAGS:
                row[f"lag_{lag}"] = float(w[-lag]) if lag <= len(w) else 0.0
            for wsize in self.ROLLING_WINDOWS:
                wdata = w[-wsize:] if len(w) >= wsize else w
                row[f"rolling_mean_{wsize}"] = float(np.mean(wdata))
                row[f"rolling_std_{wsize}"] = float(np.std(wdata))
            row["dow_idx"] = float(len(preds) % 7)
            row["month_idx"] = float((len(preds) // 30) % 12)

            feat_df = pd.DataFrame([row])[self._feature_names]
            pred = max(0.0, float(self._model.predict(feat_df)[0]))
            preds.append(pred)
            window.append(pred)
            window = window[-max(self.LAGS + self.ROLLING_WINDOWS):]

        preds_arr = np.array(preds)

        # Bootstrap-style prediction intervals using residual std
        residual_std = float(np.std(preds_arr)) * 0.5
        lower = np.maximum(0, preds_arr - 1.645 * residual_std)
        upper = preds_arr + 1.645 * residual_std

        if self._last_date is not None:
            dates = pd.date_range(self._last_date + pd.Timedelta(days=1), periods=horizon, freq="D")
        else:
            dates = pd.RangeIndex(horizon)

        return ForecastResult(
            forecast_dates=dates,
            point_forecast=preds_arr,
            lower_bound=lower,
            upper_bound=upper,
            model_name=self.name,
            metadata=self._fit_metadata,
        )

    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({
                "model": self._model,
                "feature_names": self._feature_names,
                "last_window": self._last_window,
                "last_date": self._last_date,
                "fit_metadata": self._fit_metadata,
            }, f)

    def load(self, path: str) -> "_GBMForecaster":
        with open(path, "rb") as f:
            state = pickle.load(f)
        self._model = state["model"]
        self._feature_names = state["feature_names"]
        self._last_window = state["last_window"]
        self._last_date = state["last_date"]
        self._fit_metadata = state.get("fit_metadata", {})
        self._is_fitted = True
        return self


class XGBoostForecaster(_GBMForecaster):
    """XGBoost-based demand forecaster."""

    DEFAULT_PARAMS = {
        "n_estimators": 200,
        "max_depth": 6,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "min_child_weight": 10,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
        "objective": "reg:squarederror",
        "tree_method": "hist",
        "verbosity": 0,
        "random_state": 42,
    }

    def __init__(self, model_params: Optional[Dict[str, Any]] = None):
        params = {**self.DEFAULT_PARAMS, **(model_params or {})}
        super().__init__(name="xgboost", model_params=params)

    def _fit_model(self, X: pd.DataFrame, y: np.ndarray) -> None:
        try:
            from xgboost import XGBRegressor
        except ImportError:
            raise ImportError("xgboost is required: pip install xgboost")

        self._model = XGBRegressor(**self.model_params)
        self._model.fit(X, y)

    def get_feature_importances(self) -> pd.Series:
        if self._model is None:
            raise RuntimeError("Model not fitted")
        return pd.Series(
            self._model.feature_importances_,
            index=self._feature_names,
        ).sort_values(ascending=False)


class LightGBMForecaster(_GBMForecaster):
    """LightGBM-based demand forecaster."""

    DEFAULT_PARAMS = {
        "n_estimators": 300,
        "max_depth": 7,
        "learning_rate": 0.03,
        "num_leaves": 63,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "min_child_samples": 20,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
        "objective": "regression",
        "metric": "mae",
        "verbosity": -1,
        "random_state": 42,
    }

    def __init__(self, model_params: Optional[Dict[str, Any]] = None):
        params = {**self.DEFAULT_PARAMS, **(model_params or {})}
        super().__init__(name="lightgbm", model_params=params)

    def _fit_model(self, X: pd.DataFrame, y: np.ndarray) -> None:
        try:
            from lightgbm import LGBMRegressor
        except ImportError:
            raise ImportError("lightgbm is required: pip install lightgbm")

        self._model = LGBMRegressor(**self.model_params)
        self._model.fit(X, y, callbacks=[])

    def get_feature_importances(self) -> pd.Series:
        if self._model is None:
            raise RuntimeError("Model not fitted")
        return pd.Series(
            self._model.feature_importances_,
            index=self._feature_names,
        ).sort_values(ascending=False)
