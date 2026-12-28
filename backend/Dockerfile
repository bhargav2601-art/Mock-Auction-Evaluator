FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    ENVIRONMENT=production \
    DATABASE_URL=sqlite:////app/data/processed/ipl_intelligence.db

RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev curl && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Decompress the sanitized public SQLite seed DB into the exact runtime path at build time
# (zero downloads or ingestion required during startup).
RUN python scripts/unpack_seed.py

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

# Also run unpack_seed.py idempotently on boot in case a mounted volume shadows /app/data
CMD ["sh", "-c", "python scripts/unpack_seed.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
