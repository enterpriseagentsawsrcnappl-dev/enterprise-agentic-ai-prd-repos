# Platform API image. Build from the prd-repos folder so agentic-core is in the context:
#   docker build -f ch26-platform-api/Dockerfile -t agentic-platform-api:local .
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /build

# agentic-core is the only shared package. Every chapter module this service uses is bundled
# in ch26-platform-api itself, so nothing else from the other repos is needed in the image.
COPY agentic-core /build/agentic-core
COPY ch26-platform-api /build/ch26-platform-api

RUN pip install --default-timeout=300 --retries 10 /build/agentic-core /build/ch26-platform-api

WORKDIR /app
# Runtime data the services read relative to the working directory.
RUN cp -r /build/ch26-platform-api/samples /app/samples \
 && cp -r /build/ch26-platform-api/database /app/database \
 && mkdir -p /app/scripts && cp /build/ch26-platform-api/scripts/migrate.py /app/scripts/ \
 && mkdir -p /app/mcp_servers && cp /build/ch26-platform-api/mcp_servers/manifest.json /app/mcp_servers/ \
 && mkdir -p /app/evals && cp -r /build/ch26-platform-api/evals/datasets /app/evals/datasets \
 && rm -rf /build \
 && useradd --create-home --uid 10001 app \
 && touch /app/scripts/__init__.py && chown -R app /app

ENV TOOL_MANIFEST_PATH=/app/mcp_servers/manifest.json \
    EVAL_DATASET_DIR=/app/evals/datasets \
    SAMPLES_DIR=/app/samples

USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=12 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health/live').status==200 else 1)"
CMD ["uvicorn", "agentic.platform.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
