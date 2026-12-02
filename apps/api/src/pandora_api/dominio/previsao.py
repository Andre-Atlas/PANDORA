"""Previsão de caixa para 30, 60 e 90 dias (RF13), em Python puro e reprodutível.

1. Lançamentos que se repetem (salário, aluguel, repasse semanal) entram na data em que costumam cair.
2. O resto vira totais por semana, suavizados com ETS simples (suavização exponencial, sem tendência);
   o alfa é o que menos errou no próprio histórico.
3. A faixa e a chance de ficar negativo vêm do erro dessa suavização.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.cartoes import FaturaPrevista
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao

HISTORICO_MINIMO_DIAS = 45
HISTORICO_MAXIMO_DIAS = 365
SEMANAS_MAXIMAS = 52
ALFAS = tuple(Decimal(n) / 100 for n in (5, 10, 15, 20, 30, 40, 50))
Z_80 = 1.2816
"""A faixa mostrada cobre 80% dos casos, se o erro se comportar como no histórico."""
TOLERANCIA_DE_VALOR = Decimal("0.35")
LIMIAR_DE_ALERTA = 0.5
DISTANCIA_ENTRE_QUINZENAS = 9
"""Dias do mês entre as duas datas para contar como dois compromissos."""


@dataclass(frozen=True)
class Recorrente:
    descricao: str
    valor_centavos: int
    intervalo: str
    """"mensal" ou "semanal"."""
    proximas: tuple[date, ...]
    desvio_centavos: int


@dataclass(frozen=True)
class DiaPrevisto:
    data: date
    entradas_centavos: int
    saidas_centavos: int
    saldo_centavos: int
    inferior_centavos: int
    superior_centavos: int


@dataclass(frozen=True)
class ContaQuePesa:
    descricao: str
    valor_centavos: int
    """Positivo: quanto sai."""
    data: date


@dataclass(frozen=True)
class FuroDeCaixa:
    data: date
    """Primeiro dia com saldo previsto negativo."""
    falta_centavos: int
    """O pior saldo até voltar a ficar positivo: quanto separar para não ficar no vermelho."""
    causas: tuple[ContaQuePesa, ...]
    """As maiores contas que se repetem entre a última entrada esperada e o dia do furo."""


@dataclass(frozen=True)
class PrevisaoDeCaixa:
    dias: tuple[DiaPrevisto, ...]
    saldo_inicial_centavos: int
    saldo_informado: bool
    probabilidade_de_furo: float
    dia_do_furo: date | None
    """Primeiro dia em que o saldo previsto fica negativo. Só existe quando o saldo atual foi informado.
    Sem ele, `probabilidade_de_furo` é a chance de as saídas do período passarem as entradas."""
    alerta: str | None
    recorrentes: tuple[Recorrente, ...]
    historico_dias: int
    observacoes: tuple[str, ...]
    entradas: tuple[Entrada, ...]
    furo: FuroDeCaixa | None = None
    """Detalhe de `dia_do_furo`."""
    faturas: tuple[FaturaPrevista, ...] = ()
    """Faturas de cartão que vencem no período, quando a pessoa informou o fechamento e o vencimento."""

    @property
    def total_entradas_centavos(self) -> int:
        return sum(d.entradas_centavos for d in self.dias)

    @property
    def total_saidas_centavos(self) -> int:
        return sum(d.saidas_centavos for d in self.dias)


def movimentos_de_caixa(transacoes: Sequence[Transacao]) -> list[Transacao]:
    """Compra no cartão só mexe no caixa quando a fatura é paga, e o pagamento aparece na conta.

    Se só houver lançamentos de cartão, eles são o único retrato disponível.
    """
    na_conta = [t for t in transacoes if t.forma_pagamento != FormaPagamento.CARTAO_CREDITO]
    return na_conta or list(transacoes)


def _e_pagamento_de_fatura(t: Transacao) -> bool:
    return "FATURA" in t.descricao_mascarada.upper()


def prever(
    transacoes: Sequence[Transacao],
    a_partir_de: date,
    horizonte: int,
    saldo_atual: int | None,
    faturas: Sequence[FaturaPrevista] = (),
) -> PrevisaoDeCaixa | None:
    """Usa só o que veio antes de `a_partir_de`. `None` quando o histórico é curto demais.

    Com `faturas`, o pagamento de cada uma entra no dia do vencimento, e os pagamentos de fatura que já
    estão na conta saem do histórico para não contar duas vezes.
    """
    inicio_da_janela = a_partir_de - timedelta(days=HISTORICO_MAXIMO_DIAS)
    historico = [
        (dia, t)
        for t in movimentos_de_caixa(transacoes)
        if inicio_da_janela <= (dia := t.data_hora.astimezone(FUSO_DA_PESSOA).date()) < a_partir_de
        and not (faturas and _e_pagamento_de_fatura(t))
    ]
    if not historico:
        return None
    primeiro = min(dia for dia, _ in historico)
    cobertos = (a_partir_de - primeiro).days
    if cobertos < HISTORICO_MINIMO_DIAS:
        return None

    recorrentes, usados = _recorrentes(historico, a_partir_de, horizonte)
    semanas = min(SEMANAS_MAXIMAS, cobertos // 7)
    entradas, saidas = [0] * semanas, [0] * semanas
    for dia, t in historico:
        if t.id in usados:
            continue
        atras = (a_partir_de - dia).days - 1
        if atras < semanas * 7:
            indice = semanas - 1 - atras // 7
            if t.valor_centavos > 0:
                entradas[indice] += t.valor_centavos
            else:
                saidas[indice] -= t.valor_centavos
    nivel_entradas, _, _ = suavizar(entradas)
    nivel_saidas, _, _ = suavizar(saidas)
    _, alfa, variancia = suavizar([e - s for e, s in zip(entradas, saidas, strict=True)])

    inicial = saldo_atual or 0
    acumulado_entradas = acumulado_saidas = Decimal(0)
    feito_entradas = feito_saidas = 0
    saldo = inicial
    variancia_fixa = 0.0
    dias: list[DiaPrevisto] = []
    risco = 0.0
    for passo in range(horizonte):
        dia = a_partir_de + timedelta(days=passo)
        # Arredonda o acumulado, não cada dia: a soma dos dias bate com o total previsto.
        acumulado_entradas += nivel_entradas / 7
        acumulado_saidas += nivel_saidas / 7
        entrou = arredondar_centavos(acumulado_entradas) - feito_entradas
        saiu = arredondar_centavos(acumulado_saidas) - feito_saidas
        feito_entradas += entrou
        feito_saidas += saiu
        for fatura in faturas:
            if fatura.vencimento == dia:
                saiu += fatura.valor_centavos
        for r in recorrentes:
            if dia in r.proximas:
                if r.valor_centavos > 0:
                    entrou += r.valor_centavos
                else:
                    saiu -= r.valor_centavos
                variancia_fixa += float(r.desvio_centavos) ** 2
        saldo += entrou - saiu
        desvio = math.sqrt(_variancia_acumulada(variancia, float(alfa), (passo + 1) / 7) + variancia_fixa)
        margem = round(Z_80 * desvio)
        dias.append(DiaPrevisto(dia, entrou, saiu, saldo, saldo - margem, saldo + margem))
        risco = max(risco, _chance_de_negativo(saldo, desvio))

    informado = saldo_atual is not None
    if informado:
        furo = next((d.data for d in dias if d.saldo_centavos < 0), None)
    else:
        # Partindo de zero, o dia em que "fica negativo" não quer dizer nada: só vale o saldo do período.
        furo, risco = None, _chance_de_negativo(saldo, desvio)
    observacoes = []
    if not informado:
        observacoes.append(
            "Sem o saldo atual, a previsão parte de zero e mostra quanto o dinheiro sobe ou desce. "
            "Informe o saldo no perfil para ver o valor em conta."
        )
    if cobertos < 90:
        observacoes.append("Há menos de três meses de histórico: a previsão fica mais precisa com mais dados.")
    ultimo = max(dia for dia, _ in historico)
    if (a_partir_de - ultimo).days > 15:
        observacoes.append(
            f"O lançamento mais recente é de {ultimo:%d/%m/%Y}. Envie um extrato novo ou atualize o banco "
            "para a previsão acompanhar o que mudou."
        )
    entradas_usadas = (
        Entrada("Saldo de partida", reais(inicial) if informado else "não informado (zero)"),
        Entrada("Histórico usado", f"{cobertos} dias"),
        Entrada("Lançamentos recorrentes reconhecidos", str(len(recorrentes))),
        Entrada("Outras entradas por semana (ETS)", reais(arredondar_centavos(nivel_entradas))),
        Entrada("Outras saídas por semana (ETS)", reais(arredondar_centavos(nivel_saidas))),
    )
    detalhe = _detalhar_furo(furo, dias, recorrentes, faturas) if furo else None
    return PrevisaoDeCaixa(
        tuple(dias),
        inicial,
        informado,
        round(risco, 4),
        furo,
        _alerta(detalhe, risco, horizonte, None if informado else saldo),
        recorrentes,
        cobertos,
        tuple(observacoes),
        entradas_usadas,
        detalhe,
        tuple(faturas),
    )


def suavizar(serie: Sequence[int]) -> tuple[Decimal, Decimal, float]:
    """ETS(A,N,N). Devolve o nível, o alfa escolhido e a variância do erro de um passo."""
    if not serie:
        return Decimal(0), ALFAS[0], 0.0
    inicio = Decimal(sum(serie[:4])) / len(serie[:4])
    melhor: tuple[Decimal, Decimal, Decimal] | None = None
    for alfa in ALFAS:
        nivel, erro = inicio, Decimal(0)
        for valor in serie:
            diferenca = valor - nivel
            erro += diferenca * diferenca
            nivel += alfa * diferenca
        if melhor is None or erro < melhor[2]:
            melhor = (nivel, alfa, erro)
    assert melhor is not None
    return melhor[0], melhor[1], float(melhor[2] / len(serie))


def _variancia_acumulada(variancia: float, alfa: float, semanas: float) -> float:
    if semanas <= 1:
        return variancia * semanas
    n = semanas
    return variancia * (n + alfa * n * (n - 1) + alfa**2 * (n - 1) * n * (2 * n - 1) / 6)


def _chance_de_negativo(saldo: int, desvio: float) -> float:
    if desvio == 0:
        return 1.0 if saldo < 0 else 0.0
    return 0.5 * math.erfc(saldo / (desvio * math.sqrt(2)))


CONTAS_QUE_PESAM = 3


def _detalhar_furo(
    quando: date, dias: Sequence[DiaPrevisto], recorrentes: Sequence[Recorrente], faturas: Sequence[FaturaPrevista] = ()
) -> FuroDeCaixa:
    trecho = []
    for dia in dias:
        if dia.data >= quando:
            if dia.saldo_centavos >= 0:
                break
            trecho.append(dia.saldo_centavos)
    entradas = [d for r in recorrentes if r.valor_centavos > 0 for d in r.proximas if d < quando]
    desde = max(entradas, default=dias[0].data)
    causas = [
        ContaQuePesa(r.descricao, -r.valor_centavos, d)
        for r in recorrentes
        if r.valor_centavos < 0
        for d in r.proximas
        if desde <= d <= quando
    ]
    causas += [
        ContaQuePesa(f"Fatura do cartão {f.apelido}", f.valor_centavos, f.vencimento)
        for f in faturas
        if desde <= f.vencimento <= quando
    ]
    causas.sort(key=lambda c: (-c.valor_centavos, c.data, c.descricao))
    return FuroDeCaixa(quando, -min(trecho), tuple(causas[:CONTAS_QUE_PESAM]))


def _alerta(furo: FuroDeCaixa | None, risco: float, horizonte: int, resultado_sem_saldo: int | None) -> str | None:
    if resultado_sem_saldo is not None:
        if resultado_sem_saldo >= 0:
            return None
        return (
            f"Pelo ritmo dos últimos meses, nos próximos {horizonte} dias as saídas passam as entradas em cerca "
            f"de {reais(-resultado_sem_saldo)}. Confira se o saldo de hoje cobre a diferença."
        )
    if furo is not None:
        pesam = ", ".join(f"{c.descricao} ({reais(c.valor_centavos)})" for c in furo.causas)
        return (
            f"Pelo ritmo dos últimos meses, o saldo pode ficar negativo por volta de {furo.data:%d/%m}, "
            f"faltando cerca de {reais(furo.falta_centavos)}. "
            + (f"O que mais pesa antes disso: {pesam}. " if pesam else "")
            + "Ainda dá tempo de separar esse valor."
        )
    if risco >= LIMIAR_DE_ALERTA:
        return f"Há chance de o saldo ficar negativo nos próximos {horizonte} dias. Vale acompanhar de perto."
    return None


def chave_da_recorrencia(t: Transacao) -> tuple[bool, str]:
    """Se entra dinheiro e a descrição sem os números: é assim que um lançamento repetido é reconhecido."""
    texto = re.sub(r"[\d*/.\-]+", " ", t.descricao_mascarada.upper())
    return t.valor_centavos > 0, " ".join(texto.split())


def _mediana(valores: Sequence[int]) -> int:
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    return ordenados[meio] if len(ordenados) % 2 else (ordenados[meio - 1] + ordenados[meio]) // 2


def _duas_vezes_por_mes(itens: list) -> list[list]:
    """Quinzena e adiantamento: o mesmo lançamento duas vezes por mês, em dois dias bem separados.

    Devolve os dois grupos quando a separação é clara; senão, o grupo inteiro.
    """
    por_dia = {dia for dia, _ in itens}
    meses = {(d.year, d.month) for d in por_dia}
    if len(meses) < 3 or not 1.5 * len(meses) <= len(por_dia) <= 2.25 * len(meses):
        return [itens]
    dias = sorted(d.day for d in por_dia)
    salto, corte = max((b - a, i) for i, (a, b) in enumerate(zip(dias, dias[1:], strict=False), start=1))
    if salto < DISTANCIA_ENTRE_QUINZENAS:
        return [itens]
    divisa = dias[corte]
    grupos = [[i for i in itens if i[0].day < divisa], [i for i in itens if i[0].day >= divisa]]
    for grupo in grupos:
        datas = {dia for dia, _ in grupo}
        tipico = _mediana([d.day for d in datas])
        if len(datas) > len({(d.year, d.month) for d in datas}) * 1.25:
            return [itens]
        if sum(_distancia_de_dias(d.day, tipico) <= 5 for d in datas) * 4 < len(datas) * 3:
            return [itens]
    return grupos


def _recorrentes(historico, a_partir_de: date, horizonte: int) -> tuple[tuple[Recorrente, ...], set]:
    grupos: dict[tuple[bool, str], list] = {}
    for dia, t in historico:
        grupos.setdefault(chave_da_recorrencia(t), []).append((dia, t))

    fim = a_partir_de + timedelta(days=horizonte - 1)
    achados: list[Recorrente] = []
    usados: set = set()
    separados = [(chave, parte) for chave, itens in sorted(grupos.items()) for parte in _duas_vezes_por_mes(itens)]
    for (_, descricao), itens in separados:
        # Duas faturas pagas no mesmo dia, com a mesma descrição, são um compromisso só, da soma.
        por_dia: dict[date, int] = {}
        for dia, t in itens:
            por_dia[dia] = por_dia.get(dia, 0) + t.valor_centavos
        recentes = sorted(por_dia.items())[-12:]
        valores = [valor for _, valor in recentes]
        tipico = _mediana(valores)
        if not tipico:
            continue
        # A maior parte precisa ter valor parecido: um mercado usado a esmo não é uma conta fixa.
        parecidos = sum(abs(v - tipico) <= abs(tipico) * TOLERANCIA_DE_VALOR for v in valores)
        if parecidos * 4 < len(valores) * 3:
            continue
        desvio = _mediana([abs(v - tipico) for v in valores])
        datas = [dia for dia, _ in recentes]
        intervalos = [(b - a).days for a, b in zip(datas, datas[1:], strict=False)]
        proximas: list[date] = []
        if len(recentes) >= 4 and 6 <= _mediana(intervalos) <= 8 and (a_partir_de - datas[-1]).days <= 10:
            if sum(6 <= i <= 8 for i in intervalos) * 4 < len(intervalos) * 3:
                continue
            tipo = "semanal"
            proxima = datas[-1] + timedelta(days=7)
            while proxima <= fim:
                if proxima >= a_partir_de:
                    proximas.append(proxima)
                proxima += timedelta(days=7)
        else:
            meses = {(d.year, d.month) for d in datas}
            if len(meses) < 2 or len(datas) > len(meses) * 1.25 or (a_partir_de - datas[-1]).days > 40:
                continue
            dia_tipico = _mediana([d.day for d in datas])
            if sum(_distancia_de_dias(d.day, dia_tipico) <= 5 for d in datas) * 4 < len(datas) * 3:
                continue
            tipo = "mensal"
            ano, mes = a_partir_de.year, a_partir_de.month
            while date(ano, mes, 1) <= fim:
                quando = _no_mes(ano, mes, dia_tipico)
                # Se já caiu neste mês (adiantado), não se repete antes do próximo.
                ja_caiu = (ano, mes) == (datas[-1].year, datas[-1].month)
                if a_partir_de <= quando <= fim and not ja_caiu:
                    proximas.append(quando)
                ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
        usados.update(t.id for _, t in itens)
        if proximas:
            achados.append(Recorrente(descricao, tipico, tipo, tuple(proximas), desvio))
    return tuple(achados), usados


def _distancia_de_dias(a: int, b: int) -> int:
    """Dia 31 e dia 1º são vizinhos."""
    direta = abs(a - b)
    return min(direta, 31 - direta)


def _no_mes(ano: int, mes: int, dia: int) -> date:
    seguinte = date(ano + (mes == 12), mes % 12 + 1, 1)
    return date(ano, mes, min(dia, (seguinte - timedelta(days=1)).day))
