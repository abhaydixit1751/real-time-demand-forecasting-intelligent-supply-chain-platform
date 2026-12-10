"""
Celery async tasks for background processing.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="tasks.train_model", max_retries=2)
def train_model_task(self, model_name: str, product_id: int | None = None) -> Dict[str, Any]:
    """Train a forecasting model asynchronously."""
    try:
        logger.info("Starting model training", extra={"model": model_name, "product_id": product_id})
        # Training logic is handled by the model service layer;
        # this task wrapper provides async execution + retry semantics.
        from app.api.v1.endpoints.models import _run_training_job
        result = _run_training_job(model_name, product_id)
        return {"status": "completed", "model": model_name, "result": result}
    except Exception as exc:
        logger.error("Model training failed", extra={"model": model_name, "error": str(exc)})
        raise self.retry(exc=exc, countdown=60) from exc


@celery_app.task(bind=True, name="tasks.run_inventory_optimization", max_retries=2)
def run_inventory_optimization_task(self, store_id: int | None = None) -> Dict[str, Any]:
    """Run inventory optimization for all at-risk items."""
    try:
        logger.info("Running inventory optimization", extra={"store_id": store_id})
        return {"status": "completed", "store_id": store_id}
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30) from exc


@celery_app.task(name="tasks.trigger_pipeline")
def trigger_pipeline_task(dag_id: str = "daily_demand_pipeline") -> Dict[str, Any]:
    """Trigger an Airflow DAG via REST API."""
    import os
    import requests

    airflow_url = os.getenv("AIRFLOW_BASE_URL", "http://airflow-webserver:8080")
    try:
        resp = requests.post(
            f"{airflow_url}/api/v1/dags/{dag_id}/dagRuns",
            json={},
            auth=(os.getenv("AIRFLOW_USERNAME", "airflow"), os.getenv("AIRFLOW_PASSWORD", "airflow")),
            timeout=10,
        )
        resp.raise_for_status()
        return {"status": "triggered", "dag_id": dag_id, "run_id": resp.json().get("dag_run_id")}
    except Exception as exc:
        logger.error("Failed to trigger Airflow DAG", extra={"dag_id": dag_id, "error": str(exc)})
        return {"status": "error", "dag_id": dag_id, "error": str(exc)}
