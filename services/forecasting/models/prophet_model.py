"""Prophet forecaster."""
from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecaster, ForecastResult

logger = logging.getLogger(__name__)


class ProphetForecaster(BaseForecaster):
    """
    Facebook Prophet forecaster.
    Handles seasonality, holidays, and trend changepoints automatically.
    """

    def __init__(
        self,
        seasonality_mode: str = "multiplicative",
        changepoint_prior_scale: float = 0.05,
        seasonality_prior_scale: float = 10.0,
        holidays_prior_scale: float = 10.0,
        weekly_seasonality: bool = True,
        yearly_seasonality: bool = True,
        add_us_holidays: bool = True,
        interval_width: float = 0.8,
    ):
        super().__init__(name="prophet")
        self.seasonality_mode = seasonality_mode
        self.changepoint_prior_scale = changepoint_prior_scale
        self.seasonality_prior_scale = seasonality_prior_scale
        self.holidays_prior_scale = holidays_prior_scale
        self.weekly_seasonality = weekly_seasonality
        self.yearly_seasonality = yearly_seasonality
        self.add_us_holidays = add_us_holidays
        self.interval_width = interval_width
        self._model = None
        self._last_date: Optional[pd.Timestamp] = None

    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "ProphetForecaster":
        try:
            from prophet import Prophet
        except ImportError:
            raise ImportError("prophet is required: pip install prophet")

        date_col = "transaction_date" if "transaction_date" in df.columns else "date"

        # Prophet expects columns named 'ds' and 'y'
        prophet_df = df[[date_col, target_col]].rename(
            columns={date_col: "ds", target_col: "y"}
        )
        prophet_df["ds"] = pd.to_datetime(prophet_df["ds"])
        prophet_df["y"] = prophet_df["y"].clip(lower=0)

        self._last_date = prophet_df["ds"].max()

        holidays_df = None
        if self.add_us_holidays:
            try:
                import holidays as hol
                years = range(prophet_df["ds"].dt.year.min(), prophet_df["ds"].dt.year.max() + 2)
                us_hols = hol.US(years=list(years))
                holidays_df = pd.DataFrame([
                    {"ds": pd.Timestamp(k), "holiday": v}
                    for k, v in us_hols.items()
                ])
            except ImportError:
                logger.warning("holidays package not available; running without US holidays")

        self._model = Prophet(
            seasonality_mode=self.seasonality_mode,
            changepoint_prior_scale=self.changepoint_prior_scale,
            seasonality_prior_scale=self.seasonality_prior_scale,
            holidays_prior_scale=self.holidays_prior_scale,
            weekly_seasonality=self.weekly_seasonality,
            yearly_seasonality=self.yearly_seasonality,
            holidays=holidays_df,
            interval_width=self.interval_width,
        )

        self._model.fit(prophet_df)
        self._is_fitted = True
        self._fit_metadata = {
            "n_obs": len(prophet_df),
            "seasonality_mode": self.seasonality_mode,
            "changepoint_prior_scale": self.changepoint_prior_scale,
        }
        return self

    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self._is_fitted or self._model is None:
            raise RuntimeError("Model not fitted")

        future = self._model.make_future_dataframe(periods=horizon, freq="D")
        forecast = self._model.predict(future)

        # Take only the horizon periods
        fc = forecast.tail(horizon)
        point = np.maximum(0, fc["yhat"].values)
        lower = np.maximum(0, fc["yhat_lower"].values)
        upper = fc["yhat_upper"].values

        dates = pd.to_datetime(fc["ds"])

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
                "model": self._model,
                "last_date": self._last_date,
                "fit_metadata": self._fit_metadata,
            }, f)

    def load(self, path: str) -> "ProphetForecaster":
        with open(path, "rb") as f:
            state = pickle.load(f)
        self._model = state["model"]
        self._last_date = state["last_date"]
        self._fit_metadata = state.get("fit_metadata", {})
        self._is_fitted = True
        return self
