FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd -m -u 10001 appuser
COPY contracts ./contracts
COPY shared ./shared
COPY services ./services
COPY docs/CHUONG_7_LAP_TRINH_MANG.md ./docs/CHUONG_7_LAP_TRINH_MANG.md
COPY infra ./infra
COPY alembic.ini ./
USER appuser
