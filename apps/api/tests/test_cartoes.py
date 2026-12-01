from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from pandora_api.dominio.cartoes import Cartao, faturas_previstas, fechamento_da_fatura
from pandora_api.dominio.previsao import prever
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)

CONTA = "CARTAO_1"


def cartao(fecha=15, vence=22, conta=CONTA, apelido="Cartão 1") -> Cartao:
    return Cartao(uuid4(), uuid4(), apelido, conta, fecha, vence, datetime(2026, 1, 1, tzinfo=UTC))


def lancamento(
    dia: date, centavos: int, forma=FormaPagamento.CARTAO_CREDITO, conta=CONTA, descricao="COMPRA"
) -> Transacao:
    return Transacao(
        id=uuid4(),
        conta_id=conta,
        data_hora=datetime(dia.year, dia.month, dia.day, 12, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=centavos,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        mcc=None,
        categoria=Categoria.LAZER,
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=0.9,
        versao_modelo="m",
        essencial=False,
    )


def test_vence_depois_de_fechar_usa_o_fechamento_do_mesmo_mes():
    assert fechamento_da_fatura(cartao(fecha=15, vence=22), date(2026, 9, 22)) == date(2026, 9, 15)


def test_vence_antes_de_fechar_usa_o_fechamento_do_mes_anterior():
    assert fechamento_da_fatura(cartao(fecha=25, vence=5), date(2026, 9, 5)) == date(2026, 8, 25)


def test_a_fatura_soma_o_ciclo_ja_lancado_e_estima_os_dias_que_faltam():
    # três ciclos fechados com R$ 10 por dia; a fatura de 22/out fecha em 15/out
    historico = [lancamento(date(2026, 6, 16) + timedelta(days=i), -1000) for i in range(0, 92)]
    atual = [lancamento(date(2026, 9, 16) + timedelta(days=i), -1000) for i in range(0, 4)]  # 16 a 19/set
    hoje = date(2026, 9, 20)

    _, fatura = faturas_previstas([cartao(15, 22)], [*historico, *atual], hoje, 60)

    assert fatura.vencimento == date(2026, 10, 22)
    assert fatura.fechamento == date(2026, 10, 15)
    assert fatura.lancado_centavos == 4000
    assert fatura.estimado_centavos == 26 * 1000  # 20/set a 15/out: 26 dias
    assert fatura.valor_centavos == 30000


def test_fatura_que_vence_hoje_ja_esta_toda_lancada():
    compras = [lancamento(date(2026, 8, 16) + timedelta(days=i), -500) for i in range(0, 30)]

    (fatura,) = faturas_previstas([cartao(15, 22)], compras, date(2026, 9, 22), 30)

    assert fatura.vencimento == date(2026, 9, 22)
    assert fatura.estimado_centavos == 0
    assert fatura.lancado_centavos == 500 * 30


def test_so_conta_compra_no_cartao_certo_e_nunca_o_que_veio_depois_de_hoje():
    outras = [
        lancamento(date(2026, 9, 1), -9999, conta="CARTAO_2"),
        lancamento(date(2026, 9, 1), 5000),  # estorno
        lancamento(date(2026, 9, 2), -700, forma=FormaPagamento.PIX),
        lancamento(date(2026, 9, 30), -8000),  # depois de hoje
        lancamento(date(2026, 9, 3), -1200),
    ]

    (fatura,) = faturas_previstas([cartao(15, 22)], outras, date(2026, 9, 20), 30)

    assert fatura.lancado_centavos == 1200


def test_cartao_sem_compras_nao_gera_fatura():
    assert faturas_previstas([cartao()], [], date(2026, 9, 20), 30) == ()


def _conta_corrente(inicio: date, dias: int) -> list[Transacao]:
    pix = FormaPagamento.PIX
    salario = [lancamento(date(2026, m, 5), 500000, pix, "CC", "SALARIO EMPRESA") for m in range(5, 11)]
    gastos = [lancamento(inicio + timedelta(days=i), -4000, pix, "CC", f"MERCADO {i % 3}") for i in range(dias)]
    return [*salario, *gastos]


def test_a_fatura_entra_no_dia_do_vencimento_da_previsao_e_aparece_nas_causas_do_furo():
    conta = _conta_corrente(date(2026, 5, 1), 160)
    compras = [lancamento(date(2026, 8, 16) + timedelta(days=i), -10000) for i in range(0, 50)]
    c = cartao(15, 22)
    hoje = date(2026, 10, 7)
    faturas = faturas_previstas([c], compras, hoje, 30)

    sem = prever(conta, hoje, 30, 200000)
    com = prever(conta, hoje, 30, 200000, faturas)

    assert sem is not None
    assert com is not None
    assert faturas
    dia = next(d for d in com.dias if d.data == faturas[0].vencimento)
    base = next(d for d in sem.dias if d.data == faturas[0].vencimento)
    assert dia.saidas_centavos - base.saidas_centavos == faturas[0].valor_centavos
    assert com.faturas == faturas
    assert com.furo is not None
    assert any(x.descricao == "Fatura do cartão Cartão 1" for x in com.furo.causas)


def test_o_pagamento_de_fatura_que_ja_esta_na_conta_nao_conta_duas_vezes():
    conta = _conta_corrente(date(2026, 5, 1), 160)
    pagamentos = [
        lancamento(date(2026, m, 22), -80000, FormaPagamento.PIX, "CC", "PAGAMENTO FATURA CARTAO")
        for m in range(6, 11)
    ]
    hoje = date(2026, 10, 25)
    fatura = faturas_previstas(
        [cartao(15, 22)], [lancamento(date(2026, 10, 16), -50000)], hoje, 30
    )

    com = prever([*conta, *pagamentos], hoje, 30, 0, fatura)
    sem_cartoes = prever([*conta, *pagamentos], hoje, 30, 0)

    assert com is not None
    assert sem_cartoes is not None
    assert not any("FATURA" in r.descricao for r in com.recorrentes)
    assert any("FATURA" in r.descricao for r in sem_cartoes.recorrentes)
