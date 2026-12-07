#!/bin/sh
# Monta o pacote da entrega 9 para a pasta da equipe no Teams (canal 4_Second Challenge), só com
# o que o enunciado pede:
#   - Componentes: o código que sobe a aplicação (interface, API, RAG, banco vetorial, LLM,
#     agentes multimodais, monitoramento, tratamento de erros) e o que ele lê para rodar;
#   - Documentação técnica: README.md na raiz (arquitetura, stack, execução e deploy);
#   - Demonstração: a jornada ponta a ponta, os logs correlacionados e as telas.
# Tudo sai do commit atual (o que está versionado, sem .env nem modelos). Gera a pasta e o .zip.
# Uso, na raiz do repositório:
#   sh docs/entregas/09-aplicacao-end-to-end/montar_zip.sh [SAIDA.zip]
set -e

RAIZ=$(git rev-parse --show-toplevel)
E="$RAIZ/docs/entregas/09-aplicacao-end-to-end"
SAIDA=${1:-"$RAIZ/PANDORA-entrega-9-end-to-end.zip"}
NOME=$(basename "$SAIDA" .zip)
PASTA="$(dirname "$SAIDA")/$NOME"

ESSENCIAL="
  pandora scripts/homolog.sh docker-compose.yml docker .dockerignore .env.example
  package.json package-lock.json
  apps services workers frontend/design-system
  evals/__init__.py evals/golden evals/metrics docs/evidencias/datasets
  docs/entregas/09-aplicacao-end-to-end/demo
  docs/entregas/05-agentes-multimodais/demo/arquivos_exemplo
"
# evals/golden e docs/evidencias/datasets são lidos pelo RAG em execução; arquivos_exemplo são o
# boleto e o áudio da demonstração. Fica de fora o teste que confere a documentação do repositório.
FORA="services/rag/tests/test_arquitetura_docs.py"

rm -rf "$PASTA" "$SAIDA"
mkdir -p "$PASTA"

# shellcheck disable=SC2086
git -C "$RAIZ" archive --format=tar --prefix=aplicacao/ HEAD -- $ESSENCIAL | tar -x -C "$PASTA"
for f in $FORA; do rm -f "$PASTA/aplicacao/$f"; done

# README: o README da entrega, com os links apontando para dentro de aplicacao/. Links para o que
# não veio no pacote (outras entregas, ADRs) viram texto simples.
sed 's#\](\.\./\.\./\.\./#](aplicacao/#g; s#\](\.\./\.\./#](aplicacao/docs/#g; s#\](\.\./#](aplicacao/docs/entregas/#g; s#\](demo/#](aplicacao/docs/entregas/09-aplicacao-end-to-end/demo/#g; s#646 testes#643 testes (sem o que confere a documentação do repositório)#' \
  "$E/README.md" > "$PASTA/README.md"
python3 - "$PASTA" <<'PY'
import re, sys
from pathlib import Path
pasta = Path(sys.argv[1]); leia = pasta / "README.md"
def trocar(m):
    texto, alvo = m.group(1), m.group(2)
    if alvo.startswith(("http", "#")) or (pasta / alvo.split("#")[0]).exists():
        return m.group(0)
    return texto
leia.write_text(re.sub(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)", trocar, leia.read_text(encoding="utf-8")), encoding="utf-8")
PY

(cd "$(dirname "$PASTA")" && zip -qr "$SAIDA" "$NOME")
echo "Pasta:  $PASTA ($(find "$PASTA" -type f | wc -l | tr -d ' ') arquivos, $(du -sh "$PASTA" | cut -f1))"
echo "Pacote: $SAIDA ($(du -h "$SAIDA" | cut -f1))"
