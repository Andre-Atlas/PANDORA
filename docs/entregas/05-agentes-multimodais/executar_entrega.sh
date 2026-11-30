#!/bin/sh
# Validação completa da Entrega Multimodal (Entregável 05 · #73 e #74).
# Uso a partir da raiz do repositório:
#   sh docs/entregas/05-agentes-multimodais/executar_entrega.sh            # suíte 100% real (Ollama + Whisper + Luciana)
#   sh docs/entregas/05-agentes-multimodais/executar_entrega.sh --rapido   # apenas pytest dos codecs e agentes reais
set -e

RAIZ=$(git rev-parse --show-toplevel)
RAG_DIR="$RAIZ/services/rag"

echo "============================================================"
echo "PANDORA · Entregável 05: Agentes Multimodais (#73 e #74)"
echo "============================================================"

echo "\n[1/3] Rodando suíte completa (workers/ingestion + services/rag, incluindo testes multimodais 100% reais)..."
(cd "$RAG_DIR" && uv run --extra dev pytest ../../workers/ingestion/tests tests/ -v)

echo "\n[2/3] Rodando verificação estática (ruff)..."
(cd "$RAG_DIR" && uv run --extra dev ruff check src/pandora_rag/agents/ src/pandora_rag/cli.py src/pandora_rag/config.py tests/test_agents_*.py ../../workers/ingestion/src/pandora_ingestion/mascara.py)

if [ "${1:-}" != "--rapido" ]; then
  echo "\n[3/3] Executando demonstração multimodal ao vivo (4 jornadas: Texto, PDF, Imagem, Áudio PT-BR)..."
  TMP_OUT=$(mktemp -d)
  trap 'rm -rf "$TMP_OUT"' EXIT
  (cd "$RAG_DIR" && uv run pandora-rag demo-multimodal --saida-dir "$TMP_OUT")
fi

echo "\n============================================================"
echo "Entrega Multimodal validada! Arquivos principais:"
echo "  - Guia da entrega:    docs/entregas/05-agentes-multimodais/README.md"
echo "  - Diagrama Mermaid:   docs/entregas/05-agentes-multimodais/diagramas/arquitetura-multimodal.mmd"
echo "  - Demo + arquivos:    docs/entregas/05-agentes-multimodais/demo/"
echo "  - Arquitetura & ADR:  docs/agentes/06-arquitetura-multimodal.md e docs/adr/0004-agentes-multimodais-perceiver-quarentena.md"
echo "============================================================"
