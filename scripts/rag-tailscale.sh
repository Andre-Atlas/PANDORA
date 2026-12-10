#!/usr/bin/env bash
# Elpis (RAG) deste computador exposta só na rede do Tailscale, protegida por token, para uma API hospedada usá-la.
#
# Uso:
#   scripts/rag-tailscale.sh subir     (troca o RAG local por um que escuta no endereço do Tailscale, com token)
#   scripts/rag-tailscale.sh parar     (para e deixa o RAG local normal, só em 127.0.0.1, como antes)
#   scripts/rag-tailscale.sh status    (endereço, token configurado e saúde)
#   scripts/rag-tailscale.sh token     (mostra a variável para colocar na API hospedada: não cole em lugar público)
#
# O token fica em ~/.pandora/rag-token (só o dono lê) e é criado na primeira vez. A API hospedada usa
# PANDORA_RAG_URL=http://<endereço do Tailscale>:8010 e PANDORA_RAG_TOKEN=<o mesmo token>.
# Enquanto estiver assim, a API deste computador (Docker) só fala com o RAG se receber o mesmo token e a mesma URL.
set -euo pipefail

cd -- "$(dirname -- "$0")/.."
RAIZ="$PWD"
PASTA="$RAIZ/.homolog"
PID="$PASTA/rag.pid"
LOG="$PASTA/rag-tailscale.log"
ARQUIVO_TOKEN="$HOME/.pandora/rag-token"
PORTA=8010
TS="${TAILSCALE_BIN:-$(command -v tailscale || echo /Applications/Tailscale.app/Contents/MacOS/Tailscale)}"

ip_tailscale() {
  local ip
  ip="$("$TS" ip -4 2>/dev/null | head -1 || true)"
  [[ -n "$ip" ]] || { echo "Tailscale desligado ou sem endereço. Abra o app e entre na conta." >&2; exit 1; }
  echo "$ip"
}

garantir_token() {
  if [[ ! -s "$ARQUIVO_TOKEN" ]]; then
    mkdir -p -m 700 "$(dirname "$ARQUIVO_TOKEN")"
    (umask 077 && openssl rand -hex 24 >"$ARQUIVO_TOKEN")
  fi
  chmod 600 "$ARQUIVO_TOKEN"
}

carregar_env() {
  # Parsing literal, sem `source`, como o homolog.sh.
  local linha chave valor
  [[ -f apps/api/.env ]] || return 0
  while IFS= read -r linha || [[ -n "$linha" ]]; do
    linha="${linha%$'\r'}"
    [[ -z "$linha" || "$linha" =~ ^[[:space:]]*# || "$linha" != *=* ]] && continue
    chave="${linha%%=*}"
    [[ "$chave" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
    valor="${linha#*=}"
    if [[ ( "$valor" == \"*\" && "$valor" == *\" ) || ( "$valor" == \'*\' && "$valor" == *\' ) ]]; then
      valor="${valor:1:${#valor}-2}"
    fi
    export "$chave=$valor"
  done <apps/api/.env
}

parar_rag() {
  local antigo
  antigo="$(lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
  if [[ -n "$antigo" ]]; then
    kill "$antigo"
    for _ in $(seq 1 60); do kill -0 "$antigo" 2>/dev/null || break; sleep 1; done
  fi
  rm -f "$PID"
}

esperar_pronto() {
  local url="$1" saude
  for _ in $(seq 1 180); do
    saude="$(curl -fsS --max-time 3 "$url/saude" 2>/dev/null || true)"
    grep -Fq '"pronto":true' <<<"$saude" && return 0
    [[ -f "$PID" ]] && ! kill -0 "$(cat "$PID")" 2>/dev/null && { tail -20 "$LOG"; return 1; }
    sleep 3
  done
  echo "o RAG não ficou pronto" >&2; tail -20 "$LOG"; return 1
}

case "${1:-status}" in
  subir)
    ip="$(ip_tailscale)"; garantir_token; carregar_env
    parar_rag
    export PANDORA_RAG_TOKEN="$(cat "$ARQUIVO_TOKEN")" MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=true
    mkdir -p -m 700 "$PASTA"
    nohup services/rag/.venv/bin/pandora-rag servir --host "$ip" --porta "$PORTA" >"$LOG" 2>&1 &
    echo $! >"$PID"
    esperar_pronto "http://$ip:$PORTA"
    echo "RAG no ar em http://$ip:$PORTA (só pelo Tailscale, com token). Log: $LOG"
    ;;
  parar)
    parar_rag
    echo "RAG parado. Para voltar ao modo local: ./pandora reiniciar (ou o script que sobe o RAG em 127.0.0.1)."
    ;;
  token)
    garantir_token
    echo "PANDORA_RAG_URL=http://$(ip_tailscale):$PORTA"
    echo "PANDORA_RAG_TOKEN=$(cat "$ARQUIVO_TOKEN")"
    ;;
  status)
    ip="$(ip_tailscale)"
    echo "Tailscale: $ip"
    [[ -s "$ARQUIVO_TOKEN" ]] && echo "Token: configurado ($ARQUIVO_TOKEN)" || echo "Token: ainda não criado"
    curl -fsS --max-time 3 "http://$ip:$PORTA/saude" 2>/dev/null | cut -c1-120 || echo "RAG não responde em $ip:$PORTA"
    ;;
  *)
    sed -n '2,11p' "$0"; exit 2 ;;
esac
