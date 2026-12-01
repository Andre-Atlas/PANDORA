# Contexto de build: a raiz do repositório (`docker compose build api`).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /repo/apps/api

# Dependências primeiro, para o cache do Docker sobreviver a mudanças no código.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/api/src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 pandora
USER pandora

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/saude')"

CMD [".venv/bin/uvicorn", "pandora_api.principal:app", "--host", "0.0.0.0", "--port", "8000"]
