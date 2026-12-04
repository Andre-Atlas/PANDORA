"""Score de saúde financeira de 0 a 100, explicado componente por componente (RF10).

Só entra o que existe: componente sem dado fica de fora, os pesos são redistribuídos e a pessoa é
avisada do que falta. Nada é presumido.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from pandora_api.dominio.apostas import ResumoDeApostas
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.divida import DividaAnalisada
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.perfil import Perfil

DIAS_SEM_APOSTAS_PARA_NOTA_MAXIMA = 90
DIAS_DE_EXTRATO_PARA_CONTAR_SEM_APOSTAS = 30
"""Extrato sem nenhuma aposta só vale nota quando cobre pelo menos este período."""
MESES_DE_RESERVA = 6


class Componente(StrEnum):
    COMPROMETIMENTO_RENDA = "comprometimento_renda"
    CUSTO_MEDIO_DIVIDA = "custo_medio_divida"
    RESERVA = "reserva"
    DIAS_SEM_APOSTAS = "dias_sem_apostas"


PESOS = {
    Componente.COMPROMETIMENTO_RENDA: Decimal("0.35"),
    Componente.CUSTO_MEDIO_DIVIDA: Decimal("0.25"),
    Componente.RESERVA: Decimal("0.20"),
    Componente.DIAS_SEM_APOSTAS: Decimal("0.20"),
}

FAIXAS_DE_CUSTO = ((0, 100), (30, 80), (60, 60), (100, 40), (200, 15), (400, 0))
"""(CET em % a.a., nota). Entre dois pontos, a nota cai em linha reta."""


@dataclass(frozen=True)
class NotaComponente:
    nome: Componente
    valor: int
    peso: Decimal
    detalhe: str


@dataclass(frozen=True)
class ScoreCalculado:
    valor: int
    componentes: tuple[NotaComponente, ...]
    ausentes: tuple[str, ...]
    """O que a pessoa pode informar para o score ficar completo."""
    entradas: tuple[Entrada, ...]


def nota_do_custo(cet: Decimal) -> Decimal:
    anterior = FAIXAS_DE_CUSTO[0]
    for ponto in FAIXAS_DE_CUSTO[1:]:
        if cet <= ponto[0]:
            fracao = (cet - anterior[0]) / (ponto[0] - anterior[0])
            return anterior[1] + (ponto[1] - anterior[1]) * fracao
        anterior = ponto
    return Decimal(0)


def calcular_score(
    orcamento: Orcamento | None,
    dividas: Sequence[DividaAnalisada],
    perfil: Perfil | None,
    apostas: ResumoDeApostas | None,
    paga_dividas_no_extrato: bool = False,
    dias_de_extrato: int = 0,
) -> ScoreCalculado | None:
    """`None` quando não há nenhum componente para calcular.

    Sem dívida cadastrada, mas com parcelas ou juros no extrato, os dois componentes de dívida ficam
    de fora: a falta do cadastro não pode valer nota máxima.
    """
    notas: list[tuple[Componente, Decimal, str]] = []
    ausentes: list[str] = []
    entradas: list[Entrada] = []
    ativas = [a for a in dividas if a.divida.saldo_centavos > 0]
    sem_cadastro = paga_dividas_no_extrato and not dividas
    if sem_cadastro:
        ausentes.append("As suas dívidas: o extrato tem parcelas ou juros, mas nenhuma está cadastrada.")

    if orcamento is None:
        ausentes.append("Sua renda: envie um extrato, conecte o banco ou informe no perfil.")
    elif not sem_cadastro or orcamento.folga_centavos < 0:
        compromisso = sum(_compromisso_mensal(a) for a in ativas)
        proporcao = Decimal(compromisso) / orcamento.renda_centavos
        nota = max(Decimal(0), 100 - proporcao * 200)
        if orcamento.folga_centavos < 0:
            nota = Decimal(0)
        percentual = _uma_casa(proporcao * 100)
        detalhe = f"As dívidas pedem {reais(compromisso)} por mês, {percentual}% da renda."
        if orcamento.folga_centavos < 0:
            detalhe = "Os gastos essenciais passam da renda."
        notas.append((Componente.COMPROMETIMENTO_RENDA, nota, detalhe))
        entradas += [
            Entrada("Renda mensal", reais(orcamento.renda_centavos)),
            Entrada("Compromisso mensal com dívidas", reais(compromisso)),
        ]

    com_taxa = [(a.divida.saldo_centavos, a.cet_usado) for a in ativas if a.cet_usado is not None]
    if sem_cadastro:
        pass
    elif not ativas:
        notas.append((Componente.CUSTO_MEDIO_DIVIDA, Decimal(100), "Nenhuma dívida cadastrada."))
    elif com_taxa:
        total = sum(saldo for saldo, _ in com_taxa)
        medio = sum(saldo * cet for saldo, cet in com_taxa) / total
        notas.append(
            (Componente.CUSTO_MEDIO_DIVIDA, nota_do_custo(medio), f"Custo médio das dívidas: {taxa(medio)}")
        )
        entradas.append(Entrada("CET médio, ponderado pelo saldo", taxa(medio)))
    else:
        ausentes.append("As taxas (CET) das suas dívidas.")

    essencial = orcamento.minimo_existencial_centavos if orcamento else 0
    if perfil is None or perfil.reserva_centavos is None or essencial <= 0:
        ausentes.append("Quanto você tem guardado e quanto são seus gastos essenciais.")
    else:
        meta = essencial * MESES_DE_RESERVA
        nota = min(Decimal(100), Decimal(perfil.reserva_centavos) * 100 / meta)
        meses = _uma_casa(Decimal(perfil.reserva_centavos) / essencial)
        notas.append((Componente.RESERVA, nota, f"A reserva cobre {meses} de {MESES_DE_RESERVA} meses essenciais."))
        entradas.append(Entrada("Reserva guardada", reais(perfil.reserva_centavos)))

    if apostas is not None and apostas.dias_desde_a_ultima is not None:
        dias = apostas.dias_desde_a_ultima
        nota = min(Decimal(100), Decimal(dias * 100) / DIAS_SEM_APOSTAS_PARA_NOTA_MAXIMA)
        notas.append((Componente.DIAS_SEM_APOSTAS, nota, f"{dias} dia(s) desde a última aposta."))
        entradas.append(Entrada("Dias desde a última aposta", str(dias)))
    elif (
        notas
        and apostas is not None
        and apostas.quantidade == 0
        and dias_de_extrato >= DIAS_DE_EXTRATO_PARA_CONTAR_SEM_APOSTAS
    ):
        # Nenhuma aposta no extrato não é falta de dado: é o melhor resultado possível neste componente.
        # Sozinho, porém, não faz um score: "100" só por não apostar diria que está tudo bem.
        notas.append(
            (Componente.DIAS_SEM_APOSTAS, Decimal(100), f"Nenhuma aposta nos {dias_de_extrato} dias de extrato.")
        )
        entradas.append(Entrada("Dias de extrato sem aposta", str(dias_de_extrato)))

    if not notas or (orcamento is None and not ativas):
        return None
    soma_pesos = sum(PESOS[nome] for nome, _, _ in notas)
    componentes = tuple(
        NotaComponente(nome, _inteiro(nota), (PESOS[nome] / soma_pesos).quantize(Decimal("0.0001")), detalhe)
        for nome, nota, detalhe in notas
    )
    total = sum(nota * PESOS[nome] for nome, nota, _ in notas) / soma_pesos
    return ScoreCalculado(_inteiro(total), componentes, tuple(ausentes), tuple(entradas))


def _compromisso_mensal(a: DividaAnalisada) -> int:
    """A parcela contratada; sem parcela, os juros de um mês (o mínimo para a dívida não crescer)."""
    if a.divida.parcela_mensal_centavos:
        return a.divida.parcela_mensal_centavos
    return arredondar_centavos(Decimal(a.divida.saldo_centavos) * a.taxa_mensal)


def _inteiro(valor: Decimal) -> int:
    return int(valor.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _uma_casa(valor: Decimal) -> str:
    return f"{valor.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):f}".replace(".", ",")
