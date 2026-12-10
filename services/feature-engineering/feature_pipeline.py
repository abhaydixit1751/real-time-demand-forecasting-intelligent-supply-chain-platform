"""
Feature Engineering Pipeline
Generates training features from raw sales data.
Implements time-based features, lags, rolling windows, and commercial features.
All transformations are reproducible between training and inference.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class FeatureConfig:
    # Lag features
    lag_days: List[int] = None
    # Rolling window features
    rolling_windows: List[int] = None
    # Forecasting target
    target_col: str = "quantity"
    # Date column
    date_col: str = "transaction_date"
    # Group by columns
    group_cols: List[str] = None
    # Whether to include holiday features
    include_holidays: bool = True

    def __post_init__(self):
        if self.lag_days is None:
            self.lag_days = [1, 7, 14, 28, 56]
        if self.rolling_windows is None:
            self.rolling_windows = [7, 14, 28, 56]
        if self.group_cols is None:
            self.group_cols = ["product_sku", "store_id"]


class FeatureEngineer:
    """
    Builds demand forecasting features from daily sales data.

    Usage:
        fe = FeatureEngineer(config)
        features_df = fe.build_features(daily_sales_df)
    """

    def __init__(self, config: Optional[FeatureConfig] = None):
        self.config = config or FeatureConfig()

    def build_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Main entry point: build all features from daily aggregated sales.

        Input:  DataFrame with columns [date_col, group_cols..., target_col]
        Output: DataFrame with all engineered features.
        """
        df = df.copy()
        df[self.config.date_col] = pd.to_datetime(df[self.config.date_col])
        df = df.sort_values(self.config.group_cols + [self.config.date_col])

        logger.info(f"Building features for {len(df):,} rows")

        df = self._add_temporal_features(df)
        df = self._add_lag_features(df)
        df = self._add_rolling_features(df)
        df = self._add_ewm_features(df)
        df = self._add_demand_volatility(df)
        if self.config.include_holidays:
            df = self._add_holiday_features(df)

        logger.info(f"Generated {len(df.columns)} total columns")
        return df

    # ── Temporal features ──────────────────────────────────────────────────

    def _add_temporal_features(self, df: pd.DataFrame) -> pd.DataFrame:
        d = df[self.config.date_col]
        df["day_of_week"] = d.dt.dayofweek
        df["day_of_month"] = d.dt.day
        df["month"] = d.dt.month
        df["quarter"] = d.dt.quarter
        df["year"] = d.dt.year
        df["week_of_year"] = d.dt.isocalendar().week.astype(int)
        df["is_weekend"] = (d.dt.dayofweek >= 5).astype(int)
        df["is_month_start"] = d.dt.is_month_start.astype(int)
        df["is_month_end"] = d.dt.is_month_end.astype(int)
        df["is_quarter_start"] = d.dt.is_quarter_start.astype(int)
        df["is_quarter_end"] = d.dt.is_quarter_end.astype(int)
        # Cyclical encoding for periodicity
        df["sin_dow"] = np.sin(2 * np.pi * d.dt.dayofweek / 7)
        df["cos_dow"] = np.cos(2 * np.pi * d.dt.dayofweek / 7)
        df["sin_month"] = np.sin(2 * np.pi * d.dt.month / 12)
        df["cos_month"] = np.cos(2 * np.pi * d.dt.month / 12)
        return df

    # ── Lag features ──────────────────────────────────────────────────────

    def _add_lag_features(self, df: pd.DataFrame) -> pd.DataFrame:
        target = self.config.target_col
        groups = self.config.group_cols

        for lag in self.config.lag_days:
            col_name = f"lag_{lag}"
            df[col_name] = df.groupby(groups)[target].shift(lag)

        return df

    # ── Rolling window features ────────────────────────────────────────────

    def _add_rolling_features(self, df: pd.DataFrame) -> pd.DataFrame:
        target = self.config.target_col
        groups = self.config.group_cols

        for window in self.config.rolling_windows:
            # Shift by 1 to avoid target leakage
            shifted = df.groupby(groups)[target].shift(1)
            df[f"rolling_mean_{window}"] = (
                shifted.groupby(df[groups].apply(tuple, axis=1))
                .transform(lambda x: x.rolling(window, min_periods=1).mean())
            )
            df[f"rolling_std_{window}"] = (
                shifted.groupby(df[groups].apply(tuple, axis=1))
                .transform(lambda x: x.rolling(window, min_periods=2).std())
            )
            df[f"rolling_max_{window}"] = (
                shifted.groupby(df[groups].apply(tuple, axis=1))
                .transform(lambda x: x.rolling(window, min_periods=1).max())
            )
            df[f"rolling_min_{window}"] = (
                shifted.groupby(df[groups].apply(tuple, axis=1))
                .transform(lambda x: x.rolling(window, min_periods=1).min())
            )

        return df

    # ── Exponentially weighted moving averages ─────────────────────────────

    def _add_ewm_features(self, df: pd.DataFrame) -> pd.DataFrame:
        target = self.config.target_col
        groups = self.config.group_cols

        for alpha in [0.1, 0.3]:
            shifted = df.groupby(groups)[target].shift(1)
            col_name = f"ewm_alpha_{str(alpha).replace('.', '')}"
            df[col_name] = (
                shifted.groupby(df[groups].apply(tuple, axis=1))
                .transform(lambda x: x.ewm(alpha=alpha, adjust=False).mean())
            )

        return df

    # ── Demand volatility ──────────────────────────────────────────────────

    def _add_demand_volatility(self, df: pd.DataFrame) -> pd.DataFrame:
        target = self.config.target_col
        groups = self.config.group_cols

        # Coefficient of variation over trailing 28 days
        shifted = df.groupby(groups)[target].shift(1)
        rolling_mean_28 = (
            shifted.groupby(df[groups].apply(tuple, axis=1))
            .transform(lambda x: x.rolling(28, min_periods=7).mean())
        )
        rolling_std_28 = (
            shifted.groupby(df[groups].apply(tuple, axis=1))
            .transform(lambda x: x.rolling(28, min_periods=7).std())
        )
        df["demand_cv"] = rolling_std_28 / (rolling_mean_28 + 1e-6)

        return df

    # ── Holiday features ───────────────────────────────────────────────────

    def _add_holiday_features(self, df: pd.DataFrame) -> pd.DataFrame:
        try:
            import holidays as hol
            us_holidays = hol.US()
        except ImportError:
            logger.warning("holidays package not available; skipping holiday features")
            df["is_holiday"] = 0
            df["days_to_holiday"] = 999
            return df

        dates = df[self.config.date_col].dt.date
        df["is_holiday"] = dates.apply(lambda d: int(d in us_holidays)).astype(int)

        # Days until next holiday (look-ahead safe for inference, not training)
        all_dates = pd.to_datetime(dates.unique())
        next_holiday_map: Dict = {}
        for d in all_dates:
            d_date = d.date()
            for offset in range(0, 30):
                candidate = d_date + pd.Timedelta(days=offset).to_pytimedelta()
                if candidate in us_holidays:
                    next_holiday_map[d_date] = offset
                    break
            else:
                next_holiday_map[d_date] = 30

        df["days_to_holiday"] = dates.map(next_holiday_map).fillna(30).astype(int)
        return df

    # ── Promotion features ─────────────────────────────────────────────────

    def add_promotion_features(self, df: pd.DataFrame, promotions_df: pd.DataFrame) -> pd.DataFrame:
        """Join promotion data onto the daily sales frame."""
        if promotions_df is None or len(promotions_df) == 0:
            df["discount_pct"] = 0.0
            df["is_promoted"] = 0
            df["promo_duration_remaining"] = 0
            return df

        df["discount_pct"] = df.get("discount_pct", 0.0)
        df["is_promoted"] = (df["discount_pct"] > 0).astype(int)

        # Historical promo lift (trailing 90 days where promo was active)
        df["historical_promo_lift"] = df.groupby(self.config.group_cols)["is_promoted"].transform(
            lambda x: x.shift(1).rolling(90, min_periods=1).mean()
        )

        return df

    # ── Convenience: aggregate daily ──────────────────────────────────────

    @staticmethod
    def aggregate_daily(
        transactions_df: pd.DataFrame,
        date_col: str = "transaction_date",
        group_cols: Optional[List[str]] = None,
        target_col: str = "quantity",
    ) -> pd.DataFrame:
        """Aggregate transaction-level data to daily grain."""
        if group_cols is None:
            group_cols = ["product_sku", "store_id"]

        daily = (
            transactions_df
            .groupby(group_cols + [pd.Grouper(key=date_col, freq="D")])
            .agg(
                quantity=(target_col, "sum"),
                revenue=("total_amount", "sum"),
                n_transactions=("transaction_id", "count"),
                avg_price=("unit_price", "mean"),
                avg_discount=("discount_pct", "mean"),
            )
            .reset_index()
        )

        # Fill missing days with 0 (no sales = zero demand)
        # Build complete date spine
        all_combos = daily[group_cols].drop_duplicates()
        all_dates = pd.date_range(
            daily[date_col].min(),
            daily[date_col].max(),
            freq="D",
        )

        spines = []
        for _, combo in all_combos.iterrows():
            spine = pd.DataFrame({date_col: all_dates})
            for col in group_cols:
                spine[col] = combo[col]
            spines.append(spine)

        full_spine = pd.concat(spines, ignore_index=True)
        daily = full_spine.merge(daily, on=group_cols + [date_col], how="left")
        daily["quantity"] = daily["quantity"].fillna(0).astype(int)
        daily["revenue"] = daily["revenue"].fillna(0.0)

        return daily.sort_values(group_cols + [date_col])

    # ── Feature list ──────────────────────────────────────────────────────

    def get_feature_names(self) -> List[str]:
        temporal = [
            "day_of_week", "day_of_month", "month", "quarter", "year",
            "week_of_year", "is_weekend", "is_month_start", "is_month_end",
            "is_quarter_start", "is_quarter_end",
            "sin_dow", "cos_dow", "sin_month", "cos_month",
        ]
        lags = [f"lag_{d}" for d in self.config.lag_days]
        rolling = []
        for w in self.config.rolling_windows:
            rolling += [f"rolling_mean_{w}", f"rolling_std_{w}", f"rolling_max_{w}", f"rolling_min_{w}"]
        ewm = ["ewm_alpha_01", "ewm_alpha_03"]
        volatility = ["demand_cv"]
        holidays = ["is_holiday", "days_to_holiday"]
        promo = ["discount_pct", "is_promoted", "historical_promo_lift"]

        return temporal + lags + rolling + ewm + volatility + holidays + promo


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)

    # Quick test with synthetic data
    n = 365 * 2
    test_df = pd.DataFrame({
        "product_sku": ["SKU001"] * n,
        "store_id": ["STR001"] * n,
        "transaction_date": pd.date_range("2023-01-01", periods=n, freq="D"),
        "transaction_id": [f"T{i}" for i in range(n)],
        "quantity": np.random.poisson(20, n),
        "total_amount": np.random.uniform(10, 100, n),
        "unit_price": np.random.uniform(1, 10, n),
        "discount_pct": np.random.uniform(0, 0.3, n),
    })

    fe = FeatureEngineer()
    daily = FeatureEngineer.aggregate_daily(test_df)
    features = fe.build_features(daily)

    print(f"\nFeature matrix shape: {features.shape}")
    print(f"Features: {list(features.columns)}")
    print(f"\nSample row:\n{features.tail(1).T}")
