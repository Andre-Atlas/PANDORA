"""Plano de Saída do Vermelho (RF13): o saldo previsto dia a dia, quando ele fica negativo e o que adiar.

A previsão é a mesma da tela de Metas, feita conta por conta e somada ao saldo informado. Cada mudança de data é
testada sozinha e só é sugerida se diminuir o que fica negativo. Pagar mais cedo, mesmo logo depois do salário,
deixa o saldo negativo por mais tempo: quando é o caso, a resposta mostra quanto custaria.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.cheque_especial import ContaDoExtrato, TaxaDoCheque
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.encargos import e_encargo
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.previsao import (
    HISTORICO_MINIMO_DIAS,
    Recorrente,
    chave_da_recorrencia,
    movimentos_de_caixa,
    prever,
)
from pandora_api.dominio.transacao import Categoria, FormaPagamento, Transacao

HORIZONTE_DIAS = 45
AVISAR_COM_DIAS = 5
DIAS_DEPOIS_DO_SALARIO = 5
ESPERA_MAXIMA_DIAS = 15
ENTRADA_QUE_CONTA_CENTAVOS = 20_000
"""Entradas menores que isto não servem de data para adiar um pagamento."""
COMPRA_GRANDE_CENTAVOS = 20_000
ECONOMIA_MINIMA_CENTAVOS = 100
SUGESTOES = 3

_NAO_MUDA = re.compile(r"CONSIGNAD|EMPRESTIMO|FINANCIAMENTO|CONSORCIO|IMPOSTO|PENSAO", re.IGNORECASE)
_FATURA = re.compile(r"\bFATURA\b", re.IGNORECASE)
_VENCE = (FormaPagamento.BOLETO, FormaPagamento.DEBITO_AUTOMATICO)
_CONTAS_DA_CASA = (Categoria.MORADIA, Categoria.EDUCACAO, Categoria.UTILIDADES)
_COMPRAS = (Categoria.ALIMENTACAO, Categoria.COMPRAS_IMPULSO, Categoria.LAZER, Categoria.PET)
_FORA = (Categoria.APOSTAS_BETS, Categoria.FRAUDE_SUSPEITA, Categoria.INVESTIMENTO)


class TipoDeMudanca(StrEnum):
    ADIAR_COMPRA = "adiar_compra"
    MUDAR_VENCIMENTO = "mudar_vencimento"


@dataclass(frozen=True)
class Movimento:
    descricao: str
    valor_centavos: int


@dataclass(frozen=True)
class DiaDoCalendario:
    data: date
    saldo_centavos: int
    movimentos: tuple[Movimento, ...]
    """Só os lançamentos que se repetem; o resto do dinheiro entra no saldo pela média."""


@dataclass(frozen=True)
class ProximoVermelho:
    data: date
    falta_centavos: int
    """O pior saldo até voltar ao positivo, sem o sinal."""
    volta_ao_azul: date | None
    em_dias: int
    avisar: bool


@dataclass(frozen=True)
class Mudanca:
    tipo: TipoDeMudanca
    descricao: str
    valor_centavos: int
    de: date
    para: date
    """Primeira data nova."""
    entrada: str
    """O que entra na data nova."""
    economia_centavos: int | None
    """Juros a menos no período; `None` sem a taxa."""
    dias_a_menos: int


@dataclass(frozen=True)
class Antecipacao:
    """Passar as contas para logo depois do salário, pagando mais cedo, quando isso custa mais."""

    descricoes: tuple[str, ...]
    ate_dia: int
    juros_a_mais_centavos: int | None
    dias_a_mais: int


@dataclass(frozen=True)
class Resumo:
    dias_no_vermelho: int
    juros_centavos: int | None


@dataclass(frozen=True)
class Calendario:
    dias: tuple[DiaDoCalendario, ...]
    saldo_inicial_centavos: int
    situacao: Resumo
    pior_saldo_centavos: int
    volta_ao_azul: date | None
    """Só quando a pessoa começa no vermelho."""
    proximo_vermelho: ProximoVermelho | None
    mudancas: tuple[Mudanca, ...]
    com_as_mudancas: Resumo | None
    antecipacao: Antecipacao | None
    taxa: TaxaDoCheque | None
    contas: tuple[str, ...]
    """Contas que entraram na previsão."""
    observacoes: tuple[str, ...]
    entradas: tuple[Entrada, ...]


@dataclass(frozen=True)
class SituacaoDoCalendario:
    contas: tuple[ContaDoExtrato, ...]
    saldo_do_perfil: bool
    calendario: Calendario | None
    """`None` enquanto a pessoa não informa o saldo."""


@dataclass(frozen=True)
class _Repetido:
    recorrente: Recorrente
    mudanca: TipoDeMudanca | None


def montar_calendario(
    transacoes: Sequence[Transacao],
    contas: Sequence[ContaDoExtrato],
    saldo_centavos: int,
    hoje: date,
    taxa: TaxaDoCheque | None,
) -> Calendario:
    """`transacoes` é o histórico da pessoa; só as `contas` pedidas entram."""
    movimentos = movimentos_de_caixa(transacoes)
    liquido = [0] * HORIZONTE_DIAS
    repetidos: list[_Repetido] = []
    usadas, de_fora = [], []
    for conta in contas:
        da_conta = [t for t in movimentos if t.conta_id == conta.conta_id]
        previsao = prever(da_conta, hoje, HORIZONTE_DIAS, 0)
        if previsao is None:
            de_fora.append(conta.nome)
            continue
        usadas.append(conta.nome)
        for i, dia in enumerate(previsao.dias):
            liquido[i] += dia.entradas_centavos - dia.saidas_centavos
        # O lançamento mais recente de cada descrição diz a forma de pagamento e a categoria.
        ultimo = {chave_da_recorrencia(t): t for t in sorted(da_conta, key=lambda t: t.data_hora)}
        repetidos += [
            _Repetido(r, _o_que_da_para_mudar(r, ultimo[(r.valor_centavos > 0, r.descricao)]))
            for r in previsao.recorrentes
        ]
    if not usadas:
        raise DadosInsuficientes(
            f"A previsão precisa de pelo menos {HISTORICO_MINIMO_DIAS} dias de lançamentos. "
            "Envie extratos de mais meses ou conecte o banco."
        )

    datas = [hoje + timedelta(days=i) for i in range(HORIZONTE_DIAS)]
    saldos, saldo = [], saldo_centavos
    for valor in liquido:
        saldo += valor
        saldos.append(saldo)

    entradas_de_dinheiro = sorted(
        (quando, e.recorrente.descricao)
        for e in repetidos
        if e.recorrente.valor_centavos >= ENTRADA_QUE_CONTA_CENTAVOS
        for quando in e.recorrente.proximas
    )
    candidatas = [
        achada
        for e in repetidos
        if e.mudanca is not None
        and (achada := _melhor_mudanca(e, datas, saldos, entradas_de_dinheiro, taxa)) is not None
    ]
    candidatas.sort(key=lambda c: (-c[0], c[1].de, c[1].descricao))
    # A compra que ajuda mais tem lugar garantido: adiar não depende de ninguém.
    compra = next((c for c in candidatas if c[1].tipo == TipoDeMudanca.ADIAR_COMPRA), None)
    outras = [c for c in candidatas if c is not compra]
    escolhidas = sorted(
        outras[: SUGESTOES - (compra is not None)] + ([compra] if compra else []),
        key=lambda c: (-c[0], c[1].de, c[1].descricao),
    )
    juntas = saldos
    for _, _, trocas in escolhidas:
        juntas = _com_as_datas(juntas, datas, trocas)

    dias = tuple(
        DiaDoCalendario(
            quando,
            saldos[i],
            tuple(
                Movimento(e.recorrente.descricao, e.recorrente.valor_centavos)
                for e in repetidos
                if quando in e.recorrente.proximas
            ),
        )
        for i, quando in enumerate(datas)
    )
    situacao = _resumo(saldos, taxa)
    observacoes = [
        "A previsão repete o que costuma acontecer. Uma compra ou entrada diferente muda a conta.",
        "Mudar um vencimento depende da empresa, e a primeira cobrança na data nova pode vir com os dias a mais. "
        "Não pague com atraso para seguir o calendário: multa e juros do atraso custam mais.",
        "Os juros são uma estimativa por dia sobre o que ficar negativo. O IOF não entra na conta.",
    ]
    if len(usadas) > 1:
        observacoes.append(
            "Somei as contas: a conta vale se o dinheiro passar de uma para a outra no mesmo dia. O banco cobra juros "
            "na conta que ficar negativa."
        )
    observacoes += [f"A conta {nome} tem pouco histórico e ficou de fora." for nome in de_fora]
    if taxa is None:
        observacoes.append("Sem a taxa do seu contrato nem a média do Banco Central, mostro só os dias negativos.")
    registro = [
        Entrada("Saldo informado hoje", reais(saldo_centavos)),
        Entrada("Contas somadas", ", ".join(usadas)),
        Entrada("Dias previstos", str(HORIZONTE_DIAS)),
        Entrada("Lançamentos que se repetem", str(len(repetidos))),
    ]
    if taxa is not None:
        registro.append(Entrada("Taxa usada", f"{taxa.mensal_percentual:.2f}% ao mês".replace(".", ",")))
        registro.append(Entrada("Juros = soma dos saldos negativos × taxa ÷ 30", reais(situacao.juros_centavos or 0)))

    return Calendario(
        dias,
        saldo_centavos,
        situacao,
        min(saldos),
        next((d for d, s in zip(datas, saldos, strict=True) if s >= 0), None) if saldo_centavos < 0 else None,
        _proximo_vermelho(datas, saldos, saldo_centavos),
        tuple(mudanca for _, mudanca, _ in escolhidas),
        _resumo(juntas, taxa) if escolhidas else None,
        _antecipacao(repetidos, datas, saldos, taxa),
        taxa,
        tuple(usadas),
        tuple(observacoes),
        tuple(registro),
    )


def _o_que_da_para_mudar(r: Recorrente, t: Transacao) -> TipoDeMudanca | None:
    """Parcela de empréstimo, juros e tarifa não mudam de data; compra grande se adia; conta se renegocia a data."""
    if r.valor_centavos >= 0 or r.intervalo != "mensal":
        return None
    if _NAO_MUDA.search(r.descricao) or e_encargo(t) or t.categoria in _FORA:
        return None
    if _FATURA.search(r.descricao) or t.forma_pagamento in _VENCE or t.categoria in _CONTAS_DA_CASA:
        return TipoDeMudanca.MUDAR_VENCIMENTO
    if t.categoria in _COMPRAS and -r.valor_centavos >= COMPRA_GRANDE_CENTAVOS:
        return TipoDeMudanca.ADIAR_COMPRA
    return None


def _negativo(saldos: Sequence[int]) -> int:
    """Soma, dia a dia, do que ficou negativo: é sobre isso que correm os juros."""
    return sum(-s for s in saldos if s < 0)


def _juros(saldos: Sequence[int], taxa: TaxaDoCheque | None) -> int | None:
    if taxa is None:
        return None
    return arredondar_centavos(Decimal(_negativo(saldos)) * taxa.mensal_percentual / 100 / 30)


def _resumo(saldos: Sequence[int], taxa: TaxaDoCheque | None) -> Resumo:
    return Resumo(sum(s < 0 for s in saldos), _juros(saldos, taxa))


def _com_as_datas(saldos: Sequence[int], datas: Sequence[date], trocas: Sequence[tuple[date, date, int]]) -> list[int]:
    """O saldo se cada pagamento de `valor` saísse na data nova em vez da antiga."""
    novos = list(saldos)
    for de, para, valor in trocas:
        for i, quando in enumerate(datas):
            if de <= quando < para:
                novos[i] += valor
            elif para <= quando < de:
                novos[i] -= valor
    return novos


def _melhor_mudanca(
    e: _Repetido,
    datas: Sequence[date],
    saldos: Sequence[int],
    entradas: Sequence[tuple[date, str]],
    taxa: TaxaDoCheque | None,
) -> tuple[int, Mudanca, list[tuple[date, date, int]]] | None:
    """A mudança que mais diminui o negativo, com o quanto diminui e as datas trocadas."""
    r = e.recorrente
    valor = -r.valor_centavos
    opcoes: list[tuple[list[tuple[date, date, int]], str]] = []
    if e.mudanca == TipoDeMudanca.ADIAR_COMPRA:
        # Uma compra por vez: a primeira que ainda dá para adiar.
        for quando in r.proximas:
            seguinte = next(
                ((d, nome) for d, nome in entradas if quando < d <= quando + timedelta(days=ESPERA_MAXIMA_DIAS)), None
            )
            if seguinte and _negativo(_com_as_datas(saldos, datas, [(quando, seguinte[0], valor)])) < _negativo(saldos):
                opcoes.append(([(quando, seguinte[0], valor)], seguinte[1]))
                break
    else:
        for dia, nome in sorted({(d.day, nome) for d, nome in entradas}):
            trocas = [(quando, _proxima_no_dia(quando, dia), valor) for quando in r.proximas]
            if all(0 < (para - de).days <= ESPERA_MAXIMA_DIAS for de, para, _ in trocas):
                opcoes.append((trocas, nome))

    antes = _negativo(saldos)
    achadas = []
    for trocas, nome in opcoes:
        novos = _com_as_datas(saldos, datas, trocas)
        ganho = antes - _negativo(novos)
        economia = None if taxa is None else (_juros(saldos, taxa) or 0) - (_juros(novos, taxa) or 0)
        if ganho <= 0 or (economia is not None and economia < ECONOMIA_MINIMA_CENTAVOS):
            continue
        de, para, _ = trocas[0]
        dias_a_menos = sum(s < 0 for s in saldos) - sum(s < 0 for s in novos)
        mudanca = Mudanca(e.mudanca, r.descricao, valor, de, para, nome, economia, dias_a_menos)
        achadas.append((ganho, mudanca, trocas))
    # Entre as que ajudam igual, a que espera menos.
    return max(achadas, key=lambda a: (a[0], a[1].de - a[1].para), default=None)


def _no_dia(ano: int, mes: int, dia: int) -> date:
    seguinte = date(ano + (mes == 12), mes % 12 + 1, 1)
    return date(ano, mes, min(dia, (seguinte - timedelta(days=1)).day))


def _proxima_no_dia(a_partir_de: date, dia: int) -> date:
    neste = _no_dia(a_partir_de.year, a_partir_de.month, dia)
    if neste >= a_partir_de:
        return neste
    return _no_dia(a_partir_de.year + (a_partir_de.month == 12), a_partir_de.month % 12 + 1, dia)


def _antecipacao(
    repetidos: Sequence[_Repetido], datas: Sequence[date], saldos: Sequence[int], taxa: TaxaDoCheque | None
) -> Antecipacao | None:
    salarios = [e.recorrente for e in repetidos if e.recorrente.valor_centavos > 0 and e.recorrente.proximas]
    if not salarios:
        return None
    salario = max(salarios, key=lambda r: (r.valor_centavos, r.descricao))
    dia_do_salario = salario.proximas[0].day
    trocas, descricoes, ate_dia = [], [], 0
    for e in repetidos:
        if e.mudanca != TipoDeMudanca.MUDAR_VENCIMENTO:
            continue
        for quando in e.recorrente.proximas:
            recebido = _no_dia(quando.year, quando.month, dia_do_salario)
            if recebido > quando:
                anterior = quando.replace(day=1) - timedelta(days=1)
                recebido = _no_dia(anterior.year, anterior.month, dia_do_salario)
            alvo = recebido + timedelta(days=DIAS_DEPOIS_DO_SALARIO)
            if datas[0] <= alvo < quando:
                trocas.append((quando, alvo, -e.recorrente.valor_centavos))
                ate_dia = alvo.day
                if e.recorrente.descricao not in descricoes:
                    descricoes.append(e.recorrente.descricao)
    novos = _com_as_datas(saldos, datas, trocas)
    if _negativo(novos) <= _negativo(saldos):
        return None
    a_mais = None if taxa is None else (_juros(novos, taxa) or 0) - (_juros(saldos, taxa) or 0)
    if a_mais is not None and a_mais < ECONOMIA_MINIMA_CENTAVOS:
        return None
    return Antecipacao(tuple(descricoes), ate_dia, a_mais, sum(s < 0 for s in novos) - sum(s < 0 for s in saldos))


def _proximo_vermelho(datas: Sequence[date], saldos: Sequence[int], inicial: int) -> ProximoVermelho | None:
    """O primeiro dia em que o saldo passa de positivo (ou zero) para negativo."""
    anterior = inicial
    for i, saldo in enumerate(saldos):
        if saldo < 0 <= anterior:
            volta = next((j for j in range(i, len(saldos)) if saldos[j] >= 0), None)
            falta = -min(saldos[i:volta])
            em_dias = (datas[i] - datas[0]).days
            return ProximoVermelho(
                datas[i], falta, None if volta is None else datas[volta], em_dias, em_dias <= AVISAR_COM_DIAS
            )
        anterior = saldo
    return None
