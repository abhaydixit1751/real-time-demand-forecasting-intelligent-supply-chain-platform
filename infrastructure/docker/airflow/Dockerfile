FROM apache/airflow:2.9.3-python3.10

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*
USER airflow

RUN pip install --no-cache-dir \
    apache-airflow-providers-postgres==5.11.0 \
    apache-airflow-providers-redis==3.7.1 \
    pandas==2.2.3 \
    numpy==1.26.4 \
    scikit-learn==1.5.2 \
    xgboost==2.1.3 \
    lightgbm==4.5.0 \
    mlflow==2.19.0

COPY --chown=airflow:root . /opt/airflow/project
ENV PYTHONPATH=/opt/airflow/project

WORKDIR /opt/airflow
