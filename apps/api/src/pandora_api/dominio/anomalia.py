"""Lançamento fora do padrão da própria pessoa (RF11)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

LIMIAR = 0.80
"""A partir daqui o lançamento é tratado como atípico (docs/escopo/06, componente 3)."""


@dataclass(frozen=True)
class Atipica:
    transacao_id: UUID
    pontuacao: float
    motivos: tuple[str, ...]
    versao_modelo: str = "isolation-forest"
