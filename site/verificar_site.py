"""Valida higiene de segurança e cobertura de páginas do build estático em `site/_site/`."""

from __future__ import annotations

import sys
from pathlib import Path

SITE_SAIDA = Path(__file__).resolve().parent / "_site"

EXTENSOES_PROIBIDAS = {
    ".csv",
    ".mp4",
    ".mov",
    ".webm",
    ".avi",
    ".mkv",
    ".wav",
    ".mp3",
    ".ogg",
    ".env",
    ".key",
    ".pem",
    ".db",
    ".sqlite",
    ".joblib",
    ".pkl",
    ".zip",
    ".tar",
}

PAGINAS_OBRIGATORIAS = [
    "index.html",
    "01-problema-e-essential-question/index.html",
    "arquitetura-geral/index.html",
    "rag/index.html",
    "ml/index.html",
    "agentes/index.html",
    "entregas/index.html",
    "entregas/09-aplicacao-end-to-end/index.html",
    "personas/index.html",
    "evidencias/index.html",
    "hospedagem-gratuita/index.html",
    "adr/index.html",
    "apresentacao/index.html",
]


def main() -> int:
    if not SITE_SAIDA.is_dir():
        print(f"ERRO: pasta de saída ausente: {SITE_SAIDA}", file=sys.stderr)
        return 1

    for rel in PAGINAS_OBRIGATORIAS:
        alvo = SITE_SAIDA / rel
        if not alvo.is_file() or alvo.stat().st_size == 0:
            print(f"ERRO: página obrigatória ausente ou vazia: {rel}", file=sys.stderr)
            return 1

    if (SITE_SAIDA / "atlas").exists() or (SITE_SAIDA / "branch-docs").exists():
        print("ERRO: pasta ou página interna (`atlas/` ou `branch-docs`) não deve ser publicada.", file=sys.stderr)
        return 1

    for item in SITE_SAIDA.rglob("*"):
        if not item.is_file():
            continue
        nome = item.name.lower()
        if nome.startswith(".env") or item.suffix.lower() in EXTENSOES_PROIBIDAS:
            print(f"ERRO: arquivo proibido encontrado na saída: {item}", file=sys.stderr)
            return 1

    print(f"Verificação OK: {len(PAGINAS_OBRIGATORIAS)} páginas-chave validadas, zero arquivos proibidos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
