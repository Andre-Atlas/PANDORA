"""Dinheiro em centavos inteiros e taxas em Decimal (RNF03)."""

from __future__ import annotations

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
