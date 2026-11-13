# Multi-stage Dockerfile for Skillora Backend
# Target 1: Base runtime with CPU PyTorch
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    tesseract-ocr \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Target 2: Production API Image
FROM base AS api
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]

# Target 3: Celery Worker Image (DISABLED)
# NOTE: No Celery worker module (`app.worker.celery_app`) or Redis runtime dependency exists in
# the current codebase. Core async multi-agent orchestration runs in-process via FastAPI asyncio
# background tasks without requiring Redis or Celery.
# If an out-of-process worker is introduced in a future release, restore and verify the target below:
# FROM base AS worker
# COPY . .
# CMD ["celery", "-A", "app.worker.celery_app", "worker", "--loglevel=info", "--concurrency=2", "--max-tasks-per-child=100"]

