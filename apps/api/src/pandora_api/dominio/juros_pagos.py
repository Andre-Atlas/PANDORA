"""Quanto do que já foi pago virou juros, num empréstimo de parcela igual todo mês (RF03)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.divida import Divida
from pandora_api.dominio.erros import DadosInsuficientes

FALTAM_DADOS = "Informe quanto você pegou emprestado e quanto paga por mês nesta dívida."


@dataclass(frozen=True)
class JurosPagos:
    meses: int
    parcela_centavos: int
    emprestado_centavos: int
    saldo_centavos: int
    pago_centavos: int
    abatido_centavos: int
    """Quanto a dívida diminuiu: o que foi emprestado menos o que ainda falta."""
    juros_centavos: int
    percentual_do_emprestado: Decimal
    entradas: tuple[Entrada, ...]


def juros_pagos(divida: Divida, meses: int) -> JurosPagos:
    parcela, emprestado = divida.parcela_mensal_centavos, divida.saldo_original_centavos
    if not parcela or not emprestado:
        raise DadosInsuficientes(FALTAM_DADOS)
    pago = parcela * meses
    abatido = max(0, emprestado - divida.saldo_centavos)
    juros = max(0, pago - abatido)
    percentual = (Decimal(juros * 100) / emprestado).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    entradas = (
        Entrada("Pego emprestado", reais(emprestado)),
        Entrada("Falta pagar hoje", reais(divida.saldo_centavos)),
        Entrada(f"Pago = {reais(parcela)} × {meses} {'mês' if meses == 1 else 'meses'}", reais(pago)),
        Entrada("Quanto a dívida diminuiu", reais(abatido)),
        Entrada("Juros = pago − quanto diminuiu", reais(juros)),
    )
    return JurosPagos(
        meses, parcela, emprestado, divida.saldo_centavos, pago, abatido, juros, percentual, entradas
    )
