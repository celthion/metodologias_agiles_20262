ARG PYTHON_BASE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

FROM ${PYTHON_BASE} AS dependencias
WORKDIR /build
RUN python -m pip install --no-cache-dir poetry==1.8.5 poetry-plugin-export==1.8.0
COPY pyproject.toml poetry.lock ./
COPY deployment/torch-cpu.txt ./
RUN poetry export --format requirements.txt --only despliegue --output /tmp/servicio.txt \
    && python -m venv /opt/servicio \
    && /opt/servicio/bin/pip install --no-cache-dir --require-hashes -r /tmp/servicio.txt \
    && /opt/servicio/bin/pip install --no-cache-dir --require-hashes --no-deps -r torch-cpu.txt \
    && /opt/servicio/bin/pip check \
    && /opt/servicio/bin/python -c "import torch; assert torch.__version__ == '2.9.1+cpu'"

FROM ${PYTHON_BASE} AS artefacto
ENV PATH=/opt/servicio/bin:$PATH \
    PYTHONPATH=/app/src \
    HF_HOME=/opt/huggingface \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /app
COPY --from=dependencias /opt/servicio /opt/servicio
COPY src/canticos_futbol/__init__.py src/canticos_futbol/
COPY src/canticos_futbol/models/ src/canticos_futbol/models/
COPY src/canticos_futbol/deployment/modelo.py src/canticos_futbol/deployment/
COPY data/modeling/configuracion.json data/modeling/
COPY scripts/deployment/preparar_modelo.py scripts/deployment/
RUN python -m scripts.deployment.preparar_modelo

FROM ${PYTHON_BASE} AS servicio
ENV PATH=/opt/servicio/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/huggingface \
    HF_HUB_OFFLINE=1 \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TOKENIZERS_PARALLELISM=false
WORKDIR /app
COPY --from=dependencias /opt/servicio /opt/servicio
COPY --from=artefacto /opt/huggingface/hub /opt/huggingface/hub
COPY src/canticos_futbol/__init__.py src/canticos_futbol/
COPY src/canticos_futbol/models/ src/canticos_futbol/models/
COPY src/canticos_futbol/deployment/ src/canticos_futbol/deployment/
COPY data/modeling/configuracion.json data/modeling/
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=3 \
  CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/readyz', timeout=3).close()"]
CMD ["uvicorn", "canticos_futbol.deployment.api:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--limit-concurrency", "32", "--timeout-keep-alive", "5", "--timeout-graceful-shutdown", "9", "--no-access-log", "--no-proxy-headers"]
