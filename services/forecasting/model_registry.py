"""
Model registry and experiment runner.
Manages model selection, backtesting, and MLflow integration.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecaster, EvaluationMetrics, compute_metrics

logger = logging.getLogger(__name__)


@dataclass
class ExperimentResult:
    model_name: str
    metrics: EvaluationMetrics
    training_time_s: float
    inference_time_ms: float
    n_backtesting_folds: int
    fold_results: Optional[pd.DataFrame] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "metrics": self.metrics.to_dict() if self.metrics else None,
            "training_time_s": round(self.training_time_s, 2),
            "inference_time_ms": round(self.inference_time_ms, 2),
            "n_backtesting_folds": self.n_backtesting_folds,
            "error": self.error,
        }


class ModelBenchmark:
    """
    Runs and compares all registered forecasting models on a dataset.
    Implements rolling-window backtesting as described in the spec.
    """

    def __init__(self, enable_deep_learning: bool = True):
        self.enable_deep_learning = enable_deep_learning
        self._results: List[ExperimentResult] = []

    def _get_models(self) -> Dict[str, BaseForecaster]:
        models: Dict[str, BaseForecaster] = {}

        # Always available
        from services.forecasting.models.naive import NaiveSeasonalForecaster
        models["naive_seasonal"] = NaiveSeasonalForecaster()

        try:
            from services.forecasting.models.arima_model import ARIMAForecaster
            models["arima"] = ARIMAForecaster()
        except ImportError:
            logger.warning("statsmodels not available; skipping ARIMA")

        try:
            from services.forecasting.models.prophet_model import ProphetForecaster
            models["prophet"] = ProphetForecaster()
        except ImportError:
            logger.warning("Prophet not available; skipping")

        try:
            from services.forecasting.models.gbm_models import XGBoostForecaster, LightGBMForecaster
            models["xgboost"] = XGBoostForecaster()
            models["lightgbm"] = LightGBMForecaster()
        except ImportError:
            logger.warning("XGBoost/LightGBM not available; skipping")

        if self.enable_deep_learning:
            try:
                import torch  # noqa
                from services.forecasting.models.lstm_model import LSTMForecaster, GRUForecaster
                models["lstm"] = LSTMForecaster(epochs=30, hidden_size=64)
                models["gru"] = GRUForecaster(epochs=30, hidden_size=64)
            except ImportError:
                logger.warning("PyTorch not available; skipping LSTM/GRU")

        return models

    def run_benchmark(
        self,
        df: pd.DataFrame,
        target_col: str = "quantity",
        horizon: int = 28,
        n_splits: int = 3,
        mlflow_experiment: Optional[str] = None,
    ) -> List[ExperimentResult]:
        """Run rolling-window backtesting across all models."""
        models = self._get_models()
        logger.info(f"Running benchmark on {len(df)} observations with {len(models)} models")

        mlflow_client = None
        if mlflow_experiment:
            try:
                import mlflow
                mlflow.set_experiment(mlflow_experiment)
                mlflow_client = mlflow
            except ImportError:
                logger.warning("MLflow not available; skipping tracking")

        results = []
        for model_name, model in models.items():
            logger.info(f"Benchmarking {model_name}...")
            result = self._run_single(model, df, target_col, horizon, n_splits, mlflow_client)
            results.append(result)

            status = "✓" if not result.error else f"✗ {result.error}"
            if result.metrics:
                logger.info(
                    f"  {model_name}: MAE={result.metrics.mae:.2f} "
                    f"WAPE={result.metrics.wape:.3f} "
                    f"train={result.training_time_s:.1f}s [{status}]"
                )

        self._results = results
        return results

    def _run_single(
        self,
        model: BaseForecaster,
        df: pd.DataFrame,
        target_col: str,
        horizon: int,
        n_splits: int,
        mlflow_client=None,
    ) -> ExperimentResult:
        try:
            t0 = time.time()
            metrics, fold_df = model.rolling_backtest(
                df, target_col=target_col, horizon=horizon, n_splits=n_splits
            )
            train_time = time.time() - t0

            # Measure inference time
            model.fit(df.iloc[:-horizon], target_col=target_col)
            t_inf = time.time()
            model.predict(horizon=horizon)
            inf_time_ms = (time.time() - t_inf) * 1000

            if mlflow_client:
                with mlflow_client.start_run(run_name=model.name):
                    mlflow_client.log_params(model.config)
                    for k, v in metrics.to_dict().items():
                        if v is not None:
                            mlflow_client.log_metric(k, v)
                    mlflow_client.log_metric("training_time_s", train_time)
                    mlflow_client.log_metric("inference_time_ms", inf_time_ms)

            return ExperimentResult(
                model_name=model.name,
                metrics=metrics,
                training_time_s=train_time,
                inference_time_ms=inf_time_ms,
                n_backtesting_folds=n_splits,
                fold_results=fold_df,
            )
        except Exception as e:
            import traceback
            logger.error(f"Model {model.name} failed: {e}\n{traceback.format_exc()}")
            dummy = EvaluationMetrics(
                mae=0, rmse=0, mape=None, smape=0, wape=0, mase=0, bias=0, n_samples=0
            )
            return ExperimentResult(
                model_name=model.name,
                metrics=dummy,
                training_time_s=0,
                inference_time_ms=0,
                n_backtesting_folds=0,
                error=str(e),
            )

    def get_champion(self, metric: str = "wape") -> Optional[str]:
        """Return the model name with the best metric (lower is better)."""
        valid = [r for r in self._results if not r.error and r.metrics]
        if not valid:
            return None
        return min(valid, key=lambda r: getattr(r.metrics, metric, 999)).model_name

    def to_comparison_dataframe(self) -> pd.DataFrame:
        rows = [r.to_dict() for r in self._results]
        df = pd.json_normalize(rows)
        return df.sort_values("metrics.wape") if "metrics.wape" in df.columns else df

    def print_report(self) -> None:
        print("\n" + "=" * 80)
        print("MODEL COMPARISON REPORT — Rolling-Window Backtesting")
        print("=" * 80)
        header = f"{'Model':<20} {'MAE':>8} {'RMSE':>8} {'WAPE':>8} {'MAPE':>8} {'Bias':>8} {'Train(s)':>10}"
        print(header)
        print("-" * 80)

        sorted_results = sorted(
            [r for r in self._results if not r.error],
            key=lambda r: r.metrics.wape if r.metrics else 999,
        )
        for r in sorted_results:
            m = r.metrics
            champion = " ◄ CHAMPION" if r.model_name == self.get_champion() else ""
            print(
                f"{r.model_name:<20} {m.mae:>8.2f} {m.rmse:>8.2f} {m.wape:>8.4f} "
                f"{(m.mape or 0):>8.2f} {m.bias:>8.2f} {r.training_time_s:>10.1f}{champion}"
            )

        for r in self._results:
            if r.error:
                print(f"{r.model_name:<20} {'ERROR: ' + r.error[:50]}")

        print("=" * 80)
        champion = self.get_champion()
        if champion:
            print(f"\nChampion model: {champion} (lowest WAPE)")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # Quick test
    n = 365
    test_df = pd.DataFrame({
        "transaction_date": pd.date_range("2023-01-01", periods=n, freq="D"),
        "quantity": np.maximum(0, np.random.poisson(25, n) + np.sin(np.arange(n) * 2 * np.pi / 7) * 5),
    })

    benchmark = ModelBenchmark(enable_deep_learning=False)
    results = benchmark.run_benchmark(test_df, n_splits=2, horizon=14)
    benchmark.print_report()
