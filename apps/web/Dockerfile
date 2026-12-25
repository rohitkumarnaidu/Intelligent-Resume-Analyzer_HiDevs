# Build from repo root:  docker build -f apps/web/Dockerfile -t intelligent-resume-analyzer .
FROM python:3.11-slim

WORKDIR /app

COPY constraints.txt .
COPY packages/core/pyproject.toml ./packages/core/pyproject.toml
COPY packages/core/src ./packages/core/src
RUN pip install --no-cache-dir -c constraints.txt ./packages/core

COPY apps/web/requirements.txt .
RUN pip install --no-cache-dir -c constraints.txt -r requirements.txt

COPY apps/web/app.py .

RUN groupadd -r appuser && useradd -r -g appuser appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8501

HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8501/')"]

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
