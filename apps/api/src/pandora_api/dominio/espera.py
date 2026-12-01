"""A Regra das 48 Horas (RF11): anotar o que se quer comprar e decidir dois dias depois.

O PANDORA não bloqueia compra nenhuma: guarda a anotação, conta o tempo e mostra se o valor cabe
no que sobra no mês.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

HORAS_DE_ESPERA = 48


class Decisao(StrEnum):
    COMPROU = "comprou"
    DESISTIU = "desistiu"


class SituacaoDaEspera(StrEnum):
    ESPERANDO = "esperando"
    LIBERADA = "liberada"
    """As 48 horas passaram: a decisão é da pessoa."""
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
class CompraEmEspera:
    id: UUID
    usuario_id: UUID
    descricao: str
    valor_centavos: int
    criada_em: datetime
    decisao: Decisao | None = None
    decidida_em: datetime | None = None

    @property
    def libera_em(self) -> datetime:
        return self.criada_em + timedelta(hours=HORAS_DE_ESPERA)

    def situacao(self, agora: datetime) -> SituacaoDaEspera:
        if self.decisao == Decisao.COMPROU:
            return SituacaoDaEspera.COMPRADA
        if self.decisao == Decisao.DESISTIU:
            return SituacaoDaEspera.DESISTIDA
        return SituacaoDaEspera.ESPERANDO if agora < self.libera_em else SituacaoDaEspera.LIBERADA
