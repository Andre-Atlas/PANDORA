"""Motor do que entra e do que sai: salário separado das outras entradas e fatura paga sem o detalhe do cartão."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from pandora_api.dominio.orcamento import montar_orcamento
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.renda import _pagador, salarios
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, OrigemCategoria, Transacao

EMPRESA = "Transferência Recebida - INSTITUTO DE PESQUISAS AURORA - 11.444.777/0001-61 - BCO DO BRASIL S.A."
FAMILIA = "Transferência recebida pelo Pix - *** - *** - BCO BRADESCO S.A. (0237) *** ***"


def _t(
    mes: int,
    dia: int,
    valor: int,
    descricao: str,
    categoria: Categoria,
    forma: FormaPagamento = FormaPagamento.PIX,
    essencial: bool = False,
) -> Transacao:
    return Transacao(
        id=uuid4(),
        conta_id="conta",
        data_hora=datetime(2026, mes, dia, 12, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=valor,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        mcc=None,
        categoria=categoria,
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=0.9,
        versao_modelo="teste",
        essencial=essencial,
    )


def _extrato() -> list[Transacao]:
    """O formato do extrato real (#154): bolsa mensal de empresa e Pix da família de valor variado."""
    return [
        _t(8, 3, 175_000, FAMILIA, Categoria.RENDA),
        _t(9, 2, 182_000, FAMILIA, Categoria.RENDA),
        _t(9, 28, 138_000, EMPRESA, Categoria.RENDA),
        _t(10, 28, 138_000, EMPRESA, Categoria.RENDA),
        _t(11, 3, 64_000, FAMILIA, Categoria.RENDA),
        _t(11, 25, 11_000, FAMILIA, Categoria.RENDA),
        _t(11, 27, 138_000, EMPRESA, Categoria.RENDA),
        _t(11, 2, -139_027, "Pagamento de fatura", Categoria.TRANSFERENCIA),
        _t(11, 6, -30_000, "Aluguel", Categoria.MORADIA, essencial=True),
    ]


def test_salario_e_a_entrada_que_se_repete_do_mesmo_pagador():
    transacoes = _extrato()
    ids = salarios(transacoes)
    assert {t.valor_centavos for t in transacoes if t.id in ids} == {138_000}
    assert len(ids) == 3


def test_pix_da_familia_de_valor_variado_nao_e_salario():
    """Mesmo pagador todo mês, mas 1.750, 1.820, 640 e 110: ninguém conta com isso como salário."""
    assert not salarios([t for t in _extrato() if t.descricao_mascarada == FAMILIA])


def test_salario_com_valor_que_varia_um_pouco_continua_salario():
    transacoes = [_t(m, 5, valor, EMPRESA, Categoria.RENDA) for m, valor in ((8, 300_000), (9, 320_000), (10, 290_000))]
    assert len(salarios(transacoes)) == 3


def test_descricao_que_diz_salario_basta_num_mes_so():
    t = _t(10, 5, 250_000, "CRED SALARIO EMPRESA X", Categoria.RENDA)
    assert salarios([t]) == {t.id}


def test_saida_e_transferencia_nunca_sao_salario():
    transacoes = [_t(m, 5, -138_000, EMPRESA, Categoria.MORADIA) for m in (8, 9, 10)]
    transacoes += [_t(m, 5, 138_000, EMPRESA, Categoria.TRANSFERENCIA) for m in (8, 9, 10)]
    assert not salarios(transacoes)


def test_raio_x_separa_salario_e_folga_conta_so_com_ele():
    rx = montar_raio_x("2026-11", _extrato())
    assert rx.renda_centavos == 213_000
    assert rx.salario_centavos == 138_000
    assert rx.outras_entradas_centavos == 75_000
    assert rx.folga_centavos == 138_000 - 30_000


def test_mes_sem_salario_usa_a_renda_inteira_na_folga():
    rx = montar_raio_x("2026-08", _extrato())
    assert rx.salario_centavos == 0
    assert rx.folga_centavos == rx.renda_centavos == 175_000


def test_orcamento_usa_a_mesma_base_da_folga():
    transacoes = _extrato()
    meses = [montar_raio_x(m, transacoes) for m in ("2026-09", "2026-10", "2026-11")]
    orcamento = montar_orcamento(meses, "2026-12", None)
    assert orcamento is not None
    assert orcamento.renda_centavos == 138_000


def test_fatura_paga_sem_as_compras_do_cartao_conta_como_gasto():
    rx = montar_raio_x("2026-11", _extrato())
    assert rx.fatura_sem_detalhe_centavos == 139_027
    assert rx.gastos_centavos == 139_027 + 30_000
    # Não é essencial: o Mínimo Existencial não muda.
    assert rx.minimo_existencial_centavos == 30_000


def test_com_as_compras_do_cartao_a_fatura_volta_a_ser_transferencia():
    compra = _t(11, 10, -5_000, "MERCADO", Categoria.ALIMENTACAO, FormaPagamento.CARTAO_CREDITO)
    rx = montar_raio_x("2026-11", [*_extrato(), compra])
    assert rx.fatura_sem_detalhe_centavos == 0
    assert rx.gastos_centavos == 30_000 + 5_000


def test_estorno_da_fatura_nao_vira_gasto():
    estorno = _t(11, 10, -2_000, "Estorno de fatura", Categoria.TRANSFERENCIA)
    assert montar_raio_x("2026-11", [*_extrato(), estorno]).fatura_sem_detalhe_centavos == 139_027


def test_pix_de_pessoa_com_valor_parecido_todo_mes_nao_e_salario():
    """Caso real: a mesada de R$ 1.900 e R$ 2.000 se repetia e passava na frente da bolsa de R$ 1.500."""
    transacoes = [_t(8, 3, 190_000, FAMILIA, Categoria.RENDA), _t(9, 2, 200_000, FAMILIA, Categoria.RENDA)]
    transacoes += [_t(m, 3, 150_000, "Transferência Recebida|***", Categoria.RENDA) for m in (10, 11)]
    assert not salarios(transacoes)


def test_entrada_sem_pagador_no_texto_nao_e_salario():
    transacoes = [_t(m, 2, 100_000, "Transferência Recebida", Categoria.RENDA) for m in (6, 7, 8)]
    assert not salarios(transacoes)


def test_mascara_diferente_na_agencia_continua_o_mesmo_pagador():
    """Caso real: a bolsa de novembro veio com 'Agência: 3360' no texto e deixou de ser reconhecida."""
    base = "Transferência Recebida - INSTITUTO DE PESQUISAS ELDORADO - *** - BCO DO BRASIL S.A. (0001) "
    transacoes = [
        _t(9, 28, 150_000, base + "*** ***", Categoria.RENDA),
        _t(10, 28, 150_000, base + "*** ***", Categoria.RENDA),
        _t(11, 27, 150_000, base + "Agência: 3360 ***", Categoria.RENDA),
    ]
    assert len(salarios(transacoes)) == 3


@pytest.mark.parametrize(
    ("descricao", "pagador"),
    [
        (EMPRESA, "INSTITUTO DE PESQUISAS AURORA"),
        (FAMILIA, None),
        ("Transferência recebida pelo Pix *** - *** - BCO DO BRASIL S.A. (0001) *** ***", None),
        ("Transferência Recebida|***", None),
        ("Transferência Recebida", None),
        ("PIX RECEBIDO EMPRESA X LTDA", "EMPRESA X LTDA"),
    ],
)
def test_pagador_sai_do_texto_sem_dados_do_banco(descricao, pagador):
    assert _pagador(descricao) == pagador
