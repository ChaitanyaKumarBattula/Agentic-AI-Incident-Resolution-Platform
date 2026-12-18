FROM python:3.12-slim
WORKDIR /app
COPY src/lab_collector.py /app/lab_collector.py
USER 65534:65534
CMD ["python", "-B", "lab_collector.py"]
