#!/bin/sh
# Monta o pacote .zip autocontido do Entregável 05 (Agentes Multimodais).
# Uso, na raiz do repositório:
#   sh docs/entregas/05-agentes-multimodais/montar_zip.sh [SAIDA.zip]
set -e

RAIZ=$(git rev-parse --show-toplevel)
E="$RAIZ/docs/entregas/05-agentes-multimodais"
SAIDA=${1:-"$RAIZ/PANDORA-entregavel-05-agentes-multimodais.zip"}
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

P="$T/PANDORA-entregavel-05-agentes-multimodais"
mkdir -p "$P/entregavel" "$P/documentacao/agentes" "$P/documentacao/adr" "$P/codigo/services" "$P/codigo/workers" "$P/codigo/docs/evidencias/datasets"

cp "$E/README.md" "$E/executar_entrega.sh" "$E/montar_zip.sh" "$P/entregavel/"
cp -R "$E/diagramas" "$E/demo" "$P/entregavel/"

cp "$RAIZ"/docs/agentes/06-arquitetura-multimodal.md "$RAIZ"/docs/agentes/README.md "$P/documentacao/agentes/"
cp -R "$RAIZ/docs/agentes/runs" "$P/documentacao/agentes/"
cp "$RAIZ/docs/adr/0004-agentes-multimodais-perceiver-quarentena.md" "$RAIZ/docs/adr/README.md" "$P/documentacao/adr/"
cp "$RAIZ/docs/arquitetura-geral.md" "$P/documentacao/"
cp "$RAIZ/README.md" "$P/"

rsync -a --exclude data --exclude checkpoints --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .env \
  "$RAIZ/services/rag" "$P/codigo/services/"
rsync -a --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .env \
  "$RAIZ/workers/ingestion" "$P/codigo/workers/"
cp "$RAIZ/docs/evidencias/datasets/amostra_transacoes_sinteticas_personas.csv" \
  "$P/codigo/docs/evidencias/datasets/"

rm -f "$SAIDA"
(cd "$T" && zip -rq "$SAIDA" PANDORA-entregavel-05-agentes-multimodais -x '*.DS_Store')
echo "$SAIDA"
unzip -l "$SAIDA" | tail -1
