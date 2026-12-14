#!/usr/bin/env bash
# Ambiente local do PANDORA: bancos, API e web no Docker; RAG e agentes no host (GPU e Ollama).
#
# Uso:
#   ./pandora                  (ou scripts/homolog.sh subir)
#   ./pandora parar            (para RAG e contêineres)
#   ./pandora status           (mostra estado e endereços de acesso)
#   ./pandora reiniciar        (para e sobe novamente)
#   ./pandora logs             (acompanha logs de API e Web)
#   ./pandora confiar          (exporta o certificado do HTTPS local e mostra como instalá-lo)
#
# Configura automaticamente apps/api/.env, inicia o Ollama e baixa os modelos faltantes,
# coleta/indexa o corpus do RAG na primeira execução e libera acesso na rede local (LAN).
set -euo pipefail

cd -- "$(dirname -- "$0")/.."
RAIZ="$PWD"
ARQUIVO_ENV="apps/api/.env"
PASTA="$RAIZ/.homolog"
LOG_RAG="$PASTA/rag.log"
PID_RAG="$PASTA/rag.pid"
LOG_OLLAMA="$PASTA/ollama.log"
URL_RAG="http://127.0.0.1:8010"
MODELOS_OLLAMA=("qwen2.5:7b" "qwen2.5:14b" "qwen2.5vl:7b")
ESPERA_RAG_S="${ESPERA_RAG_S:-900}"

diz() { printf '\n== %s\n' "$*"; }
falha() { printf '\nERRO: %s\n' "$*" >&2; exit 1; }

carregar_env() {
  if [[ ! -f "$ARQUIVO_ENV" ]]; then
    install -m 600 .env.example "$ARQUIVO_ENV"
    echo "Criei $ARQUIVO_ENV a partir de .env.example. Preencha PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET se for usar as chaves globais (ou cada pessoa pode informar as suas na tela)."
  else
    chmod 600 "$ARQUIVO_ENV"
  fi
  python3 - "$ARQUIVO_ENV" <<'PY'
import os
import secrets
import sys
from pathlib import Path

caminho = Path(sys.argv[1])
linhas = caminho.read_text(encoding="utf-8").splitlines()
indice = None
valor_atual = ""
for i, linha in enumerate(linhas):
    limpa = linha.rstrip("\r")
    if "=" not in limpa or limpa.lstrip().startswith("#"):
        continue
    chave, valor = limpa.split("=", 1)
    if chave.strip() == "PANDORA_CHAVE_CREDENCIAIS":
        indice = i
        v = valor.strip()
        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            v = v[1:-1].strip()
        valor_atual = v
        break

if not valor_atual:
    nova = f"PANDORA_CHAVE_CREDENCIAIS={secrets.token_urlsafe(32)}"
    if indice is not None:
        linhas[indice] = nova
    else:
        linhas.append(nova)
    conteudo = ("\n".join(linhas) + "\n").encode("utf-8")
    fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, conteudo)
    finally:
        os.close(fd)
PY
  # Faz parsing literal linha a linha sem `source` (evita execução de shell e suporta regex sem aspas).
  local linha chave valor
  while IFS= read -r linha || [[ -n "$linha" ]]; do
    linha="${linha%$'\r'}"
    [[ -z "$linha" || "$linha" =~ ^[[:space:]]*# ]] && continue
    [[ "$linha" == *=* ]] || continue
    chave="${linha%%=*}"
    chave="${chave#"${chave%%[![:space:]]*}"}"
    chave="${chave%"${chave##*[![:space:]]}"}"
    [[ "$chave" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
    valor="${linha#*=}"
    if [[ ( "$valor" == \"*\" && "$valor" == *\" ) || ( "$valor" == \'*\' && "$valor" == *\' ) ]]; then
      valor="${valor:1:${#valor}-2}"
    fi
    export "$chave=$valor"
  done < "$ARQUIVO_ENV"
}

compose() { docker compose --env-file "$ARQUIVO_ENV" "$@"; }

conferir_ferramentas() {
  local f
  for f in docker uv curl; do
    command -v "$f" >/dev/null || falha "instale '$f' antes de continuar."
  done
}

preparar_docker() {
  if ! docker info >/dev/null 2>&1; then
    if [[ "$(uname -s)" == "Darwin" && -d "/Applications/Docker.app" ]]; then
      echo "Docker parado. Abrindo o Docker Desktop..."
      open -a Docker
      local inicio=$SECONDS
      while ! docker info >/dev/null 2>&1; do
        ((SECONDS - inicio < 60)) || falha "o Docker não iniciou em 60s. Abra o Docker Desktop manualmente e tente de novo."
        sleep 2
      done
    else
      falha "o Docker não está rodando. Inicie o serviço Docker e tente de novo."
    fi
  fi
}

sem_internet() { ! curl -s --max-time 5 -o /dev/null https://registry-1.docker.io/v2/; }

aviso_sem_modelo() {
  echo "AVISO: $1"
  echo "O PANDORA sobe assim mesmo: a Elpis responde em modo de consulta, com trechos do acervo."
}

preparar_ollama() {
  local url="${OLLAMA_URL:-http://localhost:11434}" instalados modelo
  if ! curl -fsS --max-time 3 "$url/api/tags" >/dev/null 2>&1; then
    if command -v ollama >/dev/null 2>&1; then
      echo "Ollama parado. Iniciando 'ollama serve' em segundo plano..."
      mkdir -p -m 700 "$PASTA"
      nohup ollama serve >"$LOG_OLLAMA" 2>&1 &
      local inicio=$SECONDS
      while ! curl -fsS --max-time 2 "$url/api/tags" >/dev/null 2>&1; do
        if ((SECONDS - inicio >= 30)); then
          aviso_sem_modelo "o Ollama não respondeu em $url (veja $LOG_OLLAMA)."
          return
        fi
        sleep 1
      done
    else
      aviso_sem_modelo "o Ollama não está instalado nem respondendo em $url ('brew install ollama' ou https://ollama.com)."
      return
    fi
  fi

  instalados="$(curl -fsS --max-time 5 "$url/api/tags")"
  for modelo in "${MODELOS_OLLAMA[@]}"; do
    if ! grep -Fq "\"name\":\"$modelo\"" <<<"$instalados"; then
      echo "Baixando modelo '$modelo' (primeira execução)..."
      if ! command -v ollama >/dev/null 2>&1 || ! ollama pull "$modelo"; then
        aviso_sem_modelo "não consegui baixar o modelo '$modelo'."
        return
      fi
    fi
  done
  echo "Modelos do Ollama prontos: ${MODELOS_OLLAMA[*]}"
}

subir_bancos() {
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
  uv sync --quiet --frozen --directory services/rag ||
    { [[ -x services/rag/.venv/bin/pandora-rag ]] && echo "AVISO: não atualizei o ambiente do RAG; uso o que já existe."; } ||
    falha "não foi possível preparar o ambiente do RAG (a primeira execução precisa de internet)."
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

# A cópia do acervo no banco do app é o que responde quando o modelo não pode.
copiar_acervo() {
  local senha="${POSTGRES_PASSWORD:-pandora_local}"
  PANDORA_DB_URL="postgresql://pandora:$senha@localhost:5434/pandora" \
    uv run --quiet --frozen --directory apps/api python ../../scripts/exportar_acervo.py ||
    echo "AVISO: não copiei o acervo para o banco do app; sem o modelo, a conversa fica indisponível."
}

campo_saude() { curl -fsS --max-time 3 "$URL_RAG/saude" 2>/dev/null || true; }

subir_rag() {
  mkdir -p -m 700 "$PASTA"
  if [[ -n "$(campo_saude)" ]]; then
    echo "O RAG já está no ar em $URL_RAG."
  else
    nohup services/rag/.venv/bin/pandora-rag servir >"$LOG_RAG" 2>&1 &
    echo $! >"$PID_RAG"
  fi
  local inicio=$SECONDS saude pid_rag
  while true; do
    saude="$(campo_saude)"
    grep -Fq '"pronto":true' <<<"$saude" && break
    if [[ -n "$saude" ]] && ! grep -Fq '"estado":"carregando"' <<<"$saude"; then
      falha "o RAG não carregou: $saude (veja $LOG_RAG)"
    fi
    if [[ -f "$PID_RAG" ]]; then
      pid_rag="$(cat "$PID_RAG" 2>/dev/null || true)"
      if [[ "$pid_rag" =~ ^[0-9]+$ ]] && ! kill -0 "$pid_rag" 2>/dev/null; then
        tail -n 20 "$LOG_RAG" >&2
        falha "o processo do RAG terminou (veja $LOG_RAG)."
      fi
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
  # -k: o certificado é da CA local do Caddy, que este computador pode ainda não ter instalado.
  curl -fsSk --max-time 10 "https://localhost:${PANDORA_HTTPS_PORT:-443}/api/saude" >/dev/null ||
    falha "o proxy HTTPS não responde em https://localhost:${PANDORA_HTTPS_PORT:-443} (veja './pandora logs')."
  echo "API -> banco e RAG: ok. Web: ok. HTTPS (proxy): ok."
}

ip_rede_local() {
  local ip=""
  if command -v ipconfig >/dev/null 2>&1; then
    ip="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
  fi
  if [[ -z "$ip" ]] && command -v hostname >/dev/null 2>&1; then
    ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
  fi
  if [[ -z "$ip" ]] && command -v ifconfig >/dev/null 2>&1; then
    ip="$(ifconfig 2>/dev/null | awk '/inet / && $2 != "127.0.0.1" {print $2; exit}' || true)"
  fi
  echo "$ip"
}

# O proxy HTTPS atende por localhost e pelo IP da rede: o certificado precisa nomear os dois.
definir_enderecos_do_proxy() {
  local ip enderecos="https://localhost"
  ip="$(ip_rede_local)"
  if [[ -n "$ip" && "${PANDORA_HOST_BIND:-0.0.0.0}" != "127.0.0.1" ]]; then
    enderecos+=", https://$ip"
    export PANDORA_PROXY_SNI="$ip"
  fi
  export PANDORA_PROXY_ENDERECOS="$enderecos"
}

mostrar_enderecos() {
  local ip porta_https=""
  ip="$(ip_rede_local)"
  [[ "${PANDORA_HTTPS_PORT:-443}" != "443" ]] && porta_https=":${PANDORA_HTTPS_PORT}"
  echo ""
  echo "============================================================"
  echo "  PANDORA no ar!"
  echo "  Neste computador:   http://localhost:3000"
  if [[ -n "$ip" && "${PANDORA_HOST_BIND:-0.0.0.0}" != "127.0.0.1" ]]; then
    echo "  Na mesma rede LAN:  https://$ip$porta_https  (microfone e PIN só funcionam em HTTPS)"
    echo "                      http://$ip:3000  (sem TLS: sem microfone)"
    echo "  1ª vez em cada aparelho: ./pandora confiar (instala o certificado local)"
    echo "  API (Swagger):      http://$ip:8000/docs"
  else
    echo "  API (Swagger):      http://localhost:8000/docs"
  fi
  echo "  RAG (local):        $URL_RAG/saude"
  echo "  Comandos:           ./pandora status | ./pandora logs | ./pandora parar"
  echo "============================================================"
}

subir() {
  conferir_ferramentas
  carregar_env
  preparar_docker
  if sem_internet; then
    export HF_HUB_OFFLINE=1
  fi
  diz "Modelos locais (Ollama)"
  preparar_ollama
  diz "Bancos"
  subir_bancos
  diz "Acervo do RAG"
  preparar_indice
  diz "RAG e agentes (host)"
  subir_rag
  diz "API, web e HTTPS"
  definir_enderecos_do_proxy
  if sem_internet; then
    echo "Sem internet: uso as imagens já construídas."
    compose up -d --wait api web proxy
  else
    compose up -d --build --wait api web proxy
  fi
  diz "Acervo do modo de consulta"
  copiar_acervo
  diz "Conferindo as ligações"
  conferir_ligacoes
  mostrar_enderecos
}

parar() {
  conferir_ferramentas
  carregar_env
  if [[ -f "$PID_RAG" ]]; then
    local pid_rag
    pid_rag="$(cat "$PID_RAG" 2>/dev/null || true)"
    if [[ "$pid_rag" =~ ^[0-9]+$ ]]; then
      kill "$pid_rag" 2>/dev/null || true
    fi
    rm -f "$PID_RAG"
    echo "RAG parado."
  fi
  if docker info >/dev/null 2>&1; then
    compose stop
  else
    echo "Docker não está rodando; nada para parar nos contêineres."
  fi
}

status() {
  conferir_ferramentas
  carregar_env
  if docker info >/dev/null 2>&1; then
    compose ps
  else
    echo "Docker: parado"
  fi
  local saude
  saude="$(campo_saude)"
  echo "RAG: ${saude:-fora do ar}"
  if [[ -n "$saude" ]]; then
    mostrar_enderecos
  fi
}

confiar() {
  conferir_ferramentas
  carregar_env
  docker info >/dev/null 2>&1 || falha "o Docker não está rodando."
  mkdir -p -m 700 "$PASTA"
  local certificado="$PASTA/pandora-ca.crt"
  compose cp proxy:/data/caddy/pki/authorities/local/root.crt "$certificado" >/dev/null 2>&1 ||
    falha "o certificado ainda não existe: suba o PANDORA antes (./pandora)."
  cat <<TEXTO

Certificado da CA local do PANDORA: $certificado
Instale UMA vez em cada aparelho que vai abrir o PANDORA por HTTPS.

  macOS (este computador), pede a senha de administrador:
    sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain "$certificado"
  iPhone/iPad: mande o arquivo por AirDrop, abra e instale em Ajustes > Perfil baixado; depois ative em
    Ajustes > Geral > Sobre > Ajuste de Confiança em Certificados.
  Android: Configurações > Segurança > Criptografia e credenciais > Instalar um certificado > Certificado de CA.
  Windows: clique duas vezes no arquivo > Instalar certificado > Máquina local > Autoridades de Certificação Raiz Confiáveis.

Reinicie o navegador depois de instalar. Sem instalar, o Chrome mostra um aviso, mas o microfone funciona
depois de "Avançado > Continuar".
TEXTO
}

logs() {
  conferir_ferramentas
  carregar_env
  docker info >/dev/null 2>&1 || falha "o Docker não está rodando."
  echo "Acompanhando logs de API e Web (Ctrl+C para sair)..."
  compose logs -f --tail=50 api web
}

ajuda() {
  cat <<'EOF'
Uso: ./pandora [comando]

Comandos:
  subir       Prepara .env, Ollama/modelos, bancos, RAG, API e Web (padrão)
  parar       Para o RAG e os contêineres Docker
  reiniciar   Para e sobe novamente toda a pilha
  status      Mostra estado dos serviços e o link de acesso na rede local
  logs        Mostra os logs em tempo real de API e Web
  confiar     Exporta o certificado do HTTPS local e mostra como instalá-lo nos aparelhos
  ajuda       Mostra esta ajuda
EOF
}

case "${1:-subir}" in
  subir) subir ;;
  parar) parar ;;
  reiniciar) parar && subir ;;
  status) status ;;
  logs) logs ;;
  confiar) confiar ;;
  ajuda|-h|--help) ajuda ;;
  *) falha "comando desconhecido '$1'. Use: ./pandora [subir|parar|reiniciar|status|logs|confiar|ajuda]" ;;
esac
