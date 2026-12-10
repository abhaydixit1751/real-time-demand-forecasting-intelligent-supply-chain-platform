"""
Base forecasting interface — all models implement this contract.
"""
from __future__ import annotations

import abc
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class ForecastResult:
    forecast_dates: pd.DatetimeIndex
    point_forecast: np.ndarray
    lower_bound: Optional[np.ndarray] = None   # P10
    upper_bound: Optional[np.ndarray] = None   # P90
    model_name: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dataframe(self) -> pd.DataFrame:
        df = pd.DataFrame({
            "forecast_date": self.forecast_dates,
            "forecast_value": self.point_forecast,
        })
        if self.lower_bound is not None:
            df["forecast_p10"] = self.lower_bound
        if self.upper_bound is not None:
            df["forecast_p90"] = self.upper_bound
        df["forecast_p50"] = df["forecast_value"]
        df["model_name"] = self.model_name
        return df


@dataclass
class EvaluationMetrics:
    mae: float
    rmse: float
    mape: Optional[float]
    smape: float
    wape: float
    mase: float
    bias: float
    n_samples: int

    def to_dict(self) -> Dict[str, float]:
        return {
            "mae": round(self.mae, 4),
            "rmse": round(self.rmse, 4),
            "mape": round(self.mape, 4) if self.mape is not None else None,
            "smape": round(self.smape, 4),
            "wape": round(self.wape, 4),
            "mase": round(self.mase, 4),
            "bias": round(self.bias, 4),
            "n_samples": self.n_samples,
        }


def compute_metrics(
    actuals: np.ndarray,
    predictions: np.ndarray,
    naive_mae: Optional[float] = None,
) -> EvaluationMetrics:
    """Compute standard forecast evaluation metrics."""
    actuals = np.array(actuals, dtype=float)
    predictions = np.array(predictions, dtype=float)

    n = len(actuals)
    errors = actuals - predictions

    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors ** 2)))
    bias = float(np.mean(errors))

    # MAPE — handle zeros
    nonzero = actuals > 0
    mape = float(np.mean(np.abs(errors[nonzero] / actuals[nonzero])) * 100) if nonzero.any() else None

    # sMAPE
    smape = float(np.mean(2 * np.abs(errors) / (np.abs(actuals) + np.abs(predictions) + 1e-8)) * 100)

    # WAPE — cap at 1.0 when actuals sum to zero (all demand is missed)
    actual_sum = float(np.sum(np.abs(actuals)))
    error_sum = float(np.sum(np.abs(errors)))
    wape = min(error_sum / actual_sum, 1.0) if actual_sum > 0 else (1.0 if error_sum > 0 else 0.0)

    # MASE (uses naive MAE as denominator)
    if naive_mae and naive_mae > 0:
        mase = mae / naive_mae
    else:
        # Fallback: use naive 1-step forecast as baseline
        naive_errors = np.abs(actuals[1:] - actuals[:-1])
        naive_mae_calc = float(np.mean(naive_errors)) if len(naive_errors) > 0 else 1.0
        mase = mae / max(naive_mae_calc, 1e-8)

    return EvaluationMetrics(
        mae=mae, rmse=rmse, mape=mape, smape=smape,
        wape=wape, mase=mase, bias=bias, n_samples=n,
    )


class BaseForecaster(abc.ABC):
    """Abstract base class for all demand forecasting models."""

    def __init__(self, name: str, config: Optional[Dict[str, Any]] = None):
        self.name = name
        self.config = config or {}
        self._is_fitted = False
        self._fit_metadata: Dict[str, Any] = {}

    @abc.abstractmethod
    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "BaseForecaster":
        """Train the model on historical data."""

    @abc.abstractmethod
    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        """Generate point forecasts and optional confidence intervals."""

    def evaluate(
        self,
        df: pd.DataFrame,
        target_col: str = "quantity",
        n_test: int = 28,
    ) -> EvaluationMetrics:
        """Evaluate using the last n_test periods as holdout."""
        if len(df) <= n_test:
            raise ValueError(f"Need > {n_test} observations for evaluation")

        train = df.iloc[:-n_test].copy()
        test = df.iloc[-n_test:].copy()

        self.fit(train, target_col=target_col)
        result = self.predict(horizon=n_test)

        actuals = test[target_col].values
        preds = result.point_forecast

        return compute_metrics(actuals, preds)

    def rolling_backtest(
        self,
        df: pd.DataFrame,
        target_col: str = "quantity",
        n_splits: int = 5,
        horizon: int = 28,
        step: int = 28,
    ) -> Tuple[EvaluationMetrics, pd.DataFrame]:
        """
        Rolling-window backtesting.
        Each fold trains on all prior data and tests on the next horizon.
        Returns aggregate metrics and a DataFrame with per-period errors.
        """
        min_train = max(60, len(df) // 3)
        all_actuals: List[float] = []
        all_preds: List[float] = []
        fold_results = []

        for fold in range(n_splits):
            test_end = len(df) - fold * step
            test_start = test_end - horizon
            train_end = test_start

            if train_end < min_train or test_start < 0:
                break

            train_df = df.iloc[:train_end]
            test_df = df.iloc[test_start:test_end]

            if len(train_df) < 14:
                continue

            try:
                self.fit(train_df.copy(), target_col=target_col)
                result = self.predict(horizon=len(test_df))
                actuals = test_df[target_col].values
                preds = result.point_forecast[: len(actuals)]

                all_actuals.extend(actuals.tolist())
                all_preds.extend(preds.tolist())

                fold_metrics = compute_metrics(actuals, preds)
                fold_results.append({
                    "fold": fold,
                    "train_size": len(train_df),
                    "test_size": len(test_df),
                    **fold_metrics.to_dict(),
                })
            except Exception as e:
                import traceback
                fold_results.append({"fold": fold, "error": str(e)})

        if not all_actuals:
            raise ValueError("No successful backtesting folds")

        aggregate = compute_metrics(np.array(all_actuals), np.array(all_preds))
        return aggregate, pd.DataFrame(fold_results)

    @abc.abstractmethod
    def save(self, path: str) -> None:
        """Persist model artifacts to disk."""

    @abc.abstractmethod
    def load(self, path: str) -> "BaseForecaster":
        """Load model from disk."""

    def get_metadata(self) -> Dict[str, Any]:
        return {
            "model_name": self.name,
            "is_fitted": self._is_fitted,
            "config": self.config,
            **self._fit_metadata,
        }

    def __repr__(self) -> str:
        status = "fitted" if self._is_fitted else "unfitted"
        return f"{self.__class__.__name__}(name={self.name!r}, {status})"
