"""Dados de um Pix para o pedido de devolução pelo MED (Mecanismo Especial de Devolução)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from uuid import UUID

from pandora_api.dominio.apostas import horario_conhecido
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao

PRAZO_DO_MED_DIAS = 80
"""Prazo para pedir a devolução, contado da data do Pix."""
MAXIMO_DE_PIX = 10


@dataclass(frozen=True)
class PixParaContestar:
    transacao_id: UUID
    data: date
    hora: time | None
    """Nula quando o extrato só informa o dia."""
    valor_centavos: int
    destino: str
    """Como aparece no extrato, sem dado pessoal."""
    pedir_ate: date


def pix_para_contestar(transacoes: Sequence[Transacao], hoje: date) -> tuple[PixParaContestar, ...]:
    """Os Pix enviados que ainda estão no prazo, do mais novo para o mais antigo."""
    desde = hoje - timedelta(days=PRAZO_DO_MED_DIAS)
    enviados = []
    for t in sorted(transacoes, key=lambda t: t.data_hora, reverse=True):
        local = t.data_hora.astimezone(FUSO_DA_PESSOA)
        if t.forma_pagamento != FormaPagamento.PIX or t.valor_centavos >= 0 or not desde <= local.date() <= hoje:
            continue
        enviados.append(
            PixParaContestar(
                t.id,
                local.date(),
                local.time().replace(second=0, microsecond=0) if horario_conhecido(t.data_hora) else None,
                -t.valor_centavos,
                t.descricao_mascarada,
                local.date() + timedelta(days=PRAZO_DO_MED_DIAS),
            )
        )
    return tuple(enviados[:MAXIMO_DE_PIX])
