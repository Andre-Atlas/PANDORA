"""Orçamento em envelopes: o que separar para viver, antes de qualquer dívida (RF02, RF13).

Cada envelope vem da média dos gastos essenciais nos meses do orçamento, ou do valor que a pessoa informou:
dinheiro vivo e contas pagas por outra conta não aparecem no extrato. O valor informado substitui a média e
entra no Mínimo Existencial, para o plano, a carta ao credor e o dossiê usarem o mesmo número.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from pandora_api.dominio.dinheiro import ratear
from pandora_api.dominio.divida import DividaAnalisada
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.perfil import Envelope
from pandora_api.dominio.plano import PlanoCalculado
from pandora_api.dominio.raio_x import FORA_DOS_GASTOS
from pandora_api.dominio.transacao import Categoria, Transacao

SEMPRE_MOSTRADOS = frozenset(
    {Envelope.ALIMENTACAO, Envelope.AGUA_E_LUZ, Envelope.GAS, Envelope.ESCOLA, Envelope.TRANSPORTE}
)
"""Aparecem mesmo sem lançamento, para a pessoa informar quanto gasta."""

NOMES_DOS_ENVELOPES: dict[Envelope, str] = {
    Envelope.ALIMENTACAO: "Comida",
    Envelope.AGUA_E_LUZ: "Água e luz",
    Envelope.GAS: "Gás",
    Envelope.ESCOLA: "Escola",
    Envelope.TRANSPORTE: "Transporte",
    Envelope.MORADIA: "Moradia",
    Envelope.SAUDE: "Saúde",
    Envelope.OUTROS: "Outros essenciais",
}

_DA_CATEGORIA: dict[Categoria, Envelope] = {
    Categoria.ALIMENTACAO: Envelope.ALIMENTACAO,
    Categoria.UTILIDADES: Envelope.AGUA_E_LUZ,
    Categoria.EDUCACAO: Envelope.ESCOLA,
    Categoria.TRANSPORTE: Envelope.TRANSPORTE,
    Categoria.MORADIA: Envelope.MORADIA,
    Categoria.SAUDE: Envelope.SAUDE,
}

# O gás de cozinha não tem categoria própria: é reconhecido pelo nome. "Gasolina" não entra.
_GAS = re.compile(r"\b(g[aá]s|botij[aã]o|ultragaz|liquig[aá]s|supergasbras|copagaz)\b", re.IGNORECASE)
# Internet e telefone são contas de consumo, mas não são água nem luz.
_TELEFONE_E_INTERNET = re.compile(r"\b(internet|telefon\w*|celular|banda larga|fibra)\b", re.IGNORECASE)


def envelope_de(transacao: Transacao) -> Envelope:
    if _GAS.search(transacao.descricao_mascarada):
        return Envelope.GAS
    if transacao.categoria == Categoria.UTILIDADES and _TELEFONE_E_INTERNET.search(transacao.descricao_mascarada):
        return Envelope.OUTROS
    return _DA_CATEGORIA.get(transacao.categoria, Envelope.OUTROS)


@dataclass(frozen=True)
class EnvelopeCalculado:
    envelope: Envelope
    no_extrato_centavos: int | None
    """Média por mês dos lançamentos. `None` quando não há nenhum."""
    informado_centavos: int | None

    @property
    def valor_centavos(self) -> int | None:
        return self.informado_centavos if self.informado_centavos is not None else self.no_extrato_centavos


def _medias(base: Orcamento, transacoes: Sequence[Transacao]) -> dict[Envelope, int]:
    """Reparte o Mínimo Existencial medido entre os envelopes, sem sobrar nem faltar centavo."""
    totais = dict.fromkeys(Envelope, 0)
    for t in transacoes:
        if t.mes in base.meses and t.essencial and t.valor_centavos < 0 and t.categoria not in FORA_DOS_GASTOS:
            totais[envelope_de(t)] -= t.valor_centavos
    if not any(totais.values()):
        return {}
    partes = ratear(base.minimo_existencial_centavos, list(totais.values()))
    return {e: parte for (e, total), parte in zip(totais.items(), partes, strict=True) if total}


def ajustar(
    orcamento: Orcamento, transacoes: Sequence[Transacao], informados: Mapping[Envelope, int]
) -> Orcamento:
    """O Mínimo Existencial com os envelopes que a pessoa informou."""
    if not informados:
        return orcamento
    medido = orcamento.minimo_existencial_centavos
    medias = {} if orcamento.essencial_declarado else _medias(orcamento, transacoes)
    if medias:
        minimo = sum((medias | dict(informados)).values())
    else:
        # Sem gasto essencial no extrato, vale o maior entre o total declarado no perfil e os envelopes.
        minimo = max(medido, sum(informados.values()))
    return replace(orcamento, minimo_existencial_centavos=minimo, ajuste_informado_centavos=minimo - medido)


def montar_envelopes(
    orcamento: Orcamento, transacoes: Sequence[Transacao], informados: Mapping[Envelope, int]
) -> tuple[EnvelopeCalculado, ...]:
    """Recebe o orçamento já ajustado."""
    base = replace(
        orcamento,
        minimo_existencial_centavos=orcamento.minimo_existencial_centavos - orcamento.ajuste_informado_centavos,
    )
    medias = {} if base.essencial_declarado else _medias(base, transacoes)
    return tuple(
        EnvelopeCalculado(e, medias.get(e), informados.get(e))
        for e in Envelope
        if e in SEMPRE_MOSTRADOS or e in medias or e in informados
    )


@dataclass(frozen=True)
class OrcamentoEmEnvelopes:
    orcamento: Orcamento
    envelopes: tuple[EnvelopeCalculado, ...]
    dividas: tuple[DividaAnalisada, ...]
    plano: PlanoCalculado | None
    """Avalanche sobre o que sobra. `None` sem dívida com saldo."""

    @property
    def nao_distribuido_centavos(self) -> int:
        """Gasto essencial declarado no perfil que não está em nenhum envelope."""
        distribuido = sum(e.valor_centavos or 0 for e in self.envelopes)
        return max(0, self.orcamento.minimo_existencial_centavos - distribuido)
