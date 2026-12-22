FROM python:3.11-slim
WORKDIR /app

# Persist Hugging Face model downloads across container recreation.
ENV HF_HOME=/app/model_cache TRANSFORMERS_CACHE=/app/model_cache

# Docker builds can run on slower or proxied connections. Give PyPI downloads
# enough time and retry transient network failures instead of failing at 15s.
ENV PIP_DEFAULT_TIMEOUT=300 \
    PIP_RETRIES=10 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY pyproject.toml .
RUN python -m pip install --no-cache-dir --timeout 300 --retries 10 .

COPY api ./api
COPY eval ./eval
COPY mcp_server ./mcp_server
COPY generate_claims_data.py ./generate_claims_data.py
COPY data ./data
EXPOSE 8000 8001
