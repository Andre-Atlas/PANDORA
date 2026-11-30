#!/usr/bin/env python3
"""Regenera a branch `docs` (só documentação) a partir de outra referência do repositório.

Uso: python3 scripts/sincronizar_docs.py [--origem develop] [--base origin/docs]

Cria um commit na branch local `docs`, sem tocar na árvore de trabalho. Não faz push.
Links para arquivos que ficam de fora (código, execuções, demonstrações) passam a apontar
para o GitHub, na branch de origem.
"""
from __future__ import annotations

import argparse
import os
import posixpath
import re
import subprocess
import tempfile
from urllib.parse import unquote

REPO_URL = "https://github.com/Andre-Atlas/PANDORA"
LEIAME_RAIZ = "docs/branch-docs.md"  # vira o README.md da branch docs

MODULOS = {
    "apps/api/README.md": "docs/modulos/api.md",
    "apps/web/README.md": "docs/modulos/web.md",
    "workers/ingestion/README.md": "docs/modulos/ingestao.md",
    "services/ml/README.md": "docs/modulos/modelos.md",
    "services/ml/sintetico/README.md": "docs/modulos/dados-sinteticos.md",
    "frontend/design-system/README.md": "docs/design-system/README.md",
    "frontend/design-system/src/README.md": "docs/design-system/componentes.md",
}
TELAS = "frontend/design-system/assets/Telas/"
FORA = ("docs/atlas/",)
PASTAS_FORA = ("/demo/", "/runs/")


def destino(caminho: str) -> str | None:
    """Caminho do arquivo na branch docs, ou None se ele não é documentação."""
    if caminho == LEIAME_RAIZ:
        return "README.md"
    if caminho in MODULOS:
        return MODULOS[caminho]
    if caminho.startswith(TELAS):
        return "docs/design-system/telas/" + caminho[len(TELAS):]
    if not caminho.startswith("docs/") or caminho.startswith(FORA) or any(p in caminho for p in PASTAS_FORA):
        return None
    if caminho.endswith((".md", ".mmd")):
        return caminho
    if "/diagramas/" in caminho and caminho.endswith((".png", ".svg")):
        return caminho
    if caminho.startswith("docs/escopo/") and caminho.endswith(".pdf"):
        return caminho
    return None


def git(*args: str, entrada: bytes | None = None, env: dict | None = None) -> bytes:
    return subprocess.run(["git", *args], input=entrada, env=env, check=True, capture_output=True).stdout


def reescrever(texto: str, origem: str, novo: str, mapa: dict[str, str], arquivos: set[str], ramo: str) -> str:
    pastas = {posixpath.dirname(a) for a in arquivos}
    pastas |= {p.rsplit("/", i)[0] for p in pastas for i in range(1, p.count("/") + 1)}

    def trocar(alvo: str, imagem: bool) -> str:
        if re.match(r"^([a-z][a-z0-9+.-]*:|#|//)", alvo, re.I):
            return alvo
        base, _, ancora = alvo.partition("#")
        ancora = "#" + ancora if ancora else ""
        real = posixpath.normpath(posixpath.join(posixpath.dirname(origem), unquote(base)))
        if real in mapa:
            rel = posixpath.relpath(mapa[real], posixpath.dirname(novo) or ".")
            return rel.replace(" ", "%20") + ancora
        dentro = [mapa[a] for a in mapa if a.startswith(real + "/")]
        if dentro:
            leiame = mapa.get(real + "/README.md")
            alvo_pasta = leiame or posixpath.commonpath(dentro) if len(dentro) > 1 else leiame or dentro[0]
            return posixpath.relpath(alvo_pasta, posixpath.dirname(novo) or ".").replace(" ", "%20") + ancora
        if real in arquivos:
            return f"{REPO_URL}/{'raw' if imagem else 'blob'}/{ramo}/{real}{ancora}"
        if real in pastas:
            return f"{REPO_URL}/tree/{ramo}/{real}{ancora}"
        return alvo  # link já quebrado na origem: mantém como está

    texto = re.sub(r"(!?)(\[(?:[^\[\]]|\[[^\]]*\])*\]\()([^)\s]+)",
                   lambda m: m[1] + m[2] + trocar(m[3], bool(m[1])), texto)
    return re.sub(r'\b(src|href)="([^"]+)"', lambda m: f'{m[1]}="{trocar(m[2], m[1] == "src")}"', texto)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--origem", default="develop")
    p.add_argument("--base", default="origin/docs")
    a = p.parse_args()

    entradas = git("ls-tree", "-r", "-z", a.origem).split(b"\0")
    blobs = {}
    for entrada in filter(None, entradas):
        meta, caminho = entrada.split(b"\t", 1)
        modo, _, sha = meta.split()
        blobs[caminho.decode()] = (modo.decode(), sha.decode())
    mapa = {c: d for c in blobs if (d := destino(c))}
    if LEIAME_RAIZ not in mapa:
        raise SystemExit(f"{LEIAME_RAIZ} não existe em {a.origem}")

    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "indice")}
        for caminho, novo in sorted(mapa.items()):
            modo, sha = blobs[caminho]
            if caminho.endswith(".md"):
                texto = git("cat-file", "blob", sha).decode()
                texto = reescrever(texto, caminho, novo, mapa, set(blobs), a.origem)
                sha = git("hash-object", "-w", "--stdin", entrada=texto.encode()).decode().strip()
            git("update-index", "--add", "--cacheinfo", f"{modo},{sha},{novo}", env=env)
        arvore = git("write-tree", env=env).decode().strip()

    pai = git("rev-parse", a.base).decode().strip()
    if git("rev-parse", f"{pai}^{{tree}}").decode().strip() == arvore:
        print("branch docs já está em dia")
        git("update-ref", "refs/heads/docs", pai)
        return
    resumo = git("rev-parse", "--short", a.origem).decode().strip()
    msg = f"docs: sincroniza arquitetura e documentação a partir de {a.origem} ({resumo})"
    commit = git("commit-tree", arvore, "-p", pai, "-m", msg).decode().strip()
    git("update-ref", "refs/heads/docs", commit)
    print(f"docs -> {commit[:9]} ({len(mapa)} arquivos). Publique com: git push origin docs")


if __name__ == "__main__":
    main()
