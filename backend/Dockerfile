# Build from the REPOSITORY ROOT so the tracker script is included:
#   docker build -f backend/Dockerfile -t trusttrack-api .
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    TRACKER_JS_PATH=/app/tracking/trusttrack.js
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/ /app/backend/
COPY tracking/ /app/tracking/
RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
# Migrations + idempotent reference data, then serve.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --workers ${WEB_CONCURRENCY:-2}"]
