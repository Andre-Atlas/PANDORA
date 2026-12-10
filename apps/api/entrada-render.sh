#!/bin/sh
# Sobe o Tailscale em userspace (se TS_AUTHKEY existir) e depois a API. O RAG é alcançado por um proxy SOCKS5 local.
set -eu
if [ -n "${TS_AUTHKEY:-}" ]; then
  tailscaled --tun=userspace-networking --socks5-server=localhost:1055 --state=mem: --socket=/tmp/tailscaled.sock >/tmp/tailscaled.log 2>&1 &
  for _ in $(seq 1 20); do [ -S /tmp/tailscaled.sock ] && break; sleep 1; done
  # Se o Tailscale não entrar (chave vencida, rede fora), a API sobe mesmo assim: só a Elpis fica indisponível.
  if timeout 60 tailscale --socket=/tmp/tailscaled.sock up --authkey="$TS_AUTHKEY" --hostname="${TS_HOSTNAME:-pandora-api}" --accept-dns=false; then
    export PANDORA_RAG_PROXY="socks5h://127.0.0.1:1055"
  else
    echo "aviso: Tailscale não conectou; a API sobe sem a Elpis" >&2
  fi
fi
exec .venv/bin/uvicorn pandora_api.principal:app --host 0.0.0.0 --port "${PORT:-10000}"
