"""Razão social de intermediadora e financeira não é pessoa: a máscara não pode apagá-la (RF04), nem deixar nome de pessoa passar (RNF01)."""
import pytest

from pandora_ingestion.mascara import mascarar


@pytest.mark.parametrize(
    "bruto",
    [
        "PIX ENVIADO ZETA FINANCEIRA",
        "PIX ENVIADO OMEGA ENTRETENIMENTO",
        "PIX ENVIADO ALFA RECEBIVEIS",
        "PIX ENVIADO BETA SECURITIZADORA",
        "PIX ENVIADO GAMA INVESTIMENTOS",
    ],
)
def test_razao_social_com_palavra_de_empresa_nao_e_mascarada(bruto):
    assert mascarar(bruto) == bruto


@pytest.mark.parametrize(
    "bruto",
    [
        "PIX ENVIADO ZETA INTERMEDIACOE",  # o banco cortou "INTERMEDIACOES"
        "PIX ENVIADO OMEGA PARTICIPACO",
        "PIX ENVIADO ALFA ENTRETENIMEN",
    ],
)
def test_razao_social_cortada_pelo_banco_nao_e_mascarada(bruto):
    assert mascarar(bruto) == bruto


@pytest.mark.parametrize(
    "bruto",
    [
        "PIX ENVIADO MARIA APARECIDA BORGES",
        "PIX ENVIADO JOAO PEREIRA DA SILVA",
        "PIX ENVIADO CARLOS SERVICO",  # 7 letras: abaixo do mínimo para nome cortado, continua pessoa
        "Transferência enviada pelo Pix|ANA CLARA SOUZA",
    ],
)
def test_nome_de_pessoa_continua_mascarado(bruto):
    assert "***" in mascarar(bruto)
    for pedaco in ("MARIA", "APARECIDA", "BORGES", "JOAO", "PEREIRA", "SILVA", "CARLOS", "SERVICO", "CLARA", "SOUZA"):
        assert pedaco not in mascarar(bruto).upper().replace("SERVICOS", "")
