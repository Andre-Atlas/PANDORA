"""Dinheiro em centavos inteiros e taxas em Decimal (RNF03)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal


def arredondar_centavos(valor: Decimal) -> int:
    """Um valor já em centavos, com fração, vira centavo inteiro (meio para cima, como nos bancos)."""
    return int(valor.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def reais(centavos: int) -> str:
    sinal = "-" if centavos < 0 else ""
    inteiro, resto = divmod(abs(centavos), 100)
    return f"{sinal}R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def taxa(percentual: Decimal, periodo: str = "a.a.") -> str:
    texto = f"{percentual.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):f}".replace(".", ",")
    return f"{texto}% {periodo}"


def ratear(valor: int, pesos: Sequence[int]) -> list[int]:
    """Divide `valor` na proporção dos pesos, sem sobrar nem faltar centavo (maiores restos)."""
    total = sum(pesos)
    if total <= 0:
        return [0] * len(pesos)
    partes = [valor * p // total for p in pesos]
    restos = sorted(range(len(pesos)), key=lambda i: (-(valor * pesos[i] % total), i))
    for i in restos[: valor - sum(partes)]:
        partes[i] += 1
    return partes
