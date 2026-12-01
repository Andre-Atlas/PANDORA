"""Plano de Saída do Vermelho (RF13): o saldo dia a dia, o próximo vermelho e as datas que ajudam."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from test_humor import lancamento

from pandora_api.dominio.calendario import TipoDeMudanca, montar_calendario
from pandora_api.dominio.cheque_especial import TaxaDoCheque, contas_do_extrato
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.previsao import prever
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento

HOJE = date(2026, 12, 1)
TAXA = TaxaDoCheque(Decimal("7.9"), "sua_divida")
PIX, BOLETO, AUTOMATICO, DEBITO = (
    FormaPagamento.PIX,
    FormaPagamento.BOLETO,
    FormaPagamento.DEBITO_AUTOMATICO,
    FormaPagamento.CARTAO_DEBITO,
)
DO_SALARIO = (
    (10, "CREDITO SALARIO", 300_000, PIX, Categoria.RENDA),
    (12, "PAGAMENTO ALUGUEL", -90_000, PIX, Categoria.MORADIA),
    (15, "PARCELA EMPRESTIMO PESSOAL", -50_000, AUTOMATICO, Categoria.DIVIDA_JUROS),
    (16, "PAGAMENTO FATURA CARTAO", -200_000, BOLETO, Categoria.DIVIDA_JUROS),
    (17, "SUPERMERCADO", -60_000, DEBITO, Categoria.ALIMENTACAO),
    (20, "MENSALIDADE ESCOLA", -38_000, BOLETO, Categoria.EDUCACAO),
)
DA_OUTRA = (
    (2, "PIX RECEBIDO CAMILA", 90_000, PIX, Categoria.RENDA),
    (3, "PADARIA", -15_000, PIX, Categoria.ALIMENTACAO),
    (23, "PIX RECEBIDO CAMILA", 90_000, PIX, Categoria.RENDA),
)


def conta(linhas, nome, meses=(8, 9, 10, 11), ate=date(2026, 11, 30)):
    return [
        replace(
            lancamento(
                datetime(2026, mes, dia, 12, tzinfo=FUSO_DA_PESSOA), valor, categoria=categoria, descricao=descricao
            ),
            conta_id=nome,
            forma_pagamento=forma,
        )
        for mes in meses
        for dia, descricao, valor, forma, categoria in linhas
        if date(2026, mes, dia) <= ate
    ]


def casa():
    return conta(DO_SALARIO, "salario") + conta(DA_OUTRA, "outra")


def montar(transacoes=None, saldo=-200_000, hoje=HOJE, taxa=TAXA, so=None):
    transacoes = transacoes or casa()
    contas = [c for c in contas_do_extrato(transacoes, hoje) if so is None or c.conta_id in so]
    return montar_calendario(transacoes, contas, saldo, hoje, taxa)


def test_renda_que_cai_duas_vezes_no_mes_vira_dois_compromissos():
    previsao = prever(conta(DA_OUTRA, "outra"), HOJE, 30, 0)

    camila = [r for r in previsao.recorrentes if r.descricao == "PIX RECEBIDO CAMILA"]
    assert sorted(r.proximas[0] for r in camila) == [date(2026, 12, 2), date(2026, 12, 23)]
    assert {r.valor_centavos for r in camila} == {90_000}


def test_o_saldo_soma_as_contas_dia_a_dia():
    k = montar()

    saldos = {d.data: d.saldo_centavos for d in k.dias}
    assert len(k.dias) == 45
    assert saldos[date(2026, 12, 2)] == -110_000
    assert saldos[date(2026, 12, 10)] == 175_000
    assert saldos[date(2026, 12, 16)] == -165_000
    assert saldos[date(2026, 12, 23)] == -173_000
    assert [m.descricao for d in k.dias if d.data == date(2026, 12, 20) for m in d.movimentos] == ["MENSALIDADE ESCOLA"]
    assert set(k.contas) == {"salario", "outra"}


def test_diz_quando_volta_ao_azul_e_quando_fica_negativo_de_novo():
    k = montar()

    assert k.volta_ao_azul == date(2026, 12, 10)
    vermelho = k.proximo_vermelho
    assert (vermelho.data, vermelho.volta_ao_azul, vermelho.em_dias, vermelho.avisar) == (
        date(2026, 12, 16),
        date(2027, 1, 10),
        15,
        False,
    )
    assert vermelho.falta_centavos == -min(d.saldo_centavos for d in k.dias if d.data >= date(2026, 12, 16))


def test_avisa_quando_faltam_cinco_dias_ou_menos():
    ate = date(2026, 12, 13)
    historico = conta(DO_SALARIO, "salario", meses=(9, 10, 11, 12), ate=ate)

    k = montar(historico, saldo=50_000, hoje=date(2026, 12, 14))

    assert (k.proximo_vermelho.data, k.proximo_vermelho.em_dias, k.proximo_vermelho.avisar) == (
        date(2026, 12, 16),
        2,
        True,
    )
    assert k.volta_ao_azul is None


def test_so_sugere_data_que_diminui_os_juros_e_nunca_a_parcela_do_emprestimo():
    k = montar()

    assert k.mudancas
    assert all(m.economia_centavos >= 100 and m.para > m.de for m in k.mudancas)
    assert not any("EMPRESTIMO" in m.descricao for m in k.mudancas)
    compra = next(m for m in k.mudancas if m.tipo == TipoDeMudanca.ADIAR_COMPRA)
    # 6 dias a menos sobre R$ 600 a 7,9% ao mês.
    assert (compra.descricao, compra.de, compra.para, compra.entrada, compra.economia_centavos) == (
        "SUPERMERCADO",
        date(2026, 12, 17),
        date(2026, 12, 23),
        "PIX RECEBIDO CAMILA",
        948,
    )
    assert k.com_as_mudancas.juros_centavos < k.situacao.juros_centavos


def test_diz_quanto_custaria_pagar_logo_depois_do_salario():
    a = montar().antecipacao

    assert a.ate_dia == 15
    assert set(a.descricoes) == {"PAGAMENTO FATURA CARTAO", "MENSALIDADE ESCOLA"}
    # No dia 15 sobram R$ 350: pagando fatura e escola nele, ficam R$ 2.030 negativos, e a escola segue
    # adiantada até o dia 19. São R$ 3.550 em saldo-dia a 7,9% ao mês; janeiro cai fora dos 45 dias.
    assert a.juros_a_mais_centavos == 935


def test_sem_taxa_mostra_os_dias_e_nao_inventa_juros():
    k = montar(taxa=None)

    assert k.situacao.juros_centavos is None
    assert k.mudancas and all(m.economia_centavos is None for m in k.mudancas)
    assert any("só os dias negativos" in o for o in k.observacoes)


def test_conta_com_pouco_historico_fica_de_fora_e_sem_nenhuma_nao_ha_calendario():
    nova = conta(DA_OUTRA, "nova", meses=(11,))

    k = montar(conta(DO_SALARIO, "salario") + nova)

    assert any("pouco histórico" in o for o in k.observacoes)
    assert len(k.contas) == 1
    with pytest.raises(DadosInsuficientes, match="45 dias"):
        montar(nova)


# --- Rota ---------------------------------------------------------------------


def _semear(autenticado, repos, transacoes):
    usuario = UUID(autenticado.get("/eu").json()["id"])
    repos[4].adicionar(usuario, transacoes)


def _pedir(autenticado, **corpo):
    return autenticado.post("/cheque-especial/calendario", json=corpo)


def _guardar_saldo(autenticado, centavos):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    assert autenticado.patch("/perfil", json={"saldo_atual_centavos": centavos}).status_code == 200


def test_rota_sem_extrato_responde_409(autenticado):
    assert _pedir(autenticado, saldo_centavos=0).status_code == 409


def test_rota_sem_saldo_devolve_as_contas(autenticado, repos):
    _semear(autenticado, repos, casa())

    corpo = _pedir(autenticado).json()

    assert corpo["calendario"] is None
    assert {c["conta_id"] for c in corpo["contas"]} == {"salario", "outra"}


def test_rota_usa_o_saldo_do_perfil_so_com_todas_as_contas(autenticado, repos):
    _semear(autenticado, repos, casa())
    _guardar_saldo(autenticado, -200_000)

    todas = _pedir(autenticado).json()
    uma = _pedir(autenticado, contas=["salario"]).json()

    assert todas["saldo_do_perfil"] is True
    assert todas["calendario"]["saldo_inicial_centavos"] == -200_000
    assert uma["calendario"] is None and uma["saldo_do_perfil"] is False


def test_rota_devolve_o_calendario(autenticado, repos):
    _semear(autenticado, repos, casa())

    resposta = _pedir(autenticado, saldo_centavos=-200_000)

    assert resposta.status_code == 200, resposta.text
    k = resposta.json()["calendario"]
    assert len(k["dias"]) == 45
    assert k["taxa"]["origem"] == "media_bcb"
    assert k["proximo_vermelho"]["data"] > "2026-"
    assert k["calculo"]["entradas"]
    assert all(m["tipo"] in ("adiar_compra", "mudar_vencimento") for m in k["mudancas"])


def test_rota_exige_sessao_e_recusa_pedido_invalido(cliente, autenticado, repos):
    _semear(autenticado, repos, casa())
    assert _pedir(autenticado, saldo=1).status_code == 422
    assert _pedir(autenticado, contas=[]).status_code == 422
    assert _pedir(autenticado, contas=["inexistente"], saldo_centavos=0).status_code == 409
    del cliente.headers["Authorization"]
    assert cliente.post("/cheque-especial/calendario", json={}).status_code == 401
