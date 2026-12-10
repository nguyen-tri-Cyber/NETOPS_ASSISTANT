FROM python:3.13-slim
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping libc6 libc-bin openssl libssl3t64 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-runtime.lock ./
RUN python -m pip install --no-cache-dir --only-binary :all: --upgrade pip==26.2.2 \
    && python -m pip install --no-cache-dir --only-binary :all: --require-hashes -r requirements-runtime.lock \
    && python -m pip uninstall -y pip
RUN useradd -m -u 10001 appuser && install -d -m 0700 -o appuser -g appuser /app/llm-state
COPY shared ./shared
COPY services ./services
COPY infra ./infra
COPY alembic.ini ./
USER appuser
