"""Plano de pagamento: Avalanche ou Bola de Neve, sem tocar no Mínimo Existencial (RF06).

Simulação mês a mês em centavos. Cada mês: os juros entram em cada dívida; a folga paga primeiro as
parcelas, na ordem do plano, e o que sobrar adianta a dívida da vez. Nada além da folga é gasto.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.divida import ORIENTACAO_INFORMAL, DividaAnalisada, Modalidade
from pandora_api.dominio.orcamento import Orcamento

MESES_NO_MAXIMO = 360


class Metodo(StrEnum):
    AVALANCHE = "avalanche"
    BOLA_DE_NEVE = "bola_de_neve"


@dataclass(frozen=True)
class Simulacao:
    quita: bool
    """Falso quando a folga não paga as dívidas em 30 anos."""
    meses: int | None
    juros_centavos: int | None
    primeiro_mes: dict[UUID, int]
    """Quanto vai para cada dívida no primeiro mês."""
    primeiros_pagamentos: dict[UUID, tuple[tuple[int, int], ...]] = field(default_factory=dict)
    """(mês, valor) dos dois primeiros pagamentos de cada dívida."""


@dataclass(frozen=True)
class ItemDoPlano:
    posicao: int
    divida_id: UUID
    motivo: str
    pagamento_primeiro_mes_centavos: int


@dataclass(frozen=True)
class PlanoCalculado:
    metodo: Metodo
    minimo_existencial_centavos: int
    folga_mensal_centavos: int
    total_dividas_centavos: int
    soma_parcelas_centavos: int
    deficit_vital_centavos: int
    requer_repactuacao: bool
    ordem: tuple[ItemDoPlano, ...]
    simulacao: Simulacao
    outro_metodo: Metodo
    outra_simulacao: Simulacao
    alertas: tuple[str, ...]
    entradas: tuple[Entrada, ...]


def ordenar(dividas: Sequence[DividaAnalisada], metodo: Metodo) -> list[DividaAnalisada]:
    """Serviço essencial atrasado vem antes de tudo (risco de corte). Depois, a regra do método."""

    def chave(a: DividaAnalisada):
        urgente = not (a.divida.servico_essencial and a.divida.dias_atraso > 0)
        juros, saldo = -_taxa_que_ainda_corre(a), a.divida.saldo_centavos
        regra = (juros, saldo) if metodo == Metodo.AVALANCHE else (saldo, juros)
        return (urgente, *regra, a.divida.credor, str(a.divida.id))

    return sorted(dividas, key=chave)


def margem_de_juros(a: DividaAnalisada) -> int | None:
    """Lei 14.690/2023: quanto de juros o rotativo ainda pode somar. `None` fora do rotativo."""
    if a.divida.modalidade != Modalidade.ROTATIVO_CARTAO:
        return None
    original = a.divida.saldo_original_centavos or a.divida.saldo_centavos
    return max(0, 2 * original - a.divida.saldo_centavos)


def _taxa_que_ainda_corre(a: DividaAnalisada) -> Decimal:
    """No teto, a dívida não cresce mais: adiantar outra economiza mais."""
    return Decimal(0) if margem_de_juros(a) == 0 else a.taxa_mensal


def simular(ordem: Sequence[DividaAnalisada], folga: int) -> Simulacao:
    saldos = {a.divida.id: a.divida.saldo_centavos for a in ordem}
    # Lei 14.690/2023: no rotativo, os juros somados não passam do valor original.
    margens = {a.divida.id: margem for a in ordem if (margem := margem_de_juros(a)) is not None}
    juros_total = 0
    primeiro_mes: dict[UUID, int] = {a.divida.id: 0 for a in ordem}
    primeiros: dict[UUID, tuple[tuple[int, int], ...]] = {}
    if not any(saldos.values()):
        return Simulacao(True, 0, 0, primeiro_mes)
    if folga <= 0:
        return Simulacao(False, None, None, primeiro_mes)

    for mes in range(1, MESES_NO_MAXIMO + 1):
        for a in ordem:
            i = a.divida.id
            if not saldos[i]:
                continue
            juros = arredondar_centavos(Decimal(saldos[i]) * a.taxa_mensal)
            if i in margens:
                juros = min(juros, margens[i])
                margens[i] -= juros
            saldos[i] += juros
            juros_total += juros
        restante = folga
        pagos_no_mes = dict.fromkeys(saldos, 0)
        # Primeiro as parcelas contratadas, na ordem; depois o que sobrar adianta a dívida da vez.
        for adiantando in (False, True):
            for a in ordem:
                i = a.divida.id
                if adiantando:
                    quanto = saldos[i]
                else:
                    quanto = min(saldos[i], a.divida.parcela_mensal_centavos or 0)
                pago = min(quanto, restante)
                saldos[i] -= pago
                restante -= pago
                pagos_no_mes[i] += pago
        if mes == 1:
            primeiro_mes = pagos_no_mes
        for i, pago in pagos_no_mes.items():
            if pago and len(primeiros.get(i, ())) < 2:
                primeiros[i] = (*primeiros.get(i, ()), (mes, pago))
        if not any(saldos.values()):
            return Simulacao(True, mes, juros_total, primeiro_mes, primeiros)
    return Simulacao(False, None, None, primeiro_mes, primeiros)


def pago_em_informais(dividas: Sequence[DividaAnalisada]) -> int:
    """O que a pessoa paga hoje por mês em empréstimos informais. O plano não mexe nesse dinheiro."""
    return sum(
        a.divida.parcela_mensal_centavos or 0
        for a in dividas
        if a.divida.modalidade == Modalidade.INFORMAL and a.divida.saldo_centavos > 0
    )


def montar_plano(dividas: Sequence[DividaAnalisada], orcamento: Orcamento, metodo: Metodo) -> PlanoCalculado:
    """Empréstimo informal não entra na ordem: o app não manda pagar mais, nem parar de pagar."""
    abertas = [a for a in dividas if a.divida.saldo_centavos > 0]
    ativas = [a for a in abertas if a.divida.modalidade != Modalidade.INFORMAL]
    reservado = pago_em_informais(abertas)
    folga = max(0, orcamento.folga_centavos - reservado)
    deficit = max(0, -orcamento.folga_centavos)
    parcelas = sum(a.divida.parcela_mensal_centavos or 0 for a in ativas)
    outro = Metodo.BOLA_DE_NEVE if metodo == Metodo.AVALANCHE else Metodo.AVALANCHE

    ordem = ordenar(ativas, metodo)
    simulacao = simular(ordem, folga)
    outra = simular(ordenar(ativas, outro), folga)
    requer = bool(ativas) and (deficit > 0 or parcelas > folga or not simulacao.quita)

    alertas: list[str] = []
    if deficit:
        alertas.append(
            f"Os gastos essenciais passam da renda em {reais(deficit)}. O Mínimo Existencial fica protegido: "
            "procure a repactuação das dívidas (Lei 14.181/2021)."
        )
    elif parcelas > folga and ativas:
        alertas.append(
            f"As parcelas ({reais(parcelas)}) passam da folga ({reais(folga)}). Dá para pedir a repactuação "
            "global das dívidas (Lei 14.181/2021) no Procon, na Defensoria ou no CEJUSC."
        )
    elif not simulacao.quita and ativas:
        alertas.append("Com esta folga os juros crescem mais rápido que os pagamentos. Procure a repactuação.")
    if any(a.divida.cet_anual is None for a in ativas):
        alertas.append("Há dívidas sem taxa informada: o resultado é uma estimativa.")
    if len(abertas) > len(ativas):
        pago = f" Os {reais(reservado)} que você paga nele por mês ficaram separados." if reservado else ""
        alertas.append(f"O empréstimo informal não entra no plano.{pago} {ORIENTACAO_INFORMAL}")

    itens = tuple(
        ItemDoPlano(posicao, a.divida.id, _motivo(a, metodo), simulacao.primeiro_mes[a.divida.id])
        for posicao, a in enumerate(ordem, start=1)
    )
    total = sum(a.divida.saldo_centavos for a in abertas)
    separado = (Entrada("Separado para o empréstimo informal", reais(reservado)),) if reservado else ()
    entradas = (
        *orcamento.entradas,
        *separado,
        Entrada("Total das dívidas", reais(total)),
        Entrada("Parcelas contratadas por mês", reais(parcelas)),
    )
    return PlanoCalculado(
        metodo,
        orcamento.minimo_existencial_centavos,
        folga,
        total,
        parcelas,
        deficit,
        requer,
        itens,
        simulacao,
        outro,
        outra,
        tuple(alertas),
        entradas,
    )


def _motivo(a: DividaAnalisada, metodo: Metodo) -> str:
    if a.divida.servico_essencial and a.divida.dias_atraso > 0:
        return "Serviço essencial em atraso: evita o corte"
    if metodo == Metodo.AVALANCHE:
        if margem_de_juros(a) == 0:
            return "Já está no teto de juros do rotativo (Lei 14.690/2023): não deve crescer mais"
        return "Maior custo total (CET) entre as que faltam" if a.taxa_mensal else "Sem juros informados"
    return "Menor saldo entre as que faltam"
