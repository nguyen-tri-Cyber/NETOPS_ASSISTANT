FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd -m -u 10001 appuser
COPY contracts ./contracts
COPY shared ./shared
COPY services ./services
USER appuser
