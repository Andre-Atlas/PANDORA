"""Compras não essenciais tarde da noite, rajadas no mesmo dia e o resumo da semana (RF11).

Conta pura sobre os lançamentos com hora: extrato que só traz o dia não entra na parte da noite, mas entra
nas rajadas, que só olham a data.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pandora_api.dominio.apostas import horario_conhecido
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.semana import DiaDaSemana, por_dia_da_semana
from pandora_api.dominio.transacao import CATEGORIAS_CONSUMO, FUSO_DA_PESSOA, Categoria, Transacao

NOITE_COMECA = 22
NOITE_TERMINA = 1
MESES_DA_MEDIA = 3
SEMANAS_DA_MEDIA = 12
_COMPRAS = CATEGORIAS_CONSUMO - {Categoria.INSUMO_MEI}
"""Insumo do negócio não é compra por impulso."""
COMPRAS_DA_RAJADA = 3
"""No mesmo dia, em lugares diferentes: menos que isso é um dia comum (um café e um lanche)."""
TETO_DA_COMPRA_PEQUENA = 10_000
"""R$ 100,00: a rajada é de compras pequenas, que somem do radar uma a uma."""
DIAS_DAS_RAJADAS = 90


@dataclass(frozen=True)
class ComprasANoite:
    meses: tuple[str, ...]
    """Meses fechados usados na média."""
    quantidade: int
    total_centavos: int
    media_mensal_centavos: int
    dias_da_semana: tuple[DiaDaSemana, ...]
    """Pelo dia em que a noite começou: 00h30 de sexta conta como noite de quinta."""
    com_horario: int
    """Compras não essenciais dos mesmos meses que têm hora registrada."""
    sem_horario: int


@dataclass(frozen=True)
class SemanaDeCompras:
    desde: date
    ate: date
    total_centavos: int
    media_semanal_centavos: int | None
    """Das semanas anteriores com histórico; `None` sem nenhuma."""


@dataclass(frozen=True)
class RajadaDeCompras:
    dia: date
    quantidade: int
    lugares: int
    total_centavos: int


@dataclass(frozen=True)
class Impulso:
    noite: ComprasANoite | None
    semana: SemanaDeCompras | None
    rajadas: tuple[RajadaDeCompras, ...] = ()
    """Da mais recente para a mais antiga, nos últimos 90 dias."""

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        entradas: list[Entrada] = []
        if self.noite:
            periodo = ", ".join(self.noite.meses)
            titulo = f"Compras não essenciais das 22h à 1h ({periodo})"
            entradas.append(Entrada(titulo, reais(self.noite.total_centavos)))
            entradas.append(Entrada("Média por mês", reais(self.noite.media_mensal_centavos)))
            if self.noite.sem_horario:
                entradas.append(Entrada("Compras sem hora no extrato, fora da conta", str(self.noite.sem_horario)))
        if self.rajadas:
            total = sum(r.total_centavos for r in self.rajadas)
            dias = len(self.rajadas)
            titulo = f"Dias com {COMPRAS_DA_RAJADA} ou mais compras pequenas em lugares diferentes ({dias})"
            entradas.append(Entrada(titulo, reais(total)))
        if self.semana:
            entradas.append(
                Entrada(
                    f"Compras não essenciais de {self.semana.desde:%d/%m} a {self.semana.ate:%d/%m}",
                    reais(self.semana.total_centavos),
                )
            )
        return tuple(entradas)


def e_compra_nao_essencial(t: Transacao) -> bool:
    return t.valor_centavos < 0 and not t.essencial and t.categoria in _COMPRAS


def analisar(transacoes: Sequence[Transacao], hoje: date) -> Impulso:
    """A semana termina no lançamento mais recente, não no relógio: extrato antigo continua legível."""
    compras = [(t, t.data_hora.astimezone(FUSO_DA_PESSOA)) for t in transacoes if e_compra_nao_essencial(t)]
    datas = [t.data_hora.astimezone(FUSO_DA_PESSOA).date() for t in transacoes]
    return Impulso(_noite(compras, transacoes, hoje), _semana(compras, datas, hoje), _rajadas(compras, hoje))


def _noite(compras, transacoes: Sequence[Transacao], hoje: date) -> ComprasANoite | None:
    meses = tuple(sorted({t.mes for t in transacoes if t.mes < f"{hoje:%Y-%m}"})[-MESES_DA_MEDIA:])
    do_periodo = [(t, quando) for t, quando in compras if t.mes in meses]
    com_hora = [(t, quando) for t, quando in do_periodo if horario_conhecido(t.data_hora)]
    if not com_hora:
        return None
    a_noite = [(t, q) for t, q in com_hora if q.hour >= NOITE_COMECA or q.hour < NOITE_TERMINA]
    total = -sum(t.valor_centavos for t, _ in a_noite)
    return ComprasANoite(
        meses=meses,
        quantidade=len(a_noite),
        total_centavos=total,
        media_mensal_centavos=arredondar_centavos(Decimal(total) / len(meses)),
        dias_da_semana=por_dia_da_semana(
            ((q - timedelta(hours=NOITE_TERMINA)).date(), -t.valor_centavos) for t, q in a_noite
        ),
        com_horario=len(com_hora),
        sem_horario=len(do_periodo) - len(com_hora),
    )


def _semana(compras, datas: Sequence[date], hoje: date) -> SemanaDeCompras | None:
    anteriores_a_hoje = [d for d in datas if d <= hoje]
    if not anteriores_a_hoje:
        return None
    ate = max(anteriores_a_hoje)
    desde = ate - timedelta(days=6)
    total = -sum(t.valor_centavos for t, q in compras if desde <= q.date() <= ate)
    semanas = min(SEMANAS_DA_MEDIA, (desde - min(anteriores_a_hoje)).days // 7)
    media = None
    if semanas > 0:
        comeco = desde - timedelta(weeks=semanas)
        antes = -sum(t.valor_centavos for t, q in compras if comeco <= q.date() < desde)
        media = arredondar_centavos(Decimal(antes) / semanas)
    return SemanaDeCompras(desde, ate, total, media)


def _lugar(descricao: str) -> str:
    """A descrição sem números e marcas de máscara: aproxima "onde foi"."""
    return " ".join(re.sub(r"[\d*/.\-•]+", " ", descricao.upper()).split())


def _rajadas(compras, hoje: date) -> tuple[RajadaDeCompras, ...]:
    """Várias compras pequenas no mesmo dia, em lugares diferentes. Não precisa de hora.

    Vários Pix à mesma pessoa no mesmo dia não são rajada: um lugar só conta uma vez."""
    desde = hoje - timedelta(days=DIAS_DAS_RAJADAS)
    por_dia: dict[date, list[Transacao]] = {}
    for t, quando in compras:
        if desde <= quando.date() <= hoje and -t.valor_centavos <= TETO_DA_COMPRA_PEQUENA:
            por_dia.setdefault(quando.date(), []).append(t)
    rajadas = []
    for dia, do_dia in por_dia.items():
        lugares = {_lugar(t.descricao_mascarada) for t in do_dia}
        if len(do_dia) >= COMPRAS_DA_RAJADA and len(lugares) >= COMPRAS_DA_RAJADA:
            total = -sum(t.valor_centavos for t in do_dia)
            rajadas.append(RajadaDeCompras(dia, len(do_dia), len(lugares), total))
    return tuple(sorted(rajadas, key=lambda r: r.dia, reverse=True))
