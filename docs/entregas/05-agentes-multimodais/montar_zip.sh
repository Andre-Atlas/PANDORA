#!/bin/sh
# Monta uma pasta e um pacote .zip contendo SOMENTE os entregáveis multimodais (sem o resto do sistema).
# Uso, na raiz do repositório:
#   sh docs/entregas/05-agentes-multimodais/montar_zip.sh [SAIDA.zip]
set -e

RAIZ=$(git rev-parse --show-toplevel)
E="$RAIZ/docs/entregas/05-agentes-multimodais"
SAIDA=${1:-"$RAIZ/PANDORA-entrega-multimodal.zip"}
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

P="$T/PANDORA-entrega-multimodal"
mkdir -p \
  "$P/documentacao" \
  "$P/diagramas" \
  "$P/demo" \
  "$P/codigo_multimodal/agents" \
  "$P/codigo_multimodal/ingestion" \
  "$P/codigo_multimodal/tests"

# 1. Guia executivo, script de validação e diagramas da entrega multimodal
cp "$E/README.md" "$E/executar_entrega.sh" "$P/"
cp -R "$E/diagramas/." "$P/diagramas/"
cp -R "$E/demo/." "$P/demo/"

# 2. Documentação técnica e ADR específicos da arquitetura multimodal
cp "$RAIZ/docs/agentes/06-arquitetura-multimodal.md" "$P/documentacao/"
cp "$RAIZ/docs/adr/0004-agentes-multimodais-perceiver-quarentena.md" "$P/documentacao/"

# 3. Somente código-fonte e testes diretamente ligados aos agentes multimodais e à extensão de ingestão
cp \
  "$RAIZ/services/rag/src/pandora_rag/agents/artifact_store.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/codecs_financeiros.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/demo_multimodal.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/eval_multimodal.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/graph.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/ingestao_adapter.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/langgraph_tools.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/llm_provider.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/models.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/perceiver.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/specialists.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/tools.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/voz.py" \
  "$RAIZ/services/rag/src/pandora_rag/agents/__init__.py" \
  "$P/codigo_multimodal/agents/"

cp \
  "$RAIZ/workers/ingestion/src/pandora_ingestion/mascara.py" \
  "$RAIZ/workers/ingestion/src/pandora_ingestion/esquema.py" \
  "$RAIZ/workers/ingestion/src/pandora_ingestion/pdf.py" \
  "$RAIZ/workers/ingestion/src/pandora_ingestion/importador.py" \
  "$P/codigo_multimodal/ingestion/"

cp \
  "$RAIZ/services/rag/tests/test_agents_multimodal_codecs.py" \
  "$RAIZ/services/rag/tests/test_agents_voz_perceiver.py" \
  "$RAIZ/services/rag/tests/test_agents_multimodal_graph.py" \
  "$P/codigo_multimodal/tests/"

rm -f "$SAIDA"
(cd "$T" && zip -rq "$SAIDA" PANDORA-entrega-multimodal -x '*.DS_Store')
echo "$SAIDA"
unzip -l "$SAIDA" | tail -1
