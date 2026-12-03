"""A primeira fatura (RF06, RF13): o pagamento mínimo, o que se repete e as parcelas que vêm."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from test_diagnostico import consentido, lancar, mes_a_mes, mov  # noqa: F401

from pandora_api.dominio.cartao import (
    PedidoDeMinimo,
    assinaturas,
    dividir_renda,
    linha_do_tempo,
    pedido_de_minimo,
    simular_minimo,
)
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.transacao import Categoria, FormaPagamento, Parcela

HOJE = date(2026, 11, 10)
TAXA = Decimal("445.99")
OUTUBRO = date(2026, 10, 1)


def cartao(dia: date, valor: int, descricao: str, categoria=Categoria.COMPRAS_IMPULSO, parcela=None):
    t = mov(dia, valor, descricao, categoria, forma=FormaPagamento.CARTAO_CREDITO, essencial=False)
    return replace(t, parcela=parcela)


# --- o pagamento mínimo ------------------------------------------------------


def test_pagar_o_minimo_leva_o_resto_para_o_rotativo():
    s = simular_minimo(80_000, TAXA, OUTUBRO)

    assert (s.minimo_centavos, s.minimo_informado, s.no_rotativo_centavos) == (12_000, False, 68_000)
    # 445,99% ao ano são cerca de 15,2% ao mês
    assert 10_200 < s.juros_do_mes_centavos < 10_500
    assert s.proxima_centavos == 68_000 + s.juros_do_mes_centavos
    assert s.teto_dos_juros_centavos == 68_000
    assert s.maximo_total_centavos == 12_000 + 2 * 68_000
    assert s.meses_ate_o_teto == 5


def test_os_juros_nunca_passam_do_teto():
    s = simular_minimo(100_000, Decimal("1000000"), OUTUBRO, 15_000)

    assert s.juros_do_mes_centavos == s.teto_dos_juros_centavos == 85_000
    assert s.minimo_informado and s.meses_ate_o_teto == 1


def test_taxa_zero_nao_tem_prazo_ate_o_teto():
    s = simular_minimo(100_000, Decimal("0"), OUTUBRO)

    assert (s.juros_do_mes_centavos, s.meses_ate_o_teto) == (0, None)


@pytest.mark.parametrize("fatura, minimo", [(0, None), (-100, None), (50_000, 50_000), (50_000, 60_000), (50_000, 0)])
def test_valores_que_nao_fazem_conta_sao_recusados(fatura, minimo):
    with pytest.raises(RespostaInvalida):
        simular_minimo(fatura, TAXA, OUTUBRO, minimo)


@pytest.mark.parametrize(
    "mensagem, pedido",
    [
        ("Minha fatura veio 480 e o mínimo é 72. Posso pagar só o mínimo?", PedidoDeMinimo(48_000, 7_200)),
        ("e se eu pagar só o mínimo de uma fatura de R$ 1.250,90?", PedidoDeMinimo(125_090, None)),
        ("Posso pagar o mínimo? São 600 reais", PedidoDeMinimo(60_000, None)),
        ("O que acontece se eu pagar o mínimo da fatura?", PedidoDeMinimo(None, None)),
        ("Chegou a fatura de 300 reais, pago o minimo de 45 reais?", PedidoDeMinimo(30_000, 4_500)),
        ("A fatura vence 10/12, posso pagar o mínimo?", PedidoDeMinimo(None, None)),
    ],
)
def test_reconhece_a_pergunta_do_minimo(mensagem, pedido):
    assert pedido_de_minimo(mensagem) == pedido


@pytest.mark.parametrize(
    "mensagem",
    [
        "Recebo um salário mínimo, consigo pagar a fatura de 300?",
        "Quem paga o salário mínimo?",
        "O que é mínimo existencial?",
        "Quanto preciso guardar no mínimo para a reserva?",
        "Minha fatura veio 480 reais",
        "Paguei a fatura toda",
    ],
)
def test_outras_frases_com_minimo_nao_viram_conta(mensagem):
    assert pedido_de_minimo(mensagem) is None


# --- assinaturas -------------------------------------------------------------


def test_servico_conhecido_e_cobranca_repetida_no_cartao_sao_assinaturas():
    transacoes = [
        cartao(date(2026, 11, 2), -2_190, "SPOTIFY", Categoria.LAZER),
        cartao(date(2026, 9, 8), -2_990, "CLUBE DO LIVRO XIS"),
        cartao(date(2026, 10, 8), -2_990, "CLUBE DO LIVRO XIS"),
        cartao(date(2026, 10, 15), -9_000, "LOJA DE ROUPA"),
    ]

    achadas = assinaturas(transacoes, HOJE)

    assert [(a.descricao, a.valor_centavos, a.meses_vistos) for a in achadas] == [
        ("CLUBE DO LIVRO XIS", 2_990, 2),
        ("SPOTIFY", 2_190, 1),
    ]
    assert achadas[0].ultima == date(2026, 10, 8)


def test_servico_conhecido_com_categoria_errada_continua_assinatura():
    """Teste de uso de 03/12/2026: só a Disney aparecia, as outras tinham saído como alimentação, moradia e aposta."""
    DEBITO, AUTOMATICO = FormaPagamento.CARTAO_DEBITO, FormaPagamento.DEBITO_AUTOMATICO
    transacoes = [
        mov(date(2026, 11, 8), -2_190, "COMPRA DEBITO SPOTIFY", Categoria.ALIMENTACAO, forma=DEBITO),
        mov(date(2026, 11, 14), -2_990, "COMPRA DEBITO HBO MAX", Categoria.MORADIA, forma=DEBITO),
        mov(date(2026, 11, 3), -4_490, "COMPRA DEBITO NETFLIX.COM", Categoria.APOSTAS_BETS),
        mov(date(2026, 11, 5), -11_990, "DEB AUT SMART FIT", Categoria.TRANSPORTE, forma=AUTOMATICO),
        mov(date(2026, 11, 3), -987, "JUROS NETFLIX", Categoria.DIVIDA_JUROS),
        mov(date(2026, 11, 6), -88_000, "PIX ALUGUEL", Categoria.MORADIA, forma=FormaPagamento.PIX),
    ]

    assert [a.descricao for a in assinaturas(transacoes, HOJE)] == [
        "DEB AUT SMART FIT",
        "COMPRA DEBITO NETFLIX.COM",
        "COMPRA DEBITO HBO MAX",
        "COMPRA DEBITO SPOTIFY",
    ]


def test_nao_vira_assinatura_o_que_e_da_casa_parcela_ou_compra_repetida_no_mes():
    transacoes = [
        mov(date(2026, 9, 10), -12_000, "ALUGUEL", Categoria.MORADIA, forma=FormaPagamento.DEBITO_AUTOMATICO),
        mov(date(2026, 10, 10), -12_000, "ALUGUEL", Categoria.MORADIA, forma=FormaPagamento.DEBITO_AUTOMATICO),
        cartao(date(2026, 9, 3), -15_900, "CELULAR PARC 01/12", parcela=Parcela(1, 12)),
        cartao(date(2026, 10, 3), -15_900, "CELULAR PARC 02/12", parcela=Parcela(2, 12)),
        cartao(date(2026, 10, 4), -1_500, "LANCHONETE"),
        cartao(date(2026, 10, 18), -1_500, "LANCHONETE"),
        cartao(date(2026, 9, 18), -1_500, "LANCHONETE"),
        mov(date(2026, 9, 20), -5_000, "PIX PARA FULANO", Categoria.COMPRAS_IMPULSO),
        mov(date(2026, 10, 20), -5_000, "PIX PARA FULANO", Categoria.COMPRAS_IMPULSO),
        cartao(date(2026, 5, 8), -3_000, "NETFLIX"),
    ]

    assert assinaturas(transacoes, HOJE) == ()


# --- a linha do tempo e a divisão --------------------------------------------


def test_linha_do_tempo_vai_ate_a_ultima_parcela():
    transacoes = [
        cartao(date(2026, 10, 5), -15_900, "SMARTPHONE PARC 01/03", parcela=Parcela(1, 3)),
        cartao(date(2026, 11, 5), -15_900, "SMARTPHONE PARC 02/03", parcela=Parcela(2, 3)),
    ]

    linha = linha_do_tempo(transacoes, [], HOJE, 140_000)

    (dezembro,) = linha
    assert (dezembro.mes, dezembro.total_centavos, dezembro.quantas) == ("2026-12", 15_900, 1)
    assert dezembro.percentual_da_renda == Decimal("11.4")
    assert len(dezembro.terminam) == 1


def test_parcela_ainda_nao_cobrada_no_mes_corrente_aparece_primeiro():
    outubro = [cartao(date(2026, 10, 25), -15_900, "SMARTPHONE PARC 01/03", parcela=Parcela(1, 3))]

    linha = linha_do_tempo(outubro, [], HOJE, 140_000)

    assert [(m.mes, m.total_centavos) for m in linha] == [("2026-11", 15_900), ("2026-12", 15_900)]
    assert linha[1].terminam


def test_sem_parcela_a_linha_vem_vazia_e_sem_renda_nao_ha_percentual():
    assert linha_do_tempo(mes_a_mes(), [], HOJE, None) == ()

    uma = [cartao(date(2026, 11, 5), -10_000, "TENIS PARC 01/02", parcela=Parcela(1, 2))]
    assert linha_do_tempo(uma, [], HOJE, None)[0].percentual_da_renda is None


def test_divisao_50_30_20_fecha_a_renda():
    d = dividir_renda(140_001, 90_000)

    assert (d.essencial_centavos, d.desejos_centavos, d.guardar_centavos) == (70_000, 42_000, 28_001)
    assert d.essencial_centavos + d.desejos_centavos + d.guardar_centavos == d.renda_centavos


# --- API ---------------------------------------------------------------------


def test_primeira_fatura_pela_api(consentido, lancar):  # noqa: F811
    lancar(mes_a_mes(renda=140_000, aluguel=40_000, meses=(8, 9, 10), mercado=5_000))
    lancar([cartao(date(2026, 11, 3), -15_900, "SMARTPHONE PARC 01/12", parcela=Parcela(1, 12))])
    lancar([cartao(date(2026, 11, 4), -2_190, "SPOTIFY", Categoria.LAZER)])

    f = consentido.get("/orcamento/fatura").json()

    assert [a["descricao"] for a in f["assinaturas"]] == ["SPOTIFY"]
    assert len(f["linha"]) == 11 and f["linha"][0]["mes"] == "2026-12"
    assert f["linha"][-1]["terminam"]
    assert f["renda_centavos"] == 140_000 and f["divisao"]["guardar_centavos"] == 28_000
    assert f["calculo"]["fonte"] == "motor_deterministico"


def test_sem_extrato_nem_divida_a_tela_pede_dados(consentido):  # noqa: F811
    assert consentido.get("/orcamento/fatura").status_code == 409


def test_minimo_pela_api(autenticado, taxas):
    r = autenticado.post("/cartao/minimo", json={"fatura_centavos": 80_000, "minimo_centavos": 10_000})

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["no_rotativo_centavos"] == 70_000 and corpo["referencia"] == "2026-10-01"
    assert corpo["calculo"]["entradas"]

    maior_que_a_fatura = {"fatura_centavos": 80_000, "minimo_centavos": 90_000}
    assert autenticado.post("/cartao/minimo", json=maior_que_a_fatura).status_code == 422
    taxas.fora_do_ar = True
    assert autenticado.post("/cartao/minimo", json={"fatura_centavos": 80_000}).status_code == 503


def test_minimo_exige_conta(cliente):
    assert cliente.post("/cartao/minimo", json={"fatura_centavos": 80_000}).status_code == 401


def test_a_pergunta_na_conversa_leva_a_conta_do_minimo(autenticado, assistente):
    r = autenticado.post("/chat", json={"pergunta": "Minha fatura veio 480 reais, posso pagar só o mínimo?"})

    assert r.status_code == 200, r.text
    (pedido,) = assistente.pedidos
    assert pedido.contexto.minimo.fatura_centavos == 48_000
    assert pedido.contexto.minimo.no_rotativo_centavos == 40_800
    assert not pedido.contexto.minimo_sem_valor


def test_sem_o_valor_da_fatura_a_conversa_nao_inventa(autenticado, assistente):
    autenticado.post("/chat", json={"pergunta": "O que acontece se eu pagar o mínimo da fatura?"})

    contexto = assistente.pedidos[0].contexto
    assert contexto.minimo is None and contexto.minimo_sem_valor
