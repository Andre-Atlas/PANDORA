#!/bin/sh
# Monta o pacote da entrega 9 para a pasta da equipe no Teams (canal 4_Second Challenge):
# só o essencial para subir, testar e avaliar a aplicação no commit atual (o que está versionado,
# sem segredos nem modelos) e, na raiz do pacote, o README desta entrega com a demonstração.
# Gera a pasta e o .zip lado a lado.
# Uso, na raiz do repositório:
#   sh docs/entregas/09-aplicacao-end-to-end/montar_zip.sh [SAIDA.zip]
set -e

RAIZ=$(git rev-parse --show-toplevel)
E="$RAIZ/docs/entregas/09-aplicacao-end-to-end"
SAIDA=${1:-"$RAIZ/PANDORA-entrega-9-end-to-end.zip"}
NOME=$(basename "$SAIDA" .zip)
PASTA="$(dirname "$SAIDA")/$NOME"

# O que entra: o código que roda, o que ele lê em tempo de execução e nos testes, e as entregas.
ESSENCIAL="
  README.md pandora scripts/homolog.sh docker-compose.yml docker .dockerignore .env.example .gitignore
  package.json package-lock.json .github/workflows/ci.yml
  apps services workers frontend/design-system
  evals/__init__.py evals/golden evals/metrics
  docs/entregas docs/adr docs/arquitetura-geral.md docs/rag docs/personas docs/evidencias/datasets
  docs/01-problema-e-essential-question.md docs/agentes/README.md docs/escopo/README.md
  docs/escopo/04-requisitos-4-graus.md docs/escopo/PANDORA-Documento-de-Escopo-CBL.pdf
  docs/evidencias/README.md docs/evidencias/noticias/README.md docs/evidencias/artigos/README.md
  evals/runs/2026-11-05-4a-hibrido-rerank-bge evals/abstencao_sinais.py evals/test_log.md
  evals/homologacao/resultado_previsao.json training/embeddings/treinar.py training/abstencao/limiar.json
  scripts/sincronizar_docs.py
"
# A segunda parte da lista são os destinos dos links do README, da arquitetura e do ADR-0003,
# que os testes do RAG (test_arquitetura_docs.py) conferem.

rm -rf "$PASTA" "$SAIDA"
mkdir -p "$PASTA"

# 1. A aplicação: só o que está no git (o .env, o .homolog e os modelos ficam de fora).
# shellcheck disable=SC2086
git -C "$RAIZ" archive --format=tar --prefix=aplicacao/ HEAD -- $ESSENCIAL | tar -x -C "$PASTA"

# 2. A entrega na raiz do pacote, com os links apontando para dentro de aplicacao/.
sed 's#\](\.\./\.\./\.\./#](aplicacao/#g; s#\](\.\./\.\./#](aplicacao/docs/#g; s#\](\.\./#](aplicacao/docs/entregas/#g; s#\](demo/#](aplicacao/docs/entregas/09-aplicacao-end-to-end/demo/#g' \
  "$E/README.md" > "$PASTA/LEIA-ME.md"

(cd "$(dirname "$PASTA")" && zip -qr "$SAIDA" "$NOME")
echo "Pasta:  $PASTA ($(find "$PASTA" -type f | wc -l | tr -d ' ') arquivos, $(du -sh "$PASTA" | cut -f1))"
echo "Pacote: $SAIDA ($(du -h "$SAIDA" | cut -f1))"
