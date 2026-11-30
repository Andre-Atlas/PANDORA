#!/bin/sh
# Validação completa da Entrega Multimodal (Entregável 05 · #73 e #74).
# Uso a partir da raiz do repositório:
#   sh docs/entregas/05-agentes-multimodais/executar_entrega.sh            # suíte offline (rápida)
#   sh docs/entregas/05-agentes-multimodais/executar_entrega.sh --ao-vivo  # avalia 20 docs + voz + extrato no Ollama
set -e

RAIZ=$(git rev-parse --show-toplevel)
RAG_DIR="$RAIZ/services/rag"

echo "============================================================"
echo "PANDORA · Entregável 05: Agentes Multimodais (#73 e #74)"
echo "============================================================"

echo "\n[1/3] Rodando suíte unificada de testes (workers/ingestion + services/rag)..."
(cd "$RAG_DIR" && uv run --extra dev pytest ../../workers/ingestion/tests tests/ -v)

echo "\n[2/3] Rodando verificação estática (ruff)..."
(cd "$RAG_DIR" && uv run --extra dev ruff check src/pandora_rag/agents/ src/pandora_rag/cli.py src/pandora_rag/config.py tests/test_agents_*.py ../../workers/ingestion/src/pandora_ingestion/mascara.py)

if [ "${1:-}" = "--ao-vivo" ]; then
  echo "\n[3/3] Executando avaliação multimodal AO VIVO (20 docs + voz PT-BR + extrato Estágio 2)..."
  (cd "$RAG_DIR" && uv run python -c "from pathlib import Path; from pandora_rag.agents.eval_multimodal import avaliar_suite_multimodal; r = avaliar_suite_multimodal(ao_vivo=True); print({k: v for k, v in r.items() if k != 'casos'})")
else
  echo "\n[3/3] Executando suíte multimodal offline (20 docs + voz PT-BR + extrato Estágio 2)..."
  (cd "$RAG_DIR" && uv run python -c "from pandora_rag.agents.eval_multimodal import avaliar_suite_multimodal; r = avaliar_suite_multimodal(ao_vivo=False); print({k: v for k, v in r.items() if k != 'casos'})")
fi

echo "\n============================================================"
echo "Entrega Multimodal validada! Arquivos principais:"
echo "  - Guia da entrega:    docs/entregas/05-agentes-multimodais/README.md"
echo "  - Diagrama Mermaid:   docs/entregas/05-agentes-multimodais/diagramas/arquitetura-multimodal.mmd"
echo "  - Evidência ao vivo:  docs/entregas/05-agentes-multimodais/demo/avaliacao_multimodal.json"
echo "  - Arquitetura & ADR:  docs/agentes/06-arquitetura-multimodal.md e docs/adr/0004-agentes-multimodais-perceiver-quarentena.md"
echo "============================================================"
