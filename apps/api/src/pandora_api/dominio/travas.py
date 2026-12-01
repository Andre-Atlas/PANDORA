"""Travas voluntárias com janela de resfriamento (RF11).

Ligar vale na hora. Desligar só depois da espera que a pessoa escolheu, para a decisão não ser tomada
no momento do impulso. O PANDORA não movimenta dinheiro: a trava é um lembrete firme, não um bloqueio
do banco.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.transacao import FUSO_DA_PESSOA

HORAS_DE_RESFRIAMENTO = (24, 48)


class TipoTrava(StrEnum):
    PAUSA_NOTURNA = "pausa_noturna"
    """Das `inicio` às `fim`, o app lembra a pessoa antes de ela seguir."""
    AVISO_POS_RENDA = "aviso_pos_renda"
    """Lembrete no dia em que o dinheiro costuma entrar."""
    COFRE_DO_BENEFICIO = "cofre_do_beneficio"
    """Mostra o que saiu logo depois de o benefício cair (`dominio/cofre.py`)."""


class SituacaoTrava(StrEnum):
    ATIVA = "ativa"
    DESLIGANDO = "desligando"
    """Pedido feito; continua valendo até o fim da espera."""
    DESLIGADA = "desligada"


@dataclass(frozen=True)
class Trava:
    id: UUID
    usuario_id: UUID
    tipo: TipoTrava
    resfriamento_horas: int
    criada_em: datetime
    inicio: time | None = None
    fim: time | None = None
    dia_da_semana: int | None = None
    """0 = segunda … 6 = domingo."""
    desligamento_pedido_em: datetime | None = None

    @property
    def desliga_em(self) -> datetime | None:
        if self.desligamento_pedido_em is None:
            return None
        return self.desligamento_pedido_em + timedelta(hours=self.resfriamento_horas)

    def situacao(self, agora: datetime) -> SituacaoTrava:
        if self.desliga_em is None:
            return SituacaoTrava.ATIVA
        return SituacaoTrava.DESLIGANDO if agora < self.desliga_em else SituacaoTrava.DESLIGADA

    def pedir_desligamento(self, agora: datetime) -> Trava:
        """Pedir de novo não reinicia a espera nem a encurta."""
        return self if self.desligamento_pedido_em else replace(self, desligamento_pedido_em=agora)

    def manter(self) -> Trava:
        return replace(self, desligamento_pedido_em=None)

    def valendo_agora(self, agora: datetime) -> bool:
        if self.situacao(agora) == SituacaoTrava.DESLIGADA:
            return False
        local = agora.astimezone(FUSO_DA_PESSOA)
        if self.tipo == TipoTrava.AVISO_POS_RENDA:
            return self.dia_da_semana is not None and local.weekday() == self.dia_da_semana
        if self.inicio is None or self.fim is None:
            return False
        hora = local.time()
        if self.inicio <= self.fim:
            return self.inicio <= hora < self.fim
        return hora >= self.inicio or hora < self.fim
