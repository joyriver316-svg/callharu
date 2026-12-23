# Answerly phone service for the shared server (infra/compose.yaml): no labs. The local models
# run on CPU; their files are mounted at /srv/answerly/.models, not built into the image.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp TZ=Asia/Seoul
# llama.cpp's CPU build needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/answerly
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
RUN apt-get update && apt-get install -y --no-install-recommends mariadb-client && rm -rf /var/lib/apt/lists/*
COPY . .
USER 10002:10002
RUN python -B tests/test_server_console.py
CMD ["python", "-W", "ignore::DeprecationWarning", "-m", "uvicorn", "admin.phone_server:app", "--host", "0.0.0.0", "--port", "8017"]
