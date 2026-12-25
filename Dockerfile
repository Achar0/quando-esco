FROM python:3.14-slim AS base
WORKDIR /app

# The libraries, exactly the ones in uv.lock: uv checks their hashes
FROM ghcr.io/astral-sh/uv:0.14 AS uv
FROM base AS libraries
COPY --from=uv /uv /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache --no-python-downloads

FROM base
COPY --from=libraries /app/.venv ./.venv
COPY quando_esco ./quando_esco
ENV PATH=/app/.venv/bin:$PATH DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1
USER 1000:10
CMD ["python", "-u", "-m", "quando_esco"]
