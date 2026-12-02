FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first, so code changes do not invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# The embedding model is downloaded on first use into this directory (a volume in Compose).
ENV PATH="/app/.venv/bin:$PATH" \
    EMBEDDING_CACHE_DIR=/models
RUN useradd --create-home appuser && mkdir /models && chown appuser /models
USER appuser

EXPOSE 8000
# Apply migrations, then serve. Fine for one instance; run migrations as a separate
# deploy step once there are several.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
