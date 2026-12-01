"""Motor de juros e CET contra gabaritos exatos (docs/escopo/06, componente 5: erro R$ 0,00)."""

from decimal import Decimal

import pytest

from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.financeiro import (
    anual_para_mensal,
    custo_efetivo_total,
    excedente_do_rotativo,
    juros_compostos,
    mensal_para_anual,
    parcela_price,
    tabela_price,
    tabela_sac,
)

D = Decimal


@pytest.mark.parametrize(
    ("principal", "mensal", "parcelas", "prestacao"),
    [
        # Mesmos resultados da Calculadora do Cidadão (financiamento com prestações fixas).
        (100_000, "0.01", 12, 8_885),
        (1_000_000, "0.02", 24, 52_871),
        (500_000, "0.015", 36, 18_076),
        (120_000, "0", 12, 10_000),
    ],
)
def test_prestacao_price(principal, mensal, parcelas, prestacao):
    assert parcela_price(principal, D(mensal), parcelas) == prestacao


def test_tabela_price_fecha_em_zero_e_confere_linha_a_linha():
    tabela = tabela_price(100_000, D("0.01"), 12)

    assert (tabela[0].juros, tabela[0].amortizacao, tabela[0].saldo) == (1_000, 7_885, 92_115)
    assert (tabela[1].juros, tabela[1].amortizacao, tabela[1].saldo) == (921, 7_964, 84_151)
    assert tabela[-1].saldo == 0
    assert sum(p.amortizacao for p in tabela) == 100_000
    assert all(p.valor == 8_885 for p in tabela[:-1])
    assert abs(tabela[-1].valor - 8_885) <= 5, "a última absorve o arredondamento"


def test_tabela_sac():
    tabela = tabela_sac(120_000, D("0.01"), 12)

    assert [p.valor for p in tabela[:3]] == [11_200, 11_100, 11_000]
    assert tabela[-1].valor == 10_100
    assert tabela[-1].saldo == 0
    assert sum(p.juros for p in tabela) == 7_800


def test_juros_compostos():
    assert juros_compostos(100_000, D("0.01"), 12) == 112_683
    # Com IOF somado ao principal (0,38% + 0,0082% ao dia por 360 dias = 3,332%).
    com_iof = 100_000 + arredondar_centavos(D(100_000) * (D("0.0038") + D("0.000082") * 360))
    assert com_iof == 103_332
    assert juros_compostos(com_iof, D("0.01"), 12) == 116_437  # 103.332 × 1,01^12 = 116.437,08


def test_conversao_entre_mes_e_ano():
    assert mensal_para_anual(D("0.01")).quantize(D("0.000001")) == D("0.126825")
    assert anual_para_mensal(D("0.126825030131969720661201")).quantize(D("0.000001")) == D("0.010000")


def test_cet_de_um_pagamento_unico_em_um_ano():
    assert custo_efetivo_total(100_000, [(365, 110_000)]) == D("0.100000")


def test_cet_inclui_o_que_foi_descontado_na_liberacao():
    parcelas = [(30 * n, 8_885) for n in range(1, 13)]

    sem_custos = custo_efetivo_total(100_000, parcelas)
    com_tarifa = custo_efetivo_total(97_000, parcelas)

    # 1% por período de 30 dias equivale a 1,01^(365/30) − 1 ao ano.
    assert abs(sem_custos - ((D("1.01") ** (D(365) / 30)) - 1)) < D("0.0002")
    assert com_tarifa > sem_custos + D("0.05")


@pytest.mark.parametrize(("liberado", "pagamentos"), [(0, [(30, 1)]), (100, []), (100, [(0, 100)])])
def test_cet_recusa_entrada_sem_sentido(liberado, pagamentos):
    with pytest.raises(ValueError):
        custo_efetivo_total(liberado, pagamentos)


@pytest.mark.parametrize(("saldo", "original", "excedente"), [(150, 100, 0), (200, 100, 0), (201, 100, 1)])
def test_teto_de_100_por_cento_do_rotativo(saldo, original, excedente):
    assert excedente_do_rotativo(saldo, original) == excedente


def test_formatacao_brasileira():
    assert reais(123_456_789) == "R$ 1.234.567,89"
    assert reais(-5) == "-R$ 0,05"
    assert taxa(D("448.004")) == "448,00% a.a."


def test_arredondamento_comercial():
    assert arredondar_centavos(D("0.5")) == 1
    assert arredondar_centavos(D("2.5")) == 3
    assert arredondar_centavos(D("-2.5")) == -3
