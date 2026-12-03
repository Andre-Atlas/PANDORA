"""Apostas nas transações (RF04): perda líquida, concentração à noite e logo depois de receber.

Desde 25/09/2026 as apostas de quota fixa estão proibidas no Brasil (MP 1.394/2026). O que aparece aqui
é o que já saiu da conta, para a pessoa enxergar e se proteger.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.semana import DiaDaSemana, por_dia_da_semana
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, OrigemCategoria, Transacao

NOITE_COMECA = 23
NOITE_TERMINA = 6
JANELA_POS_RENDA = timedelta(hours=24)
INICIO_DA_PROIBICAO = date(2026, 9, 25)
"""MP 1.394/2026. Dinheiro enviado para apostas a partir daqui foi para quem não pode recebê-lo."""

AVISO_PROIBICAO = (
    "Desde 25/09/2026 as apostas de quota fixa estão proibidas no Brasil (MP nº 1.394/2026). "
    "Sites que continuam aceitando dinheiro são irregulares: não envie Pix, TED ou boleto."
)


@dataclass(frozen=True)
class IndicioDeAposta:
    operadora: str | None
    """Nome ou marca reconhecida na descrição, quando houver."""
    motivo: str


Detector = Callable[[Transacao], IndicioDeAposta | None]

DetectorDeContrapartes = Callable[[Sequence[Transacao]], frozenset[UUID]]
"""Olha um conjunto de lançamentos e devolve os que vão para a mesma contraparte com jeito de aposta."""


VERSAO_DO_DETECTOR = "detector-apostas"


@dataclass(frozen=True)
class MesDeApostas:
    mes: str
    apostado_centavos: int
    premios_centavos: int

    @property
    def perda_centavos(self) -> int:
        return self.apostado_centavos - self.premios_centavos


@dataclass(frozen=True)
class ResumoDeApostas:
    desde: date
    ate: date
    quantidade: int
    apostado_centavos: int
    premios_centavos: int
    renda_centavos: int
    com_horario: int
    """Quantas apostas têm hora registrada: extratos em CSV e alguns bancos só informam o dia."""
    noturnas: int
    noturnas_centavos: int
    apos_receber: int
    apos_receber_centavos: int
    risco_centavos: int
    """Enviado de madrugada ou logo depois de receber, sem contar a mesma aposta duas vezes."""
    meses: tuple[MesDeApostas, ...]
    dias_desde_a_ultima: int | None
    operadoras: tuple[str, ...]
    transacoes: tuple[Transacao, ...]
    dias_da_semana: tuple[DiaDaSemana, ...] = ()
    """Só os dias em que houve aposta, do maior valor para o menor."""
    depois_da_proibicao: int = 0
    depois_da_proibicao_centavos: int = 0
    versao_modelo: str = VERSAO_DO_DETECTOR

    @property
    def perda_liquida_centavos(self) -> int:
        return self.apostado_centavos - self.premios_centavos

    @property
    def percentual_da_renda(self) -> Decimal | None:
        if not self.renda_centavos:
            return None
        valor = Decimal(self.perda_liquida_centavos * 100) / self.renda_centavos
        return valor.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        return (
            Entrada("Período", f"{self.desde:%d/%m/%Y} a {self.ate:%d/%m/%Y}"),
            Entrada(f"Enviado para apostas ({self.quantidade} lançamentos)", reais(self.apostado_centavos)),
            Entrada("Prêmios recebidos", reais(self.premios_centavos)),
            Entrada("Perda líquida = enviado − prêmios", reais(self.perda_liquida_centavos)),
            Entrada("Renda no período", reais(self.renda_centavos)),
            Entrada(
                f"Enviado desde {INICIO_DA_PROIBICAO:%d/%m/%Y} ({self.depois_da_proibicao} lançamentos)",
                reais(self.depois_da_proibicao_centavos),
            ),
        )


def e_aposta(transacao: Transacao, detector: Detector) -> IndicioDeAposta | None:
    """A correção da pessoa vence (RF10). Sem ela, vale a categoria do modelo ou o detector."""
    corrigida = transacao.origem_categoria == OrigemCategoria.PESSOA
    marcada = transacao.categoria == Categoria.APOSTAS_BETS
    if corrigida and not marcada:
        return None
    indicio = detector(transacao)
    if marcada:
        if indicio is None and _so_pela_regra_de_base(transacao):
            return None  # marcada por pedaço do nome (versões antigas da regra de base), sem nenhum outro indício
        return indicio or IndicioDeAposta(None, "Categoria de apostas")
    return indicio


def _so_pela_regra_de_base(transacao: Transacao) -> bool:
    """A categoria veio da regra de base do classificador, que já casou nome próprio e palavra comum com "BET"."""
    versao = transacao.versao_modelo or ""
    return transacao.origem_categoria == OrigemCategoria.MODELO and versao.startswith("regras-")


def _versao_do_detector(detector: object) -> str:
    versao = getattr(detector, "versao_modelo", None)
    return versao if isinstance(versao, str) and versao else VERSAO_DO_DETECTOR


def marcar_aposta(transacao: Transacao, detector: Detector) -> Transacao:
    """A saída que o detector reconhece entra em apostas, mesmo que o modelo tenha dito outra categoria.

    Assim o Raio-X e o resumo não chamam de "Compras" o que o Guardião mostra como aposta.
    """
    if transacao.valor_centavos >= 0 or detector(transacao) is None:
        return transacao
    return _como_aposta(transacao, _versao_do_detector(detector))


def marcar_contrapartes_de_aposta(
    transacoes: Sequence[Transacao], detector: DetectorDeContrapartes
) -> list[Transacao]:
    """O envio, e o prêmio devolvido, que o detector aponta entram em apostas, salvo se a pessoa já corrigiu."""
    ids = detector(transacoes)
    versao = _versao_do_detector(detector)
    return [
        _como_aposta(t, versao) if t.id in ids and t.origem_categoria != OrigemCategoria.PESSOA else t
        for t in transacoes
    ]


def _como_aposta(transacao: Transacao, versao_modelo: str = VERSAO_DO_DETECTOR) -> Transacao:
    if transacao.categoria == Categoria.APOSTAS_BETS:
        return transacao
    return replace(
        transacao,
        categoria=Categoria.APOSTAS_BETS,
        essencial=False,
        confianca_categoria=None,
        versao_modelo=versao_modelo,
    )


def horario_conhecido(momento: datetime) -> bool:
    local = momento.astimezone(FUSO_DA_PESSOA)
    return (local.hour, local.minute, local.second) != (0, 0, 0)


def a_noite(momento: datetime) -> bool:
    hora = momento.astimezone(FUSO_DA_PESSOA).hour
    return horario_conhecido(momento) and (hora >= NOITE_COMECA or hora < NOITE_TERMINA)


def resumir(transacoes: Sequence[Transacao], detector: Detector, desde: date, ate: date) -> ResumoDeApostas:
    def no_periodo(t: Transacao) -> bool:
        return desde <= _dia(t.data_hora) <= ate

    do_periodo = [t for t in transacoes if no_periodo(t)]
    achadas = [(t, indicio) for t in do_periodo if (indicio := e_aposta(t, detector))]
    ids = {t.id for t, _ in achadas}
    apostas = [t for t, _ in achadas]
    saidas = [t for t in apostas if t.valor_centavos < 0]
    entradas_de_renda = [
        t.data_hora for t in do_periodo if t.categoria == Categoria.RENDA and t.valor_centavos > 0 and t.id not in ids
    ]
    noturnas = [t for t in saidas if a_noite(t.data_hora)]
    pos_renda = [
        t for t in saidas if any(timedelta(0) <= t.data_hora - r <= JANELA_POS_RENDA for r in entradas_de_renda)
    ]

    por_mes: dict[str, list[int]] = {}
    for t in apostas:
        apostado, premios = por_mes.setdefault(t.mes, [0, 0])
        por_mes[t.mes] = [apostado + max(0, -t.valor_centavos), premios + max(0, t.valor_centavos)]

    proibidas = [t for t in saidas if _dia(t.data_hora) >= INICIO_DA_PROIBICAO]
    ultima = max((_dia(t.data_hora) for t in saidas), default=None)
    return ResumoDeApostas(
        desde=desde,
        ate=ate,
        quantidade=len(saidas),
        apostado_centavos=-sum(t.valor_centavos for t in saidas),
        premios_centavos=sum(t.valor_centavos for t in apostas if t.valor_centavos > 0),
        renda_centavos=sum(
            t.valor_centavos for t in do_periodo if t.categoria == Categoria.RENDA and t.id not in ids
            and t.valor_centavos > 0
        ),
        com_horario=sum(horario_conhecido(t.data_hora) for t in saidas),
        noturnas=len(noturnas),
        noturnas_centavos=-sum(t.valor_centavos for t in noturnas),
        apos_receber=len(pos_renda),
        apos_receber_centavos=-sum(t.valor_centavos for t in pos_renda),
        risco_centavos=-sum({t.id: t.valor_centavos for t in (*noturnas, *pos_renda)}.values()),
        meses=tuple(MesDeApostas(m, a, p) for m, (a, p) in sorted(por_mes.items())),
        dias_desde_a_ultima=(ate - ultima).days if ultima else None,
        operadoras=tuple(sorted({i.operadora for _, i in achadas if i.operadora})),
        transacoes=tuple(sorted(apostas, key=lambda t: t.data_hora, reverse=True)),
        dias_da_semana=por_dia_da_semana((_dia(t.data_hora), -t.valor_centavos) for t in saidas),
        depois_da_proibicao=len(proibidas),
        depois_da_proibicao_centavos=-sum(t.valor_centavos for t in proibidas),
        versao_modelo=_versao_do_detector(detector),
    )


def _dia(momento: datetime) -> date:
    return momento.astimezone(FUSO_DA_PESSOA).date()

