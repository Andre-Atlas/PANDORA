"""Texto de busca: sem acento, em maiúsculas e com espaços simples, para achar "padaria" em "PADARIA SÃO JOÃO"."""

from __future__ import annotations

import unicodedata

TAMANHO_MAXIMO_DA_BUSCA = 80


def normalizar_para_busca(texto: str | None) -> str | None:
    """None quando não sobra nada para procurar."""
    if not texto:
        return None
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    limpo = " ".join(sem_acento.upper().split())[:TAMANHO_MAXIMO_DA_BUSCA]
    return limpo or None
