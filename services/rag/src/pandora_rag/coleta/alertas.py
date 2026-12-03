"""Alertas compartilhados de frescor da coleta: falha repetida e variação de layout/tamanho."""
from __future__ import annotations

import logging

LIMITE_VARIACAO_TAMANHO = 0.50  # alerta quando o tamanho variar mais de 50%


def registrar_falha(anterior: dict, alvo_id: str, logger: logging.Logger, *, erro: str) -> int:
    """Incrementa falhas consecutivas e emite alerta a partir da 2ª falha seguida."""
    falhas = (anterior.get("falhas_consecutivas") or 0) + 1
    if falhas >= 2:
        logger.warning("alerta: %s falhou %d execuções seguidas (%s)", alvo_id, falhas, erro)
    return falhas


def verificar_mudanca_tamanho(
    tamanho_atual: int,
    anterior: dict,
    alvo_id: str,
    logger: logging.Logger,
    *,
    texto_igual: bool = False,
) -> str | None:
    """Alerta quando o tamanho em bytes varia além de LIMITE_VARIACAO_TAMANHO."""
    bytes_antes = anterior.get("bytes")
    if not bytes_antes or bytes_antes <= 0:
        return None
    variacao = abs(tamanho_atual - bytes_antes) / bytes_antes
    if variacao <= LIMITE_VARIACAO_TAMANHO:
        return None
    tipo = "layout/tamanho" if texto_igual else "tamanho"
    alerta = f"{tipo} variou {variacao * 100:.0f}% ({bytes_antes} -> {tamanho_atual} bytes)"
    logger.warning("alerta em %s: %s", alvo_id, alerta)
    return alerta
