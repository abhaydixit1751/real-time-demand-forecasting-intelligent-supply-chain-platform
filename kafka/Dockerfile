FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir aiokafka==0.11.0 pandas==2.2.3 numpy==1.26.4

COPY . .

CMD ["python", "-c", "print('Kafka service ready. Use producers/ or consumers/ scripts.')"]
