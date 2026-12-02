"""Faturas de cartão na previsão de caixa (RF13): o dia do fechamento e o do vencimento de cada cartão.

Compra no cartão só mexe no caixa quando a fatura é paga. Com o dia de fechamento e o de vencimento de cada
cartão, a previsão põe a fatura na data em que ela vence: o que já foi comprado no ciclo, mais o que o ritmo
dos últimos ciclos fechados sugere para os dias que faltam até o fechamento.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao

CICLOS_PARA_O_RITMO = 3


@dataclass(frozen=True)
class Cartao:
    id: UUID
    usuario_id: UUID
    apelido: str
    conta_id: str
    """Identificador da conta do cartão nos lançamentos (o mesmo `conta_id` das compras)."""
    dia_fechamento: int
    dia_vencimento: int
    criado_em: datetime


@dataclass(frozen=True)
class FaturaPrevista:
    cartao_id: UUID
    apelido: str
    fechamento: date
    vencimento: date
    lancado_centavos: int
    """Compras do ciclo que já aparecem nos lançamentos."""
    estimado_centavos: int
    """Compras que ainda devem entrar até o fechamento, pelo ritmo dos últimos ciclos."""

    @property
    def valor_centavos(self) -> int:
        return self.lancado_centavos + self.estimado_centavos


def _no_mes(ano: int, mes: int, dia: int) -> date:
    seguinte = date(ano + (mes == 12), mes % 12 + 1, 1)
    return date(ano, mes, min(dia, (seguinte - timedelta(days=1)).day))


def _meses_antes(dia: date, meses: int, dia_do_mes: int) -> date:
    indice = dia.year * 12 + dia.month - 1 - meses
    return _no_mes(indice // 12, indice % 12 + 1, dia_do_mes)


def fechamento_da_fatura(cartao: Cartao, vencimento: date) -> date:
    """Se vence depois do dia de fechar, é o fechamento do mesmo mês; senão, o do mês anterior."""
    if cartao.dia_vencimento > cartao.dia_fechamento:
        return _no_mes(vencimento.year, vencimento.month, cartao.dia_fechamento)
    return _meses_antes(vencimento, 1, cartao.dia_fechamento)


def _compras(cartao: Cartao, transacoes: Iterable[Transacao], antes_de: date) -> list[tuple[date, int]]:
    achadas = []
    for t in transacoes:
        dia = t.data_hora.astimezone(FUSO_DA_PESSOA).date()
        do_cartao = t.forma_pagamento == FormaPagamento.CARTAO_CREDITO and t.conta_id == cartao.conta_id
        if do_cartao and t.valor_centavos < 0 and dia < antes_de:
            achadas.append((dia, -t.valor_centavos))
    return achadas


def _ritmo_por_dia(compras: Sequence[tuple[date, int]], cartao: Cartao, fechamento: date, hoje: date) -> float:
    """Média diária dos até 3 ciclos fechados antes deste, só dos que já terminaram e têm compras."""
    taxas = []
    for k in range(1, CICLOS_PARA_O_RITMO + 1):
        fim = _meses_antes(fechamento, k, cartao.dia_fechamento)
        inicio = _meses_antes(fechamento, k + 1, cartao.dia_fechamento) + timedelta(days=1)
        if fim >= hoje:
            continue
        total = sum(v for d, v in compras if inicio <= d <= fim)
        if total:
            taxas.append(total / ((fim - inicio).days + 1))
    return sum(taxas) / len(taxas) if taxas else 0.0


def faturas_previstas(
    cartoes: Sequence[Cartao], transacoes: Sequence[Transacao], hoje: date, horizonte: int
) -> tuple[FaturaPrevista, ...]:
    """As faturas que vencem entre `hoje` e `horizonte` dias à frente. Só vê lançamentos anteriores a `hoje`."""
    fim = hoje + timedelta(days=horizonte - 1)
    faturas: list[FaturaPrevista] = []
    for cartao in cartoes:
        compras = _compras(cartao, transacoes, hoje)
        for passo in range((fim.year - hoje.year) * 12 + fim.month - hoje.month + 1):
            indice = hoje.year * 12 + hoje.month - 1 + passo
            vencimento = _no_mes(indice // 12, indice % 12 + 1, cartao.dia_vencimento)
            if not hoje <= vencimento <= fim:
                continue
            fechamento = fechamento_da_fatura(cartao, vencimento)
            inicio = _meses_antes(fechamento, 1, cartao.dia_fechamento) + timedelta(days=1)
            lancado = sum(v for d, v in compras if inicio <= d <= fechamento)
            estimado = 0
            if fechamento >= hoje:
                faltam = (fechamento - max(hoje, inicio)).days + 1
                estimado = round(_ritmo_por_dia(compras, cartao, fechamento, hoje) * faltam)
            if lancado + estimado > 0:
                faturas.append(
                    FaturaPrevista(cartao.id, cartao.apelido, fechamento, vencimento, lancado, estimado)
                )
    return tuple(sorted(faturas, key=lambda f: (f.vencimento, f.apelido)))
