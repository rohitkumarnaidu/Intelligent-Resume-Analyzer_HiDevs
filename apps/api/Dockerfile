# Build from repo root:  docker build -f apps/api/Dockerfile -t intelligent-resume-analyzer-api .
FROM python:3.11-slim AS builder

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
COPY packages/core ./packages/core
COPY apps/api/requirements.txt ./apps/api/requirements.txt
COPY constraints.txt ./constraints.txt
RUN pip install --no-cache-dir -c constraints.txt ./packages/core -r apps/api/requirements.txt

FROM python:3.11-slim

RUN groupadd -r appuser && useradd -r -g appuser appuser
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1

WORKDIR /app
COPY apps/api ./apps/api

USER appuser
EXPOSE 8000

HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]

CMD ["uvicorn", "apps.api.server:app", "--host", "0.0.0.0", "--port", "8000"]
