# Contexto de build: a raiz do repositório (`docker compose build api`).

# O LightGBM precisa do OpenMP (libgomp), que a imagem slim não traz: vem da imagem oficial completa.
FROM python:3.12 AS openmp
RUN mkdir /omp && cp -a /usr/lib/*-linux-gnu/libgomp.so.1* /omp/

FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/
COPY --from=openmp /omp/ /usr/local/lib/
RUN ldconfig

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /repo/apps/api

# Dependências primeiro, para o cache do Docker sobreviver a mudanças no código da API.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
COPY workers/ingestion /repo/workers/ingestion
COPY services/ml /repo/services/ml
RUN uv sync --frozen --no-dev --no-install-project

# Treino reprodutível do classificador (RF02): gera o dataset sintético (semente fixa) e treina.
FROM base AS modelo
WORKDIR /repo/services/ml/sintetico
RUN /repo/apps/api/.venv/bin/python gerar_dataset.py \
 && /repo/apps/api/.venv/bin/pandora-ml treinar --dados saida/transacoes.csv --saida /modelo/classificador.joblib

FROM base
COPY apps/api/src ./src
RUN uv sync --frozen --no-dev
COPY --from=modelo /modelo /repo/modelo
ENV PANDORA_MODELO_CLASSIFICADOR=/repo/modelo/classificador.joblib

RUN useradd --create-home --uid 10001 pandora
USER pandora

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/saude')"

CMD [".venv/bin/uvicorn", "pandora_api.principal:app", "--host", "0.0.0.0", "--port", "8000"]
