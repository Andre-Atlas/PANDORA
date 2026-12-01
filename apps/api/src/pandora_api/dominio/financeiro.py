"""Matemática financeira em Decimal (RNF03). Valores em centavos; taxas como fração (0,01 = 1%)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pandora_api.dominio.dinheiro import arredondar_centavos

UM = Decimal(1)
DOZE = Decimal(12)


def anual_para_mensal(anual: Decimal) -> Decimal:
    """Taxa efetiva mensal equivalente (juros compostos)."""
    return (UM + anual) ** (UM / DOZE) - UM


def mensal_para_anual(mensal: Decimal) -> Decimal:
    return (UM + mensal) ** 12 - UM


def juros_compostos(principal: int, taxa: Decimal, periodos: int) -> int:
    """Montante ao fim de `periodos`."""
    return arredondar_centavos(Decimal(principal) * (UM + taxa) ** periodos)


@dataclass(frozen=True)
class Prestacao:
    numero: int
    valor: int
    juros: int
    amortizacao: int
    saldo: int
    """Saldo devedor depois de paga."""


def parcela_price(principal: int, taxa_mensal: Decimal, parcelas: int) -> int:
    """Prestação fixa (Tabela Price), a mesma da Calculadora do Cidadão do BCB."""
    _conferir(principal, taxa_mensal, parcelas)
    if taxa_mensal == 0:
        return arredondar_centavos(Decimal(principal) / parcelas)
    return arredondar_centavos(Decimal(principal) * taxa_mensal / (UM - (UM + taxa_mensal) ** -parcelas))


def tabela_price(principal: int, taxa_mensal: Decimal, parcelas: int) -> list[Prestacao]:
    """A última prestação absorve os centavos do arredondamento, e o saldo fecha em zero."""
    fixa = parcela_price(principal, taxa_mensal, parcelas)
    linhas, saldo = [], principal
    for numero in range(1, parcelas + 1):
        juros = arredondar_centavos(Decimal(saldo) * taxa_mensal)
        amortizacao = saldo if numero == parcelas else min(saldo, fixa - juros)
        saldo -= amortizacao
        linhas.append(Prestacao(numero, amortizacao + juros, juros, amortizacao, saldo))
    return linhas


def tabela_sac(principal: int, taxa_mensal: Decimal, parcelas: int) -> list[Prestacao]:
    """Amortização constante: a prestação cai a cada mês."""
    _conferir(principal, taxa_mensal, parcelas)
    fixa = arredondar_centavos(Decimal(principal) / parcelas)
    linhas, saldo = [], principal
    for numero in range(1, parcelas + 1):
        juros = arredondar_centavos(Decimal(saldo) * taxa_mensal)
        amortizacao = saldo if numero == parcelas else min(saldo, fixa)
        saldo -= amortizacao
        linhas.append(Prestacao(numero, amortizacao + juros, juros, amortizacao, saldo))
    return linhas


def custo_efetivo_total(valor_liberado: int, pagamentos: Sequence[tuple[int, int]]) -> Decimal:
    """CET ao ano (Res. CMN 4.881/2020): a taxa que iguala o que a pessoa recebe ao que ela paga.

    `pagamentos` são pares (dias desde a liberação, valor). Impostos e tarifas entram porque
    `valor_liberado` é o dinheiro que de fato chegou. Resolve por bisseção.
    """
    if valor_liberado <= 0 or not pagamentos or any(dias <= 0 or valor < 0 for dias, valor in pagamentos):
        raise ValueError("o CET precisa de um valor liberado positivo e de pagamentos futuros")

    def sobra(taxa: Decimal) -> Decimal:
        return sum((Decimal(v) / (UM + taxa) ** (Decimal(d) / 365) for d, v in pagamentos), Decimal(0)) - valor_liberado

    baixo, alto = Decimal("-0.99"), UM
    while sobra(alto) > 0:
        alto *= 2
        if alto > Decimal(1_000_000):
            raise ValueError("pagamentos incompatíveis com o valor liberado")
    for _ in range(100):
        meio = (baixo + alto) / 2
        if sobra(meio) > 0:
            baixo = meio
        else:
            alto = meio
        if alto - baixo < Decimal("0.0000001"):
            break
    return ((baixo + alto) / 2).quantize(Decimal("0.000001"))


def excedente_do_rotativo(saldo: int, original: int) -> int:
    """Lei 14.690/2023: juros e encargos do rotativo não passam de 100% do valor original da dívida.

    Devolve quanto do saldo está acima do teto (0 se está dentro).
    """
    return max(0, saldo - 2 * original)


def _conferir(principal: int, taxa_mensal: Decimal, parcelas: int) -> None:
    if principal < 0 or taxa_mensal < 0 or parcelas < 1:
        raise ValueError("principal e taxa não podem ser negativos, e é preciso ao menos uma parcela")
