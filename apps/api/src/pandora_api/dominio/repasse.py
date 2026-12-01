"""O aviso de quando o dinheiro entra (RF11): separar o que é conta antes do impulso.

Aparece quando a pessoa recebeu hoje ou ontem e costuma apostar logo depois de receber, ou pediu o
aviso (trava `aviso_pos_renda`). A comparação usa só números dela: a parcela de uma dívida ou, sem
dívida com parcela, o que ela gasta por mês na maior categoria essencial.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from pandora_api.dominio.apostas import JANELA_POS_RENDA, Detector, e_aposta
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.divida import Divida
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, Transacao
from pandora_api.dominio.travas import SituacaoTrava, TipoTrava, Trava

DIAS_DE_ENTRADA_RECENTE = 1
"""Hoje ou ontem: extratos de banco costumam chegar com um dia de atraso."""
ENTRADAS_COMPARADAS = 4
MESES_DA_MEDIA = 3


class TipoReferencia(StrEnum):
    PARCELA = "parcela"
    GASTO_MENSAL = "gasto_mensal"


@dataclass(frozen=True)
class Referencia:
    """Com o que comparar o valor apostado."""

    tipo: TipoReferencia
    valor_centavos: int
    credor: str | None = None
    categoria: Categoria | None = None


@dataclass(frozen=True)
class AvisoDoRepasse:
    data_da_entrada: date | None
    """`None` quando é o dia escolhido pela pessoa e o dinheiro ainda não aparece no extrato."""
    entrada_centavos: int | None
    entradas_comparadas: int
    """Em quantos dos últimos recebimentos anteriores a conta foi feita."""
    apostado_apos_centavos: int
    referencia: Referencia | None
    proporcao_pct: int | None
    """Apostado como percentual da referência."""
    pausa_noturna_ativa: bool
    entradas: tuple[Entrada, ...]

    @property
    def separar_centavos(self) -> int | None:
        """Quanto separar agora para o valor comparado, sem passar do que entrou."""
        if self.referencia is None:
            return None
        valor = self.referencia.valor_centavos
        return valor if self.entrada_centavos is None else min(valor, self.entrada_centavos)


def avisar(
    transacoes: Sequence[Transacao],
    detector: Detector,
    travas: Sequence[Trava],
    dividas: Sequence[Divida],
    agora: datetime,
) -> AvisoDoRepasse | None:
    hoje = _dia(agora)
    apostas = {t.id for t in transacoes if e_aposta(t, detector)}
    rendas = [
        t for t in transacoes
        if t.categoria == Categoria.RENDA and t.valor_centavos > 0 and t.id not in apostas
        and _dia(t.data_hora) <= hoje
    ]
    dias = sorted({_dia(t.data_hora) for t in rendas})
    recente = dias[-1] if dias and (hoje - dias[-1]).days <= DIAS_DE_ENTRADA_RECENTE else None
    anteriores = [d for d in dias if d != recente][-ENTRADAS_COMPARADAS:]
    momentos = [t.data_hora for t in rendas if _dia(t.data_hora) in anteriores]
    apostado = -sum(
        t.valor_centavos
        for t in transacoes
        if t.id in apostas and t.valor_centavos < 0
        and any(timedelta(0) <= t.data_hora - m <= JANELA_POS_RENDA for m in momentos)
    )

    ativas = [t for t in travas if t.tipo == TipoTrava.AVISO_POS_RENDA]
    pediu = any(t.situacao(agora) != SituacaoTrava.DESLIGADA for t in ativas)
    e_o_dia = any(t.valendo_agora(agora) for t in ativas)
    if not (e_o_dia or (recente and (apostado or pediu))):
        return None

    valor = sum(t.valor_centavos for t in rendas if _dia(t.data_hora) == recente) if recente else None
    referencia = _referencia(transacoes, dividas, hoje)
    proporcao = None
    if referencia and apostado:
        proporcao = int((Decimal(apostado * 100) / referencia.valor_centavos).quantize(Decimal(1), ROUND_HALF_UP))
    entradas = []
    if recente:
        entradas.append(Entrada(f"Entrou em {recente:%d/%m/%Y}", reais(valor)))
    if anteriores:
        datas = ", ".join(f"{d:%d/%m}" for d in anteriores)
        entradas.append(Entrada(f"Apostado até 24 h depois de receber ({datas})", reais(apostado)))
    if referencia:
        entradas.append(Entrada("Valor usado na comparação", reais(referencia.valor_centavos)))
    return AvisoDoRepasse(
        data_da_entrada=recente,
        entrada_centavos=valor,
        entradas_comparadas=len(anteriores),
        apostado_apos_centavos=apostado,
        referencia=referencia,
        proporcao_pct=proporcao,
        pausa_noturna_ativa=any(
            t.tipo == TipoTrava.PAUSA_NOTURNA and t.situacao(agora) != SituacaoTrava.DESLIGADA for t in travas
        ),
        entradas=tuple(entradas),
    )


def _dia(momento: datetime) -> date:
    return momento.astimezone(FUSO_DA_PESSOA).date()


def _referencia(transacoes: Sequence[Transacao], dividas: Sequence[Divida], hoje: date) -> Referencia | None:
    """A parcela que mais pesa (serviço essencial primeiro) ou a média mensal do maior gasto essencial."""
    com_parcela = [d for d in dividas if d.saldo_centavos > 0 and d.parcela_mensal_centavos]
    if com_parcela:
        d = max(com_parcela, key=lambda d: (d.servico_essencial, d.parcela_mensal_centavos))
        return Referencia(TipoReferencia.PARCELA, d.parcela_mensal_centavos, credor=d.credor)

    # Só meses fechados: o mês corrente, pela metade, puxaria a média para baixo.
    gastos = [
        t for t in transacoes
        if t.essencial and t.valor_centavos < 0 and t.mes < f"{hoje:%Y-%m}"
    ]
    meses = sorted({t.mes for t in gastos})[-MESES_DA_MEDIA:]
    totais: dict[Categoria, int] = {}
    for t in gastos:
        if t.mes in meses:
            totais[t.categoria] = totais.get(t.categoria, 0) - t.valor_centavos
    if not totais:
        return None
    categoria, total = max(totais.items(), key=lambda item: item[1])
    media = arredondar_centavos(Decimal(total) / len(meses))
    return Referencia(TipoReferencia.GASTO_MENSAL, media, categoria=categoria)
