"""ARIMA / SARIMA forecaster using statsmodels."""
from __future__ import annotations

import pickle
import warnings
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecaster, ForecastResult

warnings.filterwarnings("ignore", category=UserWarning)


class ARIMAForecaster(BaseForecaster):
    """
    Auto-ARIMA using statsmodels with optional seasonal component.
    When auto=True, it performs a simplified grid search over (p,d,q) orders.
    """

    def __init__(
        self,
        order: Tuple[int, int, int] = (2, 1, 2),
        seasonal_order: Tuple[int, int, int, int] = (1, 0, 1, 7),
        auto: bool = False,
        trend: str = "n",
    ):
        super().__init__(name="arima")
        self.order = order
        self.seasonal_order = seasonal_order
        self.auto = auto
        self.trend = trend
        self._model = None
        self._fitted_model = None
        self._last_date: Optional[pd.Timestamp] = None
        self._training_values: Optional[np.ndarray] = None

    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "ARIMAForecaster":
        try:
            from statsmodels.tsa.statespace.sarimax import SARIMAX
        except ImportError:
            raise ImportError("statsmodels is required: pip install statsmodels")

        y = df[target_col].values.astype(float)
        self._training_values = y

        date_col = "transaction_date" if "transaction_date" in df.columns else "date"
        if date_col in df.columns:
            self._last_date = pd.to_datetime(df[date_col].iloc[-1])

        if self.auto:
            order, seasonal_order = self._auto_select_order(y)
        else:
            order, seasonal_order = self.order, self.seasonal_order

        try:
            self._model = SARIMAX(
                y,
                order=order,
                seasonal_order=seasonal_order,
                trend=self.trend,
                enforce_stationarity=False,
                enforce_invertibility=False,
            )
            self._fitted_model = self._model.fit(disp=False, maxiter=100)
        except Exception:
            # Fallback to simple ARIMA(1,1,1)
            self._model = SARIMAX(y, order=(1, 1, 1), seasonal_order=(0, 0, 0, 0), trend="n")
            self._fitted_model = self._model.fit(disp=False, maxiter=50)

        self._is_fitted = True
        self._fit_metadata = {
            "n_obs": len(y),
            "order": order,
            "seasonal_order": seasonal_order,
            "aic": float(self._fitted_model.aic) if hasattr(self._fitted_model, "aic") else None,
        }
        return self

    def _auto_select_order(
        self, y: np.ndarray
    ) -> Tuple[Tuple[int, int, int], Tuple[int, int, int, int]]:
        """Simplified AIC-based order selection over a small grid."""
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        best_aic = np.inf
        best_order = (1, 1, 1)
        best_seasonal = (0, 0, 0, 0)

        for p in [1, 2]:
            for d in [0, 1]:
                for q in [1, 2]:
                    try:
                        m = SARIMAX(y, order=(p, d, q), seasonal_order=(0, 0, 0, 0), trend="n")
                        r = m.fit(disp=False, maxiter=50)
                        if r.aic < best_aic:
                            best_aic = r.aic
                            best_order = (p, d, q)
                    except Exception:
                        continue

        return best_order, best_seasonal

    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self._is_fitted or self._fitted_model is None:
            raise RuntimeError("Model not fitted")

        forecast = self._fitted_model.get_forecast(steps=horizon)
        point = np.maximum(0, forecast.predicted_mean)
        ci = forecast.conf_int(alpha=0.2)  # 80% PI → P10/P90

        lower = np.maximum(0, ci.iloc[:, 0].values)
        upper = ci.iloc[:, 1].values

        if self._last_date is not None:
            dates = pd.date_range(self._last_date + pd.Timedelta(days=1), periods=horizon, freq="D")
        else:
            dates = pd.RangeIndex(horizon)

        return ForecastResult(
            forecast_dates=dates,
            point_forecast=point,
            lower_bound=lower,
            upper_bound=upper,
            model_name=self.name,
            metadata=self._fit_metadata,
        )

    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({
                "fitted_model": self._fitted_model,
                "last_date": self._last_date,
                "fit_metadata": self._fit_metadata,
            }, f)

    def load(self, path: str) -> "ARIMAForecaster":
        with open(path, "rb") as f:
            state = pickle.load(f)
        self._fitted_model = state["fitted_model"]
        self._last_date = state["last_date"]
        self._fit_metadata = state.get("fit_metadata", {})
        self._is_fitted = True
        return self
