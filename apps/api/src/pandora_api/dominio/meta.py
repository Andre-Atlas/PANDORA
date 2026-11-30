"""Metas que a pessoa define (RF13)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class Meta:
    id: UUID
    usuario_id: UUID
    nome: str
    alvo_centavos: int
    guardado_centavos: int
    prazo: date | None
    criada_em: datetime

    @property
    def falta_centavos(self) -> int:
        return max(0, self.alvo_centavos - self.guardado_centavos)

    def aporte_mensal_necessario(self, hoje: date) -> int | None:
        """Quanto guardar por mês até o prazo, sem contar rendimento. `None` sem prazo ou já vencido."""
        if self.prazo is None or self.prazo <= hoje:
            return None
        meses = max(1, (self.prazo.year - hoje.year) * 12 + self.prazo.month - hoje.month)
        return -(-self.falta_centavos // meses)
