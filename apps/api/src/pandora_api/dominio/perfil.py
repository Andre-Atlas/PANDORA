"""O que a pessoa conta sobre si na abertura e depois. Tudo é opcional."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class TipoRenda(StrEnum):
    FIXA = "fixa"
    VARIAVEL = "variavel"


class Preocupacao(StrEnum):
    """ "O que mais pesa hoje?", da abertura."""

    DIVIDAS = "dividas"
    APOSTAS = "apostas"
    GOLPES = "golpes"
    RENDA_VARIAVEL = "renda_variavel"
    RESERVA = "reserva"


@dataclass(frozen=True)
class Perfil:
    usuario_id: UUID
    atualizado_em: datetime
    sentimento: int | None = None
    """De 1 (muito mal) a 5 (muito bem)."""
    preocupacao: Preocupacao | None = None
    tipo_renda: TipoRenda | None = None
    renda_mensal_centavos: int | None = None
    """Declarada. Só é usada quando não há transações para medir."""
    gasto_essencial_centavos: int | None = None
    reserva_centavos: int | None = None
    saldo_atual_centavos: int | None = None
    """Saldo em conta hoje, ponto de partida da previsão de caixa."""
