#!/usr/bin/env bash
# Ambiente local de homologação: bancos, API e web no Docker; RAG e agentes no host (GPU e Ollama).
#
# Uso: scripts/homolog.sh [subir|parar|status]
#
# Os modelos do Ollama precisam estar baixados; o script só confere. Os modelos de embedding,
# reordenação e voz são baixados do Hugging Face pelo próprio RAG na primeira execução.
set -euo pipefail

cd "$(dirname "$0")/.."
RAIZ="$PWD"
ARQUIVO_ENV="apps/api/.env"
PASTA="$RAIZ/.homolog"
LOG_RAG="$PASTA/rag.log"
PID_RAG="$PASTA/rag.pid"
URL_RAG="http://127.0.0.1:8010"
MODELOS_OLLAMA=("qwen2.5:7b" "qwen2.5:14b" "qwen2.5vl:7b")
ESPERA_RAG_S="${ESPERA_RAG_S:-900}"

diz() { printf '\n== %s\n' "$*"; }
falha() { printf '\nERRO: %s\n' "$*" >&2; exit 1; }

carregar_env() {
  if [[ ! -f "$ARQUIVO_ENV" ]]; then
    cp .env.example "$ARQUIVO_ENV"
    echo "Criei $ARQUIVO_ENV a partir de .env.example. Preencha PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET para o Open Finance."
  fi
  set -a
  # shellcheck disable=SC1090
  . "$ARQUIVO_ENV"
  set +a
}

compose() { docker compose --env-file "$ARQUIVO_ENV" "$@"; }

conferir_ferramentas() {
  local f
  for f in docker uv curl; do
    command -v "$f" >/dev/null || falha "instale '$f' antes de continuar."
  done
  docker info >/dev/null 2>&1 || falha "o Docker não está rodando."
}

conferir_ollama() {
  local url="${OLLAMA_URL:-http://localhost:11434}" instalados modelo faltam=()
  instalados="$(curl -fsS --max-time 5 "$url/api/tags")" || falha "o Ollama não responde em $url."
  for modelo in "${MODELOS_OLLAMA[@]}"; do
    grep -q "\"name\":\"$modelo\"" <<<"$instalados" || faltam+=("$modelo")
  done
  if ((${#faltam[@]})); then
    falha "modelos do Ollama que faltam: ${faltam[*]}. Baixe cada um com 'ollama pull <modelo>'."
  fi
  echo "Modelos do Ollama: ${MODELOS_OLLAMA[*]}"
}

subir_bancos() {
  # Antes, o banco do RAG pertencia ao projeto "rag" do compose. O volume com o índice é preservado.
  local projeto
  projeto="$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project" }}' pandora-rag-db 2>/dev/null || true)"
  if [[ -n "$projeto" && "$projeto" != "pandora" ]]; then
    echo "Removendo o contêiner antigo pandora-rag-db (os dados ficam no volume rag_pandora_rag_db)."
    docker rm -f pandora-rag-db >/dev/null
  fi
  compose up -d --wait db db-rag
}

trechos_indexados() {
  docker exec pandora-rag-db psql -U pandora -d pandora_rag -Atc "select count(*) from chunks" 2>/dev/null || echo 0
}

preparar_indice() {
  uv sync --quiet --frozen --directory services/rag
  local n
  n="$(trechos_indexados)"
  if ((n > 0)); then
    echo "Índice do RAG: $n trechos."
    return
  fi
  diz "Índice vazio: coletando as fontes oficiais e indexando (demora na primeira vez)"
  uv run --frozen --directory services/rag pandora-rag coletar
  uv run --frozen --directory services/rag pandora-rag extrair
  uv run --frozen --directory services/rag pandora-rag indexar
}

campo_saude() { curl -fsS --max-time 3 "$URL_RAG/saude" 2>/dev/null || true; }

subir_rag() {
  mkdir -p "$PASTA"
  if [[ -n "$(campo_saude)" ]]; then
    echo "O RAG já está no ar em $URL_RAG."
  else
    nohup services/rag/.venv/bin/pandora-rag servir >"$LOG_RAG" 2>&1 &
    echo $! >"$PID_RAG"
  fi
  local inicio=$SECONDS saude
  while true; do
    saude="$(campo_saude)"
    grep -q '"pronto":true' <<<"$saude" && break
    if [[ -n "$saude" ]] && ! grep -q '"estado":"carregando"' <<<"$saude"; then
      falha "o RAG não carregou: $saude (veja $LOG_RAG)"
    fi
    if [[ -f "$PID_RAG" ]] && ! kill -0 "$(cat "$PID_RAG")" 2>/dev/null; then
      tail -n 20 "$LOG_RAG" >&2
      falha "o processo do RAG terminou (veja $LOG_RAG)."
    fi
    ((SECONDS - inicio < ESPERA_RAG_S)) || falha "o RAG não ficou pronto em ${ESPERA_RAG_S}s (veja $LOG_RAG)."
    sleep 3
  done
  echo "RAG pronto: $(campo_saude)"
}

conferir_ligacoes() {
  curl -fsS --max-time 5 http://localhost:8000/saude >/dev/null || falha "a API não responde em http://localhost:8000."
  compose exec -T api python -c \
    "import urllib.request; urllib.request.urlopen('http://host.docker.internal:8010/saude', timeout=5)" ||
    falha "a API (no Docker) não alcança o RAG no host."
  curl -fsS --max-time 10 http://localhost:3000 >/dev/null || falha "o web não responde em http://localhost:3000."
  echo "API -> banco e RAG: ok. Web: ok."
}

subir() {
  conferir_ferramentas
  carregar_env
  diz "Modelos locais"
  conferir_ollama
  diz "Bancos"
  subir_bancos
  diz "Acervo do RAG"
  preparar_indice
  diz "RAG e agentes (host)"
  subir_rag
  diz "API e web"
  compose up -d --build --wait api web
  diz "Conferindo as ligações"
  conferir_ligacoes
  diz "Pronto"
  echo "Web:  http://localhost:3000"
  echo "API:  http://localhost:8000/docs"
  echo "RAG:  $URL_RAG/saude   (log em $LOG_RAG)"
}

parar() {
  conferir_ferramentas
  carregar_env
  if [[ -f "$PID_RAG" ]]; then
    kill "$(cat "$PID_RAG")" 2>/dev/null || true
    rm -f "$PID_RAG"
    echo "RAG parado."
  fi
  compose stop
}

status() {
  conferir_ferramentas
  carregar_env
  compose ps
  local saude
  saude="$(campo_saude)"
  echo "RAG: ${saude:-fora do ar}"
}

case "${1:-subir}" in
  subir) subir ;;
  parar) parar ;;
  status) status ;;
  *) falha "use: scripts/homolog.sh [subir|parar|status]" ;;
esac
