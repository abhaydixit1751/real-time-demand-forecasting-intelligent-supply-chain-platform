FROM python:3.10-slim

RUN pip install --no-cache-dir mlflow==2.19.0 boto3==1.35.80 psycopg2-binary==2.9.10

EXPOSE 5000
CMD ["mlflow", "server"]
