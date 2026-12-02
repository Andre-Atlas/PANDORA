"""Raio-X do cheque especial (RF02, RF10): o saldo de cada dia, sem o limite somado, e quanto o vermelho custa.

O extrato diz o que entrou e saiu; o saldo de cada dia é refeito de trás para a frente, partindo do saldo que a
pessoa informa. Os juros são uma estimativa por dia (taxa do mês ÷ 30) sobre o que ficou negativo no fim do dia.
O IOF é estimado à parte (Decreto 6.306/2007: 0,0082% ao dia sobre o saldo devedor e 0,38% sobre o que o vermelho
cresceu); o que o banco cobrou, quando aparece no extrato, também é mostrado.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.divida import TETO_MENSAL_CHEQUE_ESPECIAL
from pandora_api.dominio.encargos import e_encargo
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.previsao import movimentos_de_caixa
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Transacao

CODIGO_SGS = "25463"
HISTORICO_MINIMO_DIAS = 28
DIAS_SEM_LANCAMENTO_PARA_AVISAR = 3
_DO_CHEQUE_ESPECIAL = re.compile(r"CH(?:EQUE|Q)?\.?\s*ESP|\bLIS\b|LIMITE DA CONTA", re.IGNORECASE)
_CEM = Decimal(100)
_DIAS_DO_MES = Decimal(30)
IOF_DIARIO_PERCENTUAL = Decimal("0.0082")
IOF_ADICIONAL_PERCENTUAL = Decimal("0.38")


@dataclass(frozen=True)
class ContaDoExtrato:
    conta_id: str
    nome: str
    lancamentos: int
    ultimo: date
    cobrancas_do_cheque: int
    """Quantos lançamentos são juros, IOF ou tarifa do cheque especial."""


@dataclass(frozen=True)
class TaxaDoCheque:
    mensal_percentual: Decimal
    origem: str
    """"sua_divida" (informada pela pessoa) ou "media_bcb"."""
    referencia: date | None = None
    """Data do dado do Banco Central, quando a origem é a média."""


@dataclass(frozen=True)
class SaldoDoDia:
    data: date
    saldo_centavos: int


@dataclass(frozen=True)
class MesNoVermelho:
    mes: str
    dias: int
    dias_no_vermelho: int
    pior_saldo_centavos: int
    juros_centavos: int | None
    completo: bool
    """O extrato cobre o mês inteiro."""


@dataclass(frozen=True)
class CustoDoVermelho:
    no_periodo_centavos: int
    por_mes_centavos: int
    por_ano_centavos: int
    por_dia_no_vermelho_centavos: int
    iof_no_periodo_centavos: int = 0
    iof_por_ano_centavos: int = 0


@dataclass(frozen=True)
class RaioXDoCheque:
    conta_id: str
    desde: date
    ate: date
    dias: tuple[SaldoDoDia, ...]
    meses: tuple[MesNoVermelho, ...]
    dias_no_vermelho: int
    taxa: TaxaDoCheque | None
    custo: CustoDoVermelho | None
    media_bcb: TaxaDoCheque | None
    custo_na_media_por_ano_centavos: int | None
    acima_do_teto: bool
    cobrado_no_extrato_centavos: int
    """Juros, IOF e tarifas do cheque especial que aparecem nos lançamentos do período."""
    volta_ao_azul_dia: int | None
    volta_ao_vermelho_dia: int | None
    observacoes: tuple[str, ...]
    entradas: tuple[Entrada, ...]

    @property
    def mes_de_referencia(self) -> MesNoVermelho | None:
        """O último mês que o extrato cobre inteiro."""
        return next((m for m in reversed(self.meses) if m.completo), None)


@dataclass(frozen=True)
class SituacaoDoCheque:
    contas: tuple[ContaDoExtrato, ...]
    conta_id: str
    saldo_do_perfil: bool
    """O saldo usado foi o guardado no perfil, não um informado neste pedido."""
    analise: RaioXDoCheque | None
    """`None` enquanto a pessoa não informa o saldo da conta."""


def _dia(t: Transacao) -> date:
    return t.data_hora.astimezone(FUSO_DA_PESSOA).date()


def contas_do_extrato(transacoes: Sequence[Transacao], hoje: date) -> tuple[ContaDoExtrato, ...]:
    """As contas (fora cartão), a do cheque especial primeiro e depois a com mais lançamentos."""
    por_conta: dict[str, list[Transacao]] = {}
    for t in movimentos_de_caixa(transacoes):
        if _dia(t) <= hoje:
            por_conta.setdefault(t.conta_id, []).append(t)

    nomes = _nomes(sorted(por_conta))
    contas = (
        ContaDoExtrato(
            conta_id, nomes[conta_id], len(itens), max(map(_dia, itens)), sum(map(_cobranca_do_cheque, itens))
        )
        for conta_id, itens in por_conta.items()
    )
    return tuple(sorted(contas, key=lambda c: (-c.cobrancas_do_cheque, -c.lancamentos, c.conta_id)))


def _nomes(contas: Sequence[str]) -> dict[str, str]:
    """O identificador do banco conectado não diz nada para a pessoa: vira um número estável."""
    conectadas = [c for c in contas if c.startswith("openfinance:")]
    nomes = {c: f"Conta conectada {n}" for n, c in enumerate(conectadas, start=1)}
    for conta in contas:
        if conta == "principal":
            nomes[conta] = "Extratos enviados"
        elif conta.startswith("ofx-"):
            nomes[conta] = f"Arquivo OFX {conta[-4:]}"
        else:
            nomes.setdefault(conta, conta)
    return nomes


def _cobranca_do_cheque(t: Transacao) -> bool:
    return e_encargo(t) and bool(_DO_CHEQUE_ESPECIAL.search(t.descricao_mascarada))


def analisar_cheque(
    transacoes: Sequence[Transacao],
    conta_id: str,
    saldo_atual_centavos: int,
    meses: int,
    hoje: date,
    taxa: TaxaDoCheque | None,
    media_bcb: TaxaDoCheque | None,
) -> RaioXDoCheque:
    da_conta = [t for t in movimentos_de_caixa(transacoes) if t.conta_id == conta_id and _dia(t) <= hoje]
    if not da_conta:
        raise DadosInsuficientes("Não há lançamentos dessa conta. Envie um extrato ou conecte o banco.")
    primeiro, ate = min(map(_dia, da_conta)), max(map(_dia, da_conta))
    desde = max(primeiro, ate - timedelta(days=365 * meses // 12 - 1))
    quantos = (ate - desde).days + 1
    if quantos < HISTORICO_MINIMO_DIAS:
        raise DadosInsuficientes(
            f"São precisos pelo menos {HISTORICO_MINIMO_DIAS} dias de extrato dessa conta para o raio-x."
        )

    movimento: dict[date, int] = {}
    for t in da_conta:
        movimento[_dia(t)] = movimento.get(_dia(t), 0) + t.valor_centavos
    saldo = saldo_atual_centavos
    de_tras_para_a_frente = []
    for passo in range(quantos):
        dia = ate - timedelta(days=passo)
        de_tras_para_a_frente.append(SaldoDoDia(dia, saldo))
        saldo -= movimento.get(dia, 0)
    dias = tuple(reversed(de_tras_para_a_frente))

    por_mes: dict[str, list[SaldoDoDia]] = {}
    for d in dias:
        por_mes.setdefault(f"{d.data:%Y-%m}", []).append(d)
    linhas = tuple(
        MesNoVermelho(
            mes,
            len(itens),
            sum(d.saldo_centavos < 0 for d in itens),
            min(d.saldo_centavos for d in itens),
            _juros(itens, taxa),
            itens[0].data.day == 1 and (itens[-1].data + timedelta(days=1)).day == 1,
        )
        for mes, itens in por_mes.items()
    )

    vermelhos = sum(d.saldo_centavos < 0 for d in dias)
    custo = None
    if taxa is not None:
        exato = _juros_exatos(dias, taxa)
        iof = _iof_exato(dias)
        custo = CustoDoVermelho(
            arredondar_centavos(exato),
            arredondar_centavos(exato * _DIAS_DO_MES / quantos),
            arredondar_centavos(exato * 365 / quantos),
            arredondar_centavos(exato / vermelhos) if vermelhos else 0,
            arredondar_centavos(iof),
            arredondar_centavos(iof * 365 / quantos),
        )
    na_media = None
    if media_bcb is not None:
        na_media = arredondar_centavos(_juros_exatos(dias, media_bcb) * 365 / quantos)
    cobrado = -sum(t.valor_centavos for t in da_conta if desde <= _dia(t) and _cobranca_do_cheque(t))

    observacoes = [
        "O saldo de cada dia foi refeito a partir do saldo que você informou. Se faltar algum lançamento no "
        "extrato, ele sai diferente do que o banco mostra.",
        "Os juros são uma estimativa por dia sobre o que ficou negativo. O IOF é estimado com as alíquotas do "
        "Decreto 6.306/2007 (0,0082% ao dia e 0,38% sobre o que o vermelho cresceu), sem o teto de 365 dias.",
    ]
    if (hoje - ate).days > DIAS_SEM_LANCAMENTO_PARA_AVISAR:
        observacoes.append(
            f"O último lançamento é de {ate:%d/%m/%Y}: a conta considera que nada entrou nem saiu depois disso."
        )
    if quantos < 365 * meses // 12:
        observacoes.append(f"O extrato cobre {quantos} dias. O valor por ano repete o ritmo desse período.")
    if taxa is None:
        observacoes.append("Sem a taxa do seu contrato nem a média do Banco Central, não dá para estimar os juros.")
    elif taxa.origem == "media_bcb":
        observacoes.append(
            "Usei a média do Banco Central. Cadastre o cheque especial nas dívidas com a sua taxa para a conta "
            "ficar certa."
        )

    entradas = [
        Entrada("Saldo informado hoje", reais(saldo_atual_centavos)),
        Entrada("Período", f"{desde:%d/%m/%Y} a {ate:%d/%m/%Y} ({quantos} dias)"),
        Entrada("Dias que terminaram negativos", str(vermelhos)),
    ]
    if taxa is not None and custo is not None:
        entradas.append(Entrada("Taxa usada", f"{_porcento(taxa.mensal_percentual)} ao mês"))
        entradas.append(
            Entrada("IOF do período = 0,0082% ao dia + 0,38% do que cresceu", reais(custo.iof_no_periodo_centavos))
        )
        entradas.append(
            Entrada("Juros do período = soma dos saldos negativos × taxa ÷ 30", reais(custo.no_periodo_centavos))
        )

    return RaioXDoCheque(
        conta_id,
        desde,
        ate,
        dias,
        linhas,
        vermelhos,
        taxa,
        custo,
        media_bcb,
        na_media,
        taxa is not None and taxa.mensal_percentual > TETO_MENSAL_CHEQUE_ESPECIAL + Decimal("0.005"),
        cobrado,
        _dia_tipico(dias, para_o_vermelho=False),
        _dia_tipico(dias, para_o_vermelho=True),
        tuple(observacoes),
        tuple(entradas),
    )


def _juros_exatos(dias: Sequence[SaldoDoDia], taxa: TaxaDoCheque) -> Decimal:
    negativos = sum(-d.saldo_centavos for d in dias if d.saldo_centavos < 0)
    return Decimal(negativos) * taxa.mensal_percentual / _CEM / _DIAS_DO_MES


def _iof_exato(dias: Sequence[SaldoDoDia]) -> Decimal:
    """IOF do período: a diária sobre o saldo devedor de cada dia e a adicional sobre o que o vermelho cresceu."""
    negativos = sum(-d.saldo_centavos for d in dias if d.saldo_centavos < 0)
    cresceu, antes = 0, 0
    for d in dias:
        devedor = max(-d.saldo_centavos, 0)
        cresceu += max(devedor - antes, 0)
        antes = devedor
    return (Decimal(negativos) * IOF_DIARIO_PERCENTUAL + Decimal(cresceu) * IOF_ADICIONAL_PERCENTUAL) / _CEM


def _juros(dias: Sequence[SaldoDoDia], taxa: TaxaDoCheque | None) -> int | None:
    return None if taxa is None else arredondar_centavos(_juros_exatos(dias, taxa))


def _dia_tipico(dias: Sequence[SaldoDoDia], *, para_o_vermelho: bool) -> int | None:
    """O dia do mês em que a conta costuma virar. Com menos de duas viradas, não há costume."""
    viradas = sorted(
        atual.data.day
        for antes, atual in zip(dias, dias[1:], strict=False)
        if (antes.saldo_centavos < 0) != (atual.saldo_centavos < 0)
        and (atual.saldo_centavos < 0) == para_o_vermelho
    )
    return viradas[(len(viradas) - 1) // 2] if len(viradas) >= 2 else None


def _porcento(valor: Decimal) -> str:
    return f"{valor.quantize(Decimal('0.01')):f}".replace(".", ",") + "%"
