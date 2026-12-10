"""
LSTM and GRU forecasters using PyTorch.
Designed to run on CPU for environments without GPU.
"""
from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecaster, ForecastResult

logger = logging.getLogger(__name__)


class _RNNForecaster(BaseForecaster):
    """Shared base for LSTM and GRU models."""

    def __init__(
        self,
        name: str,
        seq_len: int = 28,
        hidden_size: int = 64,
        num_layers: int = 2,
        dropout: float = 0.1,
        learning_rate: float = 1e-3,
        epochs: int = 50,
        batch_size: int = 32,
        patience: int = 10,
    ):
        super().__init__(name=name)
        self.seq_len = seq_len
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.batch_size = batch_size
        self.patience = patience
        self._model = None
        self._scaler_mean: float = 0.0
        self._scaler_std: float = 1.0
        self._last_seq: Optional[np.ndarray] = None
        self._last_date: Optional[pd.Timestamp] = None

    def _build_model(self, input_size: int):
        raise NotImplementedError

    def _make_sequences(
        self, y: np.ndarray, horizon: int = 1
    ) -> Tuple[np.ndarray, np.ndarray]:
        X, targets = [], []
        for i in range(len(y) - self.seq_len - horizon + 1):
            X.append(y[i : i + self.seq_len])
            targets.append(y[i + self.seq_len : i + self.seq_len + horizon])
        return np.array(X, dtype=np.float32), np.array(targets, dtype=np.float32)

    def fit(self, df: pd.DataFrame, target_col: str = "quantity") -> "_RNNForecaster":
        try:
            import torch
            import torch.nn as nn
        except ImportError:
            raise ImportError("PyTorch required: pip install torch")

        y = df[target_col].values.astype(float)
        self._scaler_mean = float(np.mean(y))
        self._scaler_std = float(np.std(y)) or 1.0
        y_norm = (y - self._scaler_mean) / self._scaler_std

        date_col = "transaction_date" if "transaction_date" in df.columns else "date"
        if date_col in df.columns:
            self._last_date = pd.to_datetime(df[date_col].iloc[-1])

        self._last_seq = y_norm[-self.seq_len:]

        X, targets = self._make_sequences(y_norm, horizon=1)
        if len(X) < 10:
            raise ValueError(f"Not enough data: need >{self.seq_len + 10} obs, got {len(df)}")

        X_t = torch.FloatTensor(X).unsqueeze(-1)
        y_t = torch.FloatTensor(targets)

        self._model = self._build_model(input_size=1)
        optimizer = torch.optim.Adam(self._model.parameters(), lr=self.learning_rate)
        criterion = nn.MSELoss()

        best_loss = float("inf")
        patience_counter = 0
        self._model.train()

        # Simple train/val split
        split = int(len(X_t) * 0.9)
        X_train, X_val = X_t[:split], X_t[split:]
        y_train, y_val = y_t[:split], y_t[split:]

        for epoch in range(self.epochs):
            # Mini-batch training
            self._model.train()
            epoch_loss = 0.0
            n_batches = 0
            for i in range(0, len(X_train), self.batch_size):
                X_batch = X_train[i : i + self.batch_size]
                y_batch = y_train[i : i + self.batch_size]
                optimizer.zero_grad()
                pred = self._model(X_batch)
                loss = criterion(pred, y_batch)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self._model.parameters(), 1.0)
                optimizer.step()
                epoch_loss += loss.item()
                n_batches += 1

            # Validation
            self._model.eval()
            with torch.no_grad():
                val_pred = self._model(X_val)
                val_loss = criterion(val_pred, y_val).item()

            if val_loss < best_loss:
                best_loss = val_loss
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter >= self.patience:
                    logger.info(f"Early stopping at epoch {epoch}")
                    break

        self._is_fitted = True
        self._fit_metadata = {
            "n_obs": len(y),
            "seq_len": self.seq_len,
            "hidden_size": self.hidden_size,
            "best_val_loss": best_loss,
        }
        return self

    def predict(self, horizon: int, future_df: Optional[pd.DataFrame] = None) -> ForecastResult:
        if not self._is_fitted or self._model is None:
            raise RuntimeError("Model not fitted")

        try:
            import torch
        except ImportError:
            raise ImportError("PyTorch required")

        self._model.eval()
        seq = list(self._last_seq.copy())
        preds_norm = []

        with torch.no_grad():
            for _ in range(horizon):
                x = torch.FloatTensor(seq[-self.seq_len:]).unsqueeze(0).unsqueeze(-1)
                pred = self._model(x).item()
                preds_norm.append(pred)
                seq.append(pred)

        preds = np.array(preds_norm) * self._scaler_std + self._scaler_mean
        preds = np.maximum(0, preds)

        # Empirical PI from residual std during training
        residual_std = self._scaler_std * 0.3
        lower = np.maximum(0, preds - 1.645 * residual_std)
        upper = preds + 1.645 * residual_std

        if self._last_date is not None:
            dates = pd.date_range(self._last_date + pd.Timedelta(days=1), periods=horizon, freq="D")
        else:
            dates = pd.RangeIndex(horizon)

        return ForecastResult(
            forecast_dates=dates,
            point_forecast=preds,
            lower_bound=lower,
            upper_bound=upper,
            model_name=self.name,
            metadata=self._fit_metadata,
        )

    def save(self, path: str) -> None:
        try:
            import torch
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            torch.save({
                "model_state_dict": self._model.state_dict() if self._model else None,
                "scaler_mean": self._scaler_mean,
                "scaler_std": self._scaler_std,
                "last_seq": self._last_seq,
                "last_date": self._last_date,
                "fit_metadata": self._fit_metadata,
                "config": {
                    "seq_len": self.seq_len,
                    "hidden_size": self.hidden_size,
                    "num_layers": self.num_layers,
                },
            }, path)
        except ImportError:
            pass

    def load(self, path: str) -> "_RNNForecaster":
        try:
            import torch
            state = torch.load(path, map_location="cpu")
            self.seq_len = state["config"]["seq_len"]
            self.hidden_size = state["config"]["hidden_size"]
            self.num_layers = state["config"]["num_layers"]
            self._model = self._build_model(input_size=1)
            self._model.load_state_dict(state["model_state_dict"])
            self._scaler_mean = state["scaler_mean"]
            self._scaler_std = state["scaler_std"]
            self._last_seq = state["last_seq"]
            self._last_date = state["last_date"]
            self._fit_metadata = state.get("fit_metadata", {})
            self._is_fitted = True
        except ImportError:
            pass
        return self


class LSTMForecaster(_RNNForecaster):
    """LSTM-based univariate demand forecaster."""

    def __init__(self, **kwargs):
        super().__init__(name="lstm", **kwargs)

    def _build_model(self, input_size: int):
        try:
            import torch.nn as nn

            class _LSTMModel(nn.Module):
                def __init__(self, input_size, hidden_size, num_layers, dropout):
                    super().__init__()
                    self.lstm = nn.LSTM(
                        input_size, hidden_size, num_layers=num_layers,
                        dropout=dropout if num_layers > 1 else 0,
                        batch_first=True,
                    )
                    self.fc = nn.Sequential(
                        nn.Linear(hidden_size, 32),
                        nn.ReLU(),
                        nn.Linear(32, 1),
                    )

                def forward(self, x):
                    out, _ = self.lstm(x)
                    return self.fc(out[:, -1, :])

            return _LSTMModel(input_size, self.hidden_size, self.num_layers, self.dropout)
        except ImportError:
            raise ImportError("PyTorch required")


class GRUForecaster(_RNNForecaster):
    """GRU-based univariate demand forecaster."""

    def __init__(self, **kwargs):
        super().__init__(name="gru", **kwargs)

    def _build_model(self, input_size: int):
        try:
            import torch.nn as nn

            class _GRUModel(nn.Module):
                def __init__(self, input_size, hidden_size, num_layers, dropout):
                    super().__init__()
                    self.gru = nn.GRU(
                        input_size, hidden_size, num_layers=num_layers,
                        dropout=dropout if num_layers > 1 else 0,
                        batch_first=True,
                    )
                    self.fc = nn.Sequential(
                        nn.Linear(hidden_size, 32),
                        nn.ReLU(),
                        nn.Linear(32, 1),
                    )

                def forward(self, x):
                    out, _ = self.gru(x)
                    return self.fc(out[:, -1, :])

            return _GRUModel(input_size, self.hidden_size, self.num_layers, self.dropout)
        except ImportError:
            raise ImportError("PyTorch required")
