"""Painel do Casal (RF16): duas contas que aceitam mostrar uma à outra só o que é comum.

Aparecem as metas que cada pessoa escolheu mostrar e o saldo previsto das duas somado, em três números. Nenhum
lançamento, compra, dívida, aposta ou registro do diário passa de uma conta para a outra.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.calendario import Calendario
from pandora_api.dominio.meta import Meta

DIAS_DO_SALDO = 30
MAXIMO_DE_METAS = 10

APARECE = (
    "As metas que cada pessoa escolher mostrar.",
    "O saldo das duas contas somado: hoje, o menor ponto dos próximos 30 dias e o fim deles.",
)
NAO_APARECE = "Lançamentos, compras, dívidas, apostas e o diário de cada pessoa."
DEDUCAO = "Quem sabe o próprio saldo consegue calcular o da outra pessoa pela diferença."


class SituacaoDoPainel(StrEnum):
    SEM_PAINEL = "sem_painel"
    CONVITE_ENVIADO = "convite_enviado"
    ATIVO = "ativo"
    PAUSADO = "pausado"
    """Uma das duas pessoas retirou a autorização: nada é mostrado a nenhuma delas."""


@dataclass(frozen=True)
class Casal:
    id: UUID
    convidante_id: UUID
    nome_do_convidante: str
    nome_do_convidado: str
    codigo_hash: str
    criado_em: datetime
    expira_em: datetime
    convidado_id: UUID | None = None
    aceito_em: datetime | None = None
    metas: tuple[UUID, ...] = ()
    """Metas que a própria dona escolheu mostrar. Ficam no painel: acabando ele, nada continua à mostra."""

    @property
    def aceito(self) -> bool:
        return self.convidado_id is not None

    def pendente(self, agora: datetime) -> bool:
        return not self.aceito and agora < self.expira_em

    def pessoas(self) -> tuple[UUID, ...]:
        return (self.convidante_id,) if self.convidado_id is None else (self.convidante_id, self.convidado_id)

    def nome_de(self, usuario_id: UUID) -> str:
        return self.nome_do_convidante if usuario_id == self.convidante_id else self.nome_do_convidado

    def outra_pessoa(self, usuario_id: UUID) -> UUID | None:
        return next((p for p in self.pessoas() if p != usuario_id), None)

    def aceitar(self, convidado_id: UUID, agora: datetime) -> Casal:
        return replace(self, convidado_id=convidado_id, aceito_em=agora)


@dataclass(frozen=True)
class MetaDoCasal:
    de: UUID
    meta: Meta


@dataclass(frozen=True)
class SaldoDoCasal:
    hoje_centavos: int
    menor_centavos: int
    menor_em: date
    fim_centavos: int
    ate: date


def somar_saldos(calendarios: Sequence[Calendario], hoje: date) -> SaldoDoCasal:
    """Soma os saldos previstos dia a dia. Só o resultado sai daqui: a série diária mostraria cada gasto."""
    limite = hoje + timedelta(days=DIAS_DO_SALDO)
    por_dia = {hoje: sum(c.saldo_inicial_centavos for c in calendarios)}
    for calendario in calendarios:
        for dia in calendario.dias:
            if hoje < dia.data <= limite:
                por_dia[dia.data] = por_dia.get(dia.data, 0) + dia.saldo_centavos
    menor_em = min(por_dia, key=lambda d: (por_dia[d], d))
    ate = max(por_dia)
    return SaldoDoCasal(por_dia[hoje], por_dia[menor_em], menor_em, por_dia[ate], ate)
