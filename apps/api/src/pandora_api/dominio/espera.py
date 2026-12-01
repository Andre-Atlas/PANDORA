"""A Regra das 48 Horas (RF11): anotar o que se quer comprar e decidir dois dias depois.

A mesma pausa vale para crédito novo, com 24 horas: a pessoa anota a oferta, vê como a dívida e as parcelas
ficariam e decide no dia seguinte. O PANDORA não bloqueia nada: guarda a anotação, conta o tempo e mostra a conta.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.divida import Divida
from pandora_api.dominio.financeiro import anual_para_mensal, custo_efetivo_total

HORAS_DE_ESPERA = 48
HORAS_DE_ESPERA_DO_CREDITO = 24
DIAS_DO_MES = 365 / 12


class TipoDeEspera(StrEnum):
    COMPRA = "compra"
    CREDITO = "credito"


class Decisao(StrEnum):
    COMPROU = "comprou"
    """Numa oferta de crédito, quer dizer que a pessoa aceitou."""
    DESISTIU = "desistiu"


class SituacaoDaEspera(StrEnum):
    ESPERANDO = "esperando"
    LIBERADA = "liberada"
    """O tempo passou: a decisão é da pessoa."""
    COMPRADA = "comprada"
    DESISTIDA = "desistida"


@dataclass(frozen=True)
class SobraDoMes:
    folga_centavos: int
    """Renda menos os gastos essenciais."""
    parcelas_centavos: int
    metas_centavos: int
    """O que as metas com prazo pedem por mês."""

    @property
    def livre_centavos(self) -> int:
        return self.folga_centavos - self.parcelas_centavos - self.metas_centavos

    def cabe(self, valor_centavos: int) -> bool:
        return valor_centavos <= self.livre_centavos


@dataclass(frozen=True)
class ImpactoDoCredito:
    """Como a dívida e o mês ficam se a pessoa aceitar a oferta."""

    divida_hoje_centavos: int
    divida_depois_centavos: int
    parcelas_hoje_centavos: int
    parcelas_depois_centavos: int
    total_a_pagar_centavos: int
    custo_centavos: int
    """Quanto se paga além do que se recebe."""
    juros_mensal_percentual: Decimal
    """A taxa que iguala o que entra ao que sai, em 12 meses iguais por ano."""
    livre_no_mes_centavos: int | None
    """O que sobra no mês já com a parcela nova; `None` sem orçamento."""
    quitado_centavos: int
    """Saldo das dívidas que esse dinheiro quitaria, já descontado acima."""

    @property
    def cabe_no_mes(self) -> bool | None:
        return None if self.livre_no_mes_centavos is None else self.livre_no_mes_centavos >= 0


@dataclass(frozen=True)
class CompraEmEspera:
    id: UUID
    usuario_id: UUID
    descricao: str
    valor_centavos: int
    """Preço da compra, ou o dinheiro que o crédito entrega."""
    criada_em: datetime
    decisao: Decisao | None = None
    decidida_em: datetime | None = None
    tipo: TipoDeEspera = TipoDeEspera.COMPRA
    parcela_centavos: int | None = None
    meses: int | None = None
    quita: tuple[UUID, ...] = ()
    """Só no crédito: dívidas que o dinheiro quitaria. As parcelas delas deixariam de existir."""

    @property
    def horas(self) -> int:
        return HORAS_DE_ESPERA_DO_CREDITO if self.tipo == TipoDeEspera.CREDITO else HORAS_DE_ESPERA

    @property
    def libera_em(self) -> datetime:
        return self.criada_em + timedelta(hours=self.horas)

    def situacao(self, agora: datetime) -> SituacaoDaEspera:
        if self.decisao == Decisao.COMPROU:
            return SituacaoDaEspera.COMPRADA
        if self.decisao == Decisao.DESISTIU:
            return SituacaoDaEspera.DESISTIDA
        return SituacaoDaEspera.ESPERANDO if agora < self.libera_em else SituacaoDaEspera.LIBERADA



def impacto_do_credito(oferta: CompraEmEspera, dividas: Sequence[Divida], sobra: SobraDoMes | None) -> ImpactoDoCredito:
    """`dividas` são as que a pessoa ainda deve hoje."""
    assert oferta.parcela_centavos is not None and oferta.meses is not None
    quitadas = [d for d in dividas if d.id in oferta.quita]
    hoje = sum(d.saldo_centavos for d in dividas)
    quitado = sum(d.saldo_centavos for d in quitadas)
    parcelas = sum(d.parcela_mensal_centavos or 0 for d in dividas)
    parcelas_depois = parcelas - sum(d.parcela_mensal_centavos or 0 for d in quitadas) + oferta.parcela_centavos
    total = oferta.parcela_centavos * oferta.meses
    taxa = Decimal(0)
    if total > oferta.valor_centavos:
        pagamentos = [(round(k * DIAS_DO_MES), oferta.parcela_centavos) for k in range(1, oferta.meses + 1)]
        taxa = anual_para_mensal(custo_efetivo_total(oferta.valor_centavos, pagamentos)) * 100
    return ImpactoDoCredito(
        hoje,
        hoje - quitado + oferta.valor_centavos,
        parcelas,
        parcelas_depois,
        total,
        total - oferta.valor_centavos,
        taxa.quantize(Decimal("0.01")),
        None if sobra is None else sobra.livre_centavos + parcelas - parcelas_depois,
        quitado,
    )
