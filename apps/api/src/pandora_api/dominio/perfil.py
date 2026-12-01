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


class Envelope(StrEnum):
    """Para onde vai o dinheiro de viver (`dominio/envelopes.py`)."""

    ALIMENTACAO = "alimentacao"
    AGUA_E_LUZ = "agua_e_luz"
    GAS = "gas"
    ESCOLA = "escola"
    TRANSPORTE = "transporte"
    MORADIA = "moradia"
    SAUDE = "saude"
    OUTROS = "outros"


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
    envelopes: dict[Envelope, int] | None = None
    """Quanto a pessoa separa por mês em cada envelope, em centavos."""
