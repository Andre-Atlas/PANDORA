"""Reserva de emergência (RF14): degraus e simulação com as séries do Banco Central.

Conteúdo educativo sobre classes gerais. Nada aqui é recomendação de investimento (Res. CVM 19 e 20).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.divida import Serie
from pandora_api.dominio.financeiro import anual_para_mensal

SERIE_SELIC = "432"
SERIE_CDI = "12"
SERIE_IPCA = "433"
DIAS_UTEIS_NO_MES = 21
CEM = Decimal(100)
POUPANCA_COM_SELIC_ALTA = Decimal("0.005")
"""Lei 12.703/2012: 0,5% ao mês (mais TR) quando a Selic passa de 8,5% a.a.; senão, 70% da Selic."""

AVISO_EDUCATIVO = "Conteúdo educativo sobre classes gerais. Não é recomendação de investimento."

DEGRAUS = (("15 dias", Decimal("0.5")), ("1 mês", Decimal(1)), ("3 meses", Decimal(3)), ("6 meses", Decimal(6)))


@dataclass(frozen=True)
class Degrau:
    prazo: str
    valor_centavos: int
    nivel: Decimal
    """Quanto já está cheio, de 0 a 1."""
    meses_para_completar: int | None
    """Com o aporte informado, sem contar rendimento."""


DIAS_NO_MES = 30


def dias_protegidos(essencial_centavos: int, guardado_centavos: int) -> int:
    """Quantos dias de gastos essenciais o guardado cobre ("dias de tranquilidade")."""
    return guardado_centavos * DIAS_NO_MES // essencial_centavos if essencial_centavos > 0 else 0


def degraus(essencial_centavos: int, guardado_centavos: int, aporte_mensal_centavos: int | None = None):
    resultado = []
    for prazo, meses in DEGRAUS:
        valor = arredondar_centavos(essencial_centavos * meses)
        nivel = Decimal(1) if valor <= guardado_centavos else Decimal(guardado_centavos) / valor
        falta = max(0, valor - guardado_centavos)
        para_completar = 0 if not falta else None
        if falta and aporte_mensal_centavos:
            para_completar = -(-falta // aporte_mensal_centavos)
        resultado.append(Degrau(prazo, valor, nivel.quantize(Decimal("0.0001")), para_completar))
    return tuple(resultado)


class Classe(StrEnum):
    TITULO_SELIC = "titulo_selic"
    RENDA_FIXA_CDI = "renda_fixa_cdi"
    POUPANCA = "poupanca"


NOMES = {
    Classe.TITULO_SELIC: ("Títulos públicos atrelados à Selic", "Garantia do Tesouro Nacional"),
    Classe.RENDA_FIXA_CDI: ("Renda fixa a 100% do CDI", "Cobertura do FGC até R$ 250 mil por instituição"),
    Classe.POUPANCA: ("Poupança", "Cobertura do FGC até R$ 250 mil por instituição"),
}


@dataclass(frozen=True)
class SimulacaoDeClasse:
    classe: Classe
    nome: str
    garantia: str
    taxa_mensal_percentual: Decimal
    bruto_centavos: int
    imposto_centavos: int
    liquido_centavos: int
    poder_de_compra_centavos: int | None
    """O líquido em reais de hoje, descontada a inflação dos últimos 12 meses."""


@dataclass(frozen=True)
class SimulacaoDeReserva:
    meses: int
    aportado_centavos: int
    classes: tuple[SimulacaoDeClasse, ...]
    inflacao_anual_percentual: Decimal | None
    avisos: tuple[str, ...]
    entradas: tuple[Entrada, ...]


def aliquota_de_ir(dias: int) -> Decimal:
    """Tabela regressiva da renda fixa (Lei 11.033/2004)."""
    if dias <= 180:
        return Decimal("0.225")
    if dias <= 360:
        return Decimal("0.20")
    if dias <= 720:
        return Decimal("0.175")
    return Decimal("0.15")


def inflacao_acumulada(ipca_mensal: Sequence[Serie]) -> Decimal | None:
    """Fração acumulada dos 12 últimos meses publicados."""
    if len(ipca_mensal) < 12:
        return None
    acumulado = Decimal(1)
    for ponto in sorted(ipca_mensal, key=lambda s: s.data)[-12:]:
        acumulado *= 1 + ponto.valor / CEM
    return acumulado - 1


def simular_reserva(
    aporte_mensal: int,
    meses: int,
    valor_inicial: int,
    selic: Serie | None,
    cdi: Serie | None,
    ipca: Sequence[Serie],
) -> SimulacaoDeReserva:
    """Cada aporte rende do mês em que entra até o fim, com o imposto da própria idade."""
    aportado = valor_inicial + aporte_mensal * meses
    taxas: dict[Classe, Decimal] = {}
    entradas = [
        Entrada("Valor inicial", reais(valor_inicial)),
        Entrada("Aporte no fim de cada mês", reais(aporte_mensal)),
        Entrada("Prazo", f"{meses} meses"),
    ]
    avisos = [AVISO_EDUCATIVO, "As taxas de hoje foram mantidas no prazo todo. Elas mudam ao longo do tempo."]
    if selic:
        taxas[Classe.TITULO_SELIC] = anual_para_mensal(selic.valor / CEM)
        alta = selic.valor > Decimal("8.5")
        taxas[Classe.POUPANCA] = (
            POUPANCA_COM_SELIC_ALTA if alta else anual_para_mensal(selic.valor * Decimal("0.7") / CEM)
        )
        entradas.append(Entrada(f"Selic meta, SGS {selic.codigo} ({selic.data:%d/%m/%Y})", taxa(selic.valor)))
    if cdi:
        taxas[Classe.RENDA_FIXA_CDI] = (1 + cdi.valor / CEM) ** DIAS_UTEIS_NO_MES - 1
        entradas.append(
            Entrada(f"CDI, SGS {cdi.codigo} ({cdi.data:%d/%m/%Y})", f"{cdi.valor:f}% a.d.".replace(".", ","))
        )
    if not selic or not cdi:
        avisos.append("Parte das séries do Banco Central está indisponível agora: nem todas as classes aparecem.")

    inflacao = inflacao_acumulada(ipca)
    if inflacao is not None:
        entradas.append(Entrada(f"IPCA em 12 meses, SGS {SERIE_IPCA}", taxa(inflacao * CEM)))

    classes = []
    for classe in Classe:
        if classe not in taxas:
            continue
        mensal = taxas[classe]
        lotes = [(valor_inicial, meses)] + [(aporte_mensal, meses - k) for k in range(1, meses + 1)]
        bruto = imposto = 0
        for valor, idade in lotes:
            final = arredondar_centavos(Decimal(valor) * (1 + mensal) ** idade)
            bruto += final
            if classe != Classe.POUPANCA:  # poupança é isenta de IR
                imposto += arredondar_centavos((final - valor) * aliquota_de_ir(idade * 30))
        liquido = bruto - imposto
        poder = None
        if inflacao is not None:
            poder = arredondar_centavos(Decimal(liquido) / (1 + inflacao) ** (Decimal(meses) / 12))
        nome, garantia = NOMES[classe]
        classes.append(
            SimulacaoDeClasse(
                classe, nome, garantia, (mensal * CEM).quantize(Decimal("0.0001")), bruto, imposto, liquido, poder
            )
        )
    avisos.append(
        "Simplificações: sem IOF (resgate antes de 30 dias), sem taxa de custódia ou de administração e sem TR."
    )
    return SimulacaoDeReserva(
        meses,
        aportado,
        tuple(classes),
        None if inflacao is None else (inflacao * CEM).quantize(Decimal("0.01")),
        tuple(avisos),
        tuple(entradas),
    )
