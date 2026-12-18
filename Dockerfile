# Answerly phone service for the shared server (infra/compose.yaml): no labs, no local models.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp TZ=Asia/Seoul
WORKDIR /srv/answerly
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
COPY . .
USER 10002:10002
CMD ["python", "-W", "ignore::DeprecationWarning", "-m", "uvicorn", "phone_server:app", "--host", "0.0.0.0", "--port", "8017"]
