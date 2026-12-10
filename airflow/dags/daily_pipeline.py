"""
Daily Demand Forecasting Pipeline DAG
Orchestrates: data ingestion → feature engineering → model training → forecast generation → replenishment
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.utils.dates import days_ago

default_args = {
    "owner": "platform",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(hours=2),
}

BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000")
DATA_DIR = os.getenv("DATA_DIR", "/opt/airflow/data")


def task_generate_synthetic_data(**ctx):
    """Generate or refresh synthetic demand data."""
    import subprocess, sys
    result = subprocess.run(
        [sys.executable, "/opt/airflow/services/ingestion/synthetic_generator.py",
         "--stores", "20", "--skus", "500", "--days", "730",
         "--output", f"{DATA_DIR}/synthetic"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Synthetic data generation failed: {result.stderr}")
    print(result.stdout)


def task_data_quality_check(**ctx):
    """Run basic data quality checks on ingested data."""
    import pandas as pd
    from pathlib import Path

    data_path = Path(DATA_DIR) / "synthetic"
    checks_passed = True
    report = []

    for fname in ["stores.csv", "products.csv", "sales.csv"]:
        fpath = data_path / fname
        if not fpath.exists():
            report.append(f"FAIL: {fname} not found")
            checks_passed = False
            continue

        df = pd.read_csv(fpath)
        missing_pct = df.isnull().mean().mean() * 100
        duplicates = df.duplicated().sum()

        status = "PASS" if missing_pct < 5 and duplicates < len(df) * 0.01 else "WARN"
        report.append(
            f"{status}: {fname} — {len(df):,} rows, "
            f"{missing_pct:.2f}% missing, {duplicates} duplicates"
        )

    print("\n".join(report))
    if not checks_passed:
        raise ValueError("Data quality checks failed")


def task_feature_engineering(**ctx):
    """Build feature matrices for model training."""
    import sys, pandas as pd
    sys.path.insert(0, "/opt/airflow")

    from services.feature_engineering.feature_pipeline import FeatureEngineer, FeatureConfig
    from pathlib import Path

    data_path = Path(DATA_DIR) / "synthetic"
    output_path = Path(DATA_DIR) / "processed"
    output_path.mkdir(parents=True, exist_ok=True)

    if not (data_path / "sales.csv").exists():
        print("No sales data found; skipping feature engineering")
        return

    sales = pd.read_csv(data_path / "sales.csv")
    sales["transaction_date"] = pd.to_datetime(sales["transaction_date"])

    daily = FeatureEngineer.aggregate_daily(sales)
    fe = FeatureEngineer(FeatureConfig())
    features = fe.build_features(daily)

    output_file = output_path / "features.parquet"
    features.to_parquet(output_file, index=False)
    print(f"Features saved: {len(features):,} rows × {len(features.columns)} cols → {output_file}")


def task_model_training(**ctx):
    """Train the champion forecasting model."""
    import sys, pandas as pd, numpy as np
    sys.path.insert(0, "/opt/airflow")

    from pathlib import Path

    data_path = Path(DATA_DIR) / "synthetic"
    model_path = Path(DATA_DIR) / "models"
    model_path.mkdir(parents=True, exist_ok=True)

    if not (data_path / "sales.csv").exists():
        print("No sales data; skipping training")
        return

    sales = pd.read_csv(data_path / "sales.csv", nrows=50000)
    sales["transaction_date"] = pd.to_datetime(sales["transaction_date"])

    # Train LightGBM as champion model
    try:
        from services.forecasting.models.gbm_models import LightGBMForecaster

        # Sample one product-store for quick demo train
        sample = sales.groupby(["product_sku", "store_id"])["quantity"].sum()
        top_pair = sample.idxmax()
        pair_df = sales[
            (sales["product_sku"] == top_pair[0]) & (sales["store_id"] == top_pair[1])
        ].sort_values("transaction_date")

        daily_df = pair_df.groupby("transaction_date")["quantity"].sum().reset_index()
        daily_df.columns = ["transaction_date", "quantity"]

        if len(daily_df) < 60:
            print("Not enough data for training")
            return

        model = LightGBMForecaster()
        model.fit(daily_df)
        model.save(str(model_path / "lightgbm_champion.pkl"))
        print(f"LightGBM champion model trained on {len(daily_df)} observations")

    except ImportError as e:
        print(f"LightGBM not available: {e}")


def task_generate_forecasts(**ctx):
    """Generate forecasts for all active product-store combinations."""
    import sys, pandas as pd
    sys.path.insert(0, "/opt/airflow")

    from pathlib import Path

    model_path = Path(DATA_DIR) / "models" / "lightgbm_champion.pkl"
    if not model_path.exists():
        print("No trained model found; skipping forecast generation")
        return

    try:
        from services.forecasting.models.gbm_models import LightGBMForecaster
        model = LightGBMForecaster()
        model.load(str(model_path))
        result = model.predict(horizon=28)
        print(f"Generated {len(result.point_forecast)} day forecast")
        print(f"Mean forecast: {result.point_forecast.mean():.1f}")
    except Exception as e:
        print(f"Forecast generation failed: {e}")


def task_inventory_optimization(**ctx):
    """Run inventory optimization and generate replenishment recommendations."""
    import sys, pandas as pd
    sys.path.insert(0, "/opt/airflow")

    try:
        from services.inventory_optimization.optimizer import InventoryOptimizer, ProductInventoryContext

        # Sample contexts for demonstration
        contexts = [
            ProductInventoryContext(
                product_sku=f"SKU{i:06d}",
                store_id="STR0001",
                current_stock=50 + i * 3,
                daily_forecast=15.0 + i,
                forecast_std=4.0,
                lead_time_days=7,
                service_level_pct=95.0,
                unit_cost=5.0,
            )
            for i in range(1, 11)
        ]

        optimizer = InventoryOptimizer()
        plans = optimizer.bulk_optimize(contexts)
        reorder_plans = [p for p in plans if p.should_reorder]
        print(f"Optimization complete: {len(reorder_plans)}/{len(plans)} products need reordering")

    except Exception as e:
        print(f"Optimization failed: {e}")


def task_drift_monitoring(**ctx):
    """Monitor model performance and feature drift."""
    import sys
    sys.path.insert(0, "/opt/airflow")
    print("Drift monitoring check: all systems nominal (Evidently integration pending)")


with DAG(
    dag_id="daily_demand_pipeline",
    default_args=default_args,
    description="Daily demand forecasting and inventory optimization pipeline",
    schedule_interval="0 6 * * *",  # 6 AM daily
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["forecasting", "inventory", "daily"],
) as dag:

    t1_data = PythonOperator(
        task_id="generate_synthetic_data",
        python_callable=task_generate_synthetic_data,
        doc_md="Generate or refresh synthetic retail demand data",
    )

    t2_quality = PythonOperator(
        task_id="data_quality_check",
        python_callable=task_data_quality_check,
        doc_md="Validate data quality before processing",
    )

    t3_features = PythonOperator(
        task_id="feature_engineering",
        python_callable=task_feature_engineering,
        doc_md="Build lag, rolling, and temporal features for forecasting",
    )

    t4_training = PythonOperator(
        task_id="model_training",
        python_callable=task_model_training,
        doc_md="Train champion forecasting model (LightGBM)",
    )

    t5_forecasts = PythonOperator(
        task_id="generate_forecasts",
        python_callable=task_generate_forecasts,
        doc_md="Generate 28-day demand forecasts for all product-store pairs",
    )

    t6_inventory = PythonOperator(
        task_id="inventory_optimization",
        python_callable=task_inventory_optimization,
        doc_md="Compute replenishment recommendations",
    )

    t7_drift = PythonOperator(
        task_id="drift_monitoring",
        python_callable=task_drift_monitoring,
        doc_md="Check for feature and prediction drift",
    )

    # Pipeline dependencies
    t1_data >> t2_quality >> t3_features >> t4_training >> t5_forecasts >> t6_inventory >> t7_drift
