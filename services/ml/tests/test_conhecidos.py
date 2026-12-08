"""Lojas e MCC conhecidos: o que o dataset sintético não ensina (sem precisar do LightGBM)."""

import pytest

from pandora_ml.classificador.conhecidos import moradia_fixa, palpite_fraco_de_divida, pela_marca, pelo_mcc
from pandora_ml.classificador.features import normalizar_descricao


@pytest.mark.parametrize(
    ("descricao", "categoria"),
    [
        ("Ifd*Ifood Club", "ALIMENTACAO"),
        ("UBER EATS PEDIDO", "ALIMENTACAO"),
        ("Uber *Uber *Trip", "TRANSPORTE"),
        ("Amazonprimebr", "LAZER"),
        ("Amazonmktplc*Ankerinno 1/4", "COMPRAS_IMPULSO"),
        ("Mercadolivre*3produto", "COMPRAS_IMPULSO"),
        ("Dl Google Crunchyroll", "LAZER"),
        ("Propark Estacionamen", "TRANSPORTE"),
        ("Conta Vivo", "UTILIDADES"),
        ("Drogasil 1234", "SAUDE"),
        ("IOF de compra internacional - Netflix", "DIVIDA_JUROS"),
        ("Google Moovit", "TRANSPORTE"),
        ("Drogacenter Exemplo", "SAUDE"),
        ("Atacadao Drogaria Exemplo", "SAUDE"),
        ("Atacadao Central", "ALIMENTACAO"),
        ("Loja Oboticario", "COMPRAS_IMPULSO"),  # "botica" não é ótica
        ("Otica Central", "SAUDE"),
    ],
)
def test_marcas_conhecidas(descricao, categoria):
    assert pela_marca(normalizar_descricao(descricao)) == categoria


@pytest.mark.parametrize(
    "descricao",
    ["ASSINATURA STREAMING VIDEO", "COPIAS MATERIAIS", "PIX ENVIADO CASA E UTILIDADES DOMESTICAS", "TRANSPORTADORA"],
)
def test_palavra_comum_nao_casa_marca(descricao):
    assert pela_marca(normalizar_descricao(descricao)) is None


def test_mcc_de_leitura_unica_e_os_ambiguos():
    assert pelo_mcc("5814") == "ALIMENTACAO"
    assert pelo_mcc("7523") == "TRANSPORTE"
    assert pelo_mcc("5943") is None  # papelaria: escola ou MEI
    assert pelo_mcc("5499") is None  # alimentos diversos: diz pouco


def test_palpite_de_divida_so_cede_quando_e_fraco_e_o_texto_nao_fala_em_divida():
    assert palpite_fraco_de_divida("LOJA OBOTICARIO", 0.78)
    assert palpite_fraco_de_divida("CASA DE CARNES", 0.3)
    assert not palpite_fraco_de_divida("LOJA OBOTICARIO", 0.95)
    assert not palpite_fraco_de_divida("PAGAMENTO FATURA CARTAO RENNER", 0.5)
    assert not palpite_fraco_de_divida("EMPRESTIMO PESSOAL CARREFOUR", 0.5)


@pytest.mark.parametrize(
    ("descricao", "fixa"),
    [
        ("PIX ENVIADO ALUGUEL APTO 12 IMOBILIARIA", True),
        ("BOLETO CONDOMÍNIO EDIFÍCIO SOL", True),
        ("IPTU 2026 PARCELA 3", True),
        ("QuintoAndar Aluguel", True),
        ("COMPRA DEBITO TELHA NORTE REFORMA", False),
        ("ALUGUEIS DE BRINQUEDOS FESTA", False),
    ],
)
def test_moradia_fixa(descricao, fixa):
    assert moradia_fixa(normalizar_descricao(descricao)) is fixa
