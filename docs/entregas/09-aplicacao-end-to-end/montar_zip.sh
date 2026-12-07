#!/bin/sh
# Monta o pacote da entrega 9 para a pasta da equipe no Teams (canal 4_Second Challenge):
# a aplicação inteira no commit atual (o que está versionado, sem segredos nem modelos) e,
# na raiz do pacote, o README desta entrega com a demonstração.
# Uso, na raiz do repositório:
#   sh docs/entregas/09-aplicacao-end-to-end/montar_zip.sh [SAIDA.zip]
set -e

RAIZ=$(git rev-parse --show-toplevel)
E="$RAIZ/docs/entregas/09-aplicacao-end-to-end"
SAIDA=${1:-"$RAIZ/PANDORA-entrega-9-end-to-end.zip"}
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

P="$T/PANDORA-entrega-9-end-to-end"
mkdir -p "$P"

# 1. A aplicação: só o que está no git (o .env, o .homolog e os modelos ficam de fora).
git -C "$RAIZ" archive --format=tar --prefix=aplicacao/ HEAD | tar -x -C "$P"

# 2. A entrega na raiz do pacote, com os links apontando para dentro de aplicacao/.
sed 's#\](\.\./\.\./\.\./#](aplicacao/#g; s#\](\.\./\.\./#](aplicacao/docs/#g; s#\](\.\./#](aplicacao/docs/entregas/#g; s#\](demo/#](aplicacao/docs/entregas/09-aplicacao-end-to-end/demo/#g' \
  "$E/README.md" > "$P/LEIA-ME.md"

rm -f "$SAIDA"
(cd "$T" && zip -qr "$SAIDA" "PANDORA-entrega-9-end-to-end")
echo "Pacote: $SAIDA ($(du -h "$SAIDA" | cut -f1))"
