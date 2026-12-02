"""Raio-X do cheque especial (RF02, RF10): o saldo de cada dia e o custo do vermelho."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from test_humor import lancamento

from pandora_api.dominio.cheque_especial import TaxaDoCheque, analisar_cheque, contas_do_extrato
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento

HOJE = date(2026, 11, 10)
TAXA = TaxaDoCheque(Decimal("7.9"), "sua_divida")
MEDIA = TaxaDoCheque(Decimal("7.42"), "media_bcb", date(2026, 10, 1))
SALDO = -102_000


def em(mes: int, dia: int) -> datetime:
    return datetime(2026, mes, dia, 12, tzinfo=FUSO_DA_PESSOA)


def saida_ou_entrada(mes, dia, valor, descricao="LOJA", conta="corrente", **outros):
    return replace(lancamento(em(mes, dia), valor, descricao=descricao), conta_id=conta, **outros)


def extrato(conta="corrente"):
    """Setembro e outubro: salário dia 10, contas dia 18, começando e terminando no vermelho."""
    linhas = [(9, 1, -1_000), (10, 31, -1_000)]
    linhas += [(mes, 10, 300_000) for mes in (9, 10)] + [(mes, 18, -300_000) for mes in (9, 10)]
    return [saida_ou_entrada(mes, dia, valor, conta=conta) for mes, dia, valor in linhas]


def analisar(transacoes, taxa=TAXA, saldo=SALDO, meses=12, hoje=HOJE):
    return analisar_cheque(transacoes, "corrente", saldo, meses, hoje, taxa, MEDIA)


def test_refaz_o_saldo_de_cada_dia_a_partir_do_saldo_informado():
    r = analisar(extrato())

    saldos = {d.data: d.saldo_centavos for d in r.dias}
    assert (r.desde, r.ate, len(r.dias)) == (date(2026, 9, 1), date(2026, 10, 31), 61)
    assert saldos[date(2026, 9, 1)] == -101_000
    assert saldos[date(2026, 9, 9)] == -101_000
    assert saldos[date(2026, 9, 10)] == 199_000
    assert saldos[date(2026, 9, 18)] == -101_000
    assert saldos[date(2026, 10, 31)] == SALDO


def test_dias_no_vermelho_por_mes_e_o_dia_em_que_a_conta_vira():
    r = analisar(extrato())

    assert [(m.mes, m.dias_no_vermelho, m.pior_saldo_centavos, m.completo) for m in r.meses] == [
        ("2026-09", 22, -101_000, True),
        ("2026-10", 23, -102_000, True),
    ]
    assert r.dias_no_vermelho == 45
    assert r.mes_de_referencia.mes == "2026-10"
    assert (r.volta_ao_azul_dia, r.volta_ao_vermelho_dia) == (10, 18)


def test_juros_sao_um_trinta_avos_da_taxa_sobre_cada_dia_negativo():
    r = analisar(extrato())

    # 44 dias a R$ 1.010 e 1 dia a R$ 1.020, × 7,9% ÷ 30.
    assert [m.juros_centavos for m in r.meses] == [5_851, 6_120]
    assert r.custo.no_periodo_centavos == 11_971
    assert r.custo.por_mes_centavos == 5_887
    assert r.custo.por_ano_centavos == 71_631
    assert r.custo.por_dia_no_vermelho_centavos == 266
    assert r.custo_na_media_por_ano_centavos == 67_278
    assert not r.acima_do_teto


def test_cartao_fica_fora_e_o_que_o_banco_cobrou_aparece_separado():
    outras = [
        saida_ou_entrada(10, 2, -20_540, "JUROS + IOF CHEQUE ESPECIAL"),
        saida_ou_entrada(10, 3, -900, "TARIFA PACOTE"),
        saida_ou_entrada(10, 4, -50_000, "FATURA", forma_pagamento=FormaPagamento.CARTAO_CREDITO),
    ]

    r = analisar(extrato() + outras)

    assert r.cobrado_no_extrato_centavos == 20_540
    # A fatura do cartão não mexe no saldo da conta: o saldo de 4/10 é o mesmo de 3/10.
    saldos = {d.data: d.saldo_centavos for d in r.dias}
    assert saldos[date(2026, 10, 4)] == saldos[date(2026, 10, 3)] == -101_000


def test_a_conta_do_cheque_especial_vem_primeiro():
    movimentada = [saida_ou_entrada(10, dia, -100, conta="openfinance:item:b") for dia in range(1, 20)]
    do_cheque = [saida_ou_entrada(10, 1, -20_540, "JUROS CHQ ESP", conta="principal")]

    contas = contas_do_extrato(movimentada + do_cheque, HOJE)

    assert [(c.conta_id, c.nome, c.cobrancas_do_cheque) for c in contas] == [
        ("principal", "Extratos enviados", 1),
        ("openfinance:item:b", "Conta conectada 1", 0),
    ]


def test_periodo_de_tres_meses_corta_o_extrato_antigo():
    antigas = [saida_ou_entrada(5, dia, -100) for dia in (1, 20)]

    r = analisar(antigas + extrato(), meses=3)

    assert r.desde == date(2026, 8, 2)
    assert len(r.dias) == 91


def test_sem_taxa_conta_os_dias_mas_nao_inventa_o_custo():
    r = analisar(extrato(), taxa=None)

    assert r.dias_no_vermelho == 45
    assert r.custo is None
    assert r.meses[0].juros_centavos is None
    assert any("não dá para estimar" in o for o in r.observacoes)


def test_taxa_acima_de_oito_por_cento_ao_mes_e_apontada():
    assert analisar(extrato(), taxa=TaxaDoCheque(Decimal("8.9"), "sua_divida")).acima_do_teto
    assert not analisar(extrato(), taxa=TaxaDoCheque(Decimal("8.001"), "sua_divida")).acima_do_teto


def test_diz_o_que_a_conta_supoe():
    r = analisar(extrato())

    assert any("31/10/2026" in o for o in r.observacoes)
    assert any("61 dias" in o for o in r.observacoes)
    assert any("IOF é estimado" in o for o in r.observacoes)


def test_pouco_extrato_ou_conta_desconhecida_nao_da_raio_x():
    with pytest.raises(DadosInsuficientes, match="28 dias"):
        analisar([saida_ou_entrada(10, dia, -100) for dia in (1, 20)])
    with pytest.raises(DadosInsuficientes, match="dessa conta"):
        analisar_cheque(extrato(), "outra", SALDO, 12, HOJE, TAXA, MEDIA)


# --- Rota ---------------------------------------------------------------------


def _semear(autenticado, repos, transacoes):
    usuario = UUID(autenticado.get("/eu").json()["id"])
    repos[4].adicionar(usuario, transacoes)


def _pedir(autenticado, **corpo):
    return autenticado.post("/cheque-especial", json=corpo)


def test_rota_sem_extrato_responde_409(autenticado):
    assert _pedir(autenticado, saldo_centavos=0).status_code == 409


def test_rota_com_duas_contas_pede_o_saldo(autenticado, repos):
    _semear(autenticado, repos, extrato() + extrato(conta="outra"))

    corpo = _pedir(autenticado).json()

    assert corpo["analise"] is None
    assert [c["conta_id"] for c in corpo["contas"]] == ["corrente", "outra"]


def test_rota_calcula_com_a_media_do_banco_central(autenticado, repos):
    _semear(autenticado, repos, extrato())

    corpo = _pedir(autenticado, saldo_centavos=SALDO).json()

    assert corpo["saldo_do_perfil"] is False
    analise = corpo["analise"]
    assert analise["taxa"] == {"mensal_percentual": "7.42", "origem": "media_bcb", "referencia": "2026-10-01"}
    assert analise["custo"]["por_ano_centavos"] == 67_278
    assert analise["teto_mensal_percentual"] == "8"
    assert len(analise["dias"]) == 61


def test_rota_usa_a_taxa_da_divida_e_o_saldo_do_perfil(autenticado, repos):
    _semear(autenticado, repos, extrato())
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    assert autenticado.patch("/perfil", json={"saldo_atual_centavos": SALDO}).status_code == 200
    criada = autenticado.post(
        "/dividas",
        json={"credor": "Banco", "modalidade": "cheque_especial", "saldo_centavos": 102_000, "cet_anual": "149.15"},
    )
    assert criada.status_code == 201, criada.text

    corpo = _pedir(autenticado).json()

    assert corpo["saldo_do_perfil"] is True
    assert corpo["analise"]["taxa"]["origem"] == "sua_divida"
    assert Decimal(corpo["analise"]["taxa"]["mensal_percentual"]).quantize(Decimal("0.01")) == Decimal("7.90")


def test_rota_com_o_banco_central_fora_do_ar(autenticado, repos, taxas):
    _semear(autenticado, repos, extrato())
    taxas.fora_do_ar = True

    analise = _pedir(autenticado, saldo_centavos=SALDO).json()["analise"]

    assert analise["taxa"] is None
    assert analise["custo"] is None
    assert analise["dias_no_vermelho"] == 45


def test_rota_exige_sessao_e_recusa_campo_desconhecido(cliente, autenticado):
    assert _pedir(autenticado, meses=5).status_code == 422
    assert _pedir(autenticado, saldo=1).status_code == 422
    del cliente.headers["Authorization"]
    assert cliente.post("/cheque-especial", json={}).status_code == 401
