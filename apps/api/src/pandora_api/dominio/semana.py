"""Em que dia da semana o dinheiro sai: usado nas apostas (RF04) e nas compras à noite (RF11)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class DiaDaSemana:
    dia: int
    """0 = segunda … 6 = domingo."""
    quantidade: int
    valor_centavos: int
    percentual: Decimal
    """Parte do total."""


def por_dia_da_semana(saidas: Iterable[tuple[date, int]]) -> tuple[DiaDaSemana, ...]:
    """Recebe (dia, valor positivo). Só os dias com saída, do maior valor para o menor."""
    somas: dict[int, list[int]] = {}
    for dia, valor in saidas:
        atual = somas.setdefault(dia.weekday(), [0, 0])
        atual[0] += 1
        atual[1] += valor
    total = sum(valor for _, valor in somas.values())
    return tuple(
        DiaDaSemana(
            dia, quantidade, valor, (Decimal(valor * 100) / total).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        )
        for dia, (quantidade, valor) in sorted(somas.items(), key=lambda item: (-item[1][1], item[0]))
    )
