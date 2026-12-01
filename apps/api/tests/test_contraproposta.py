"""Mensagem de contraproposta ao credor (RF17)."""

from datetime import date

import pytest
from test_dividas import NOVA, analisada, orcamento

from pandora_api.dominio.contraproposta import meses_para_quitar, montar_contraproposta
from pandora_api.dominio.divida import Modalidade
from pandora_api.dominio.financeiro import anual_para_mensal
from pandora_api.dominio.plano import Metodo, montar_plano

HOJE = date(2026, 11, 10)


def _mensal(anual):
    return anual_para_mensal(anual / 100)


def carta(alvo, *outras, folga=75_000):
    dividas = [alvo, *outras]
    plano = montar_plano(dividas, orcamento(285_000, 285_000 - folga), Metodo.AVALANCHE)
    return montar_contraproposta(alvo, plano, HOJE)


def test_propoe_a_parcela_do_plano_com_a_media_do_banco_central():
    alvo = analisada(
        credor="Cartão Alfa", modalidade=Modalidade.ROTATIVO_CARTAO, saldo=300_000, cet="600",
        saldo_original_centavos=120_000,
    )

    c = carta(alvo)

    assert (c.parcela_centavos, c.comeca_em) == (75_000, None)
    assert c.taxa_proposta_anual == alvo.media_bcb_anual
    assert c.meses == meses_para_quitar(300_000, 75_000, _mensal(alvo.media_bcb_anual))[0]
    for trecho in (
        "À Cartão Alfa,",
        "[seu nome completo], CPF [seu CPF]",
        "parcelas de R$ 750,00 por mês",
        "juros de até 445,99% a.a.",
        "SGS 22022",
        "informada para esta dívida é de 600,00% a.a.",
        "Lei 14.690/2023, art. 28",
        "passa desse limite em R$ 600,00",
        "arts. 104-A e 104-C",
    ):
        assert trecho in c.texto, trecho
    assert "a.a.." not in c.texto, "a taxa já termina em ponto"


def test_taxa_ja_abaixo_da_media_nao_e_aumentada():
    c = carta(analisada(saldo=100_000, cet="40"))

    assert str(c.taxa_proposta_anual) == "40"
    assert "não maiores que 40,00% a.a." in c.texto and "Hoje a taxa informada" not in c.texto
    assert "Lei 14.690" not in c.texto


def test_credor_que_o_plano_alcanca_depois_recebe_a_data_e_o_pedido_de_pausa():
    cara = analisada(credor="Cara", saldo=150_000, cet="400")
    barata = analisada(credor="Barata", saldo=200_000, cet="30")

    c = carta(barata, cara)

    assert c.comeca_em and c.comeca_em > "2026-11"
    # A parcela proposta é a do mês em que a dívida passa a ser a da vez, não a sobra do primeiro.
    assert c.parcela_centavos == 75_000
    assert f"a partir de {c.comeca_em[5:]}/{c.comeca_em[:4]}" in c.texto
    assert "suspensão de juros, multa e cobrança até a primeira parcela" in c.texto


def test_sem_sobra_no_mes_nao_inventa_parcela():
    c = carta(analisada(saldo=100_000, cet="90"), folga=0)

    assert (c.parcela_centavos, c.meses, c.comeca_em) == (None, None, None)
    assert "não sobra renda" in c.texto and "parcelas de" not in c.texto
    assert any("Defensoria" in o for o in c.observacoes)


def test_prazo_acima_de_cinco_anos_e_avisado():
    c = carta(analisada(saldo=3_000_000, cet="20"), folga=60_000)

    assert c.meses > 60
    assert any("desconto no saldo" in o for o in c.observacoes)


def test_parcela_que_nao_cobre_os_juros_e_avisada():
    c = carta(analisada(saldo=5_000_000, cet="20"), folga=60_000)

    assert c.parcela_centavos == 60_000 and c.meses is None
    assert any("não cobre os juros" in o for o in c.observacoes)
    assert "parcelas de R$ 600,00 por mês;" in c.texto


def test_financiamento_imobiliario_nao_cita_a_repactuacao():
    c = carta(analisada(modalidade=Modalidade.FINANCIAMENTO_IMOVEL, saldo=900_000, cet="12"))

    assert "104-C" not in c.texto
    assert any("fora da repactuação" in o for o in c.observacoes)


# --- API --------------------------------------------------------------------


@pytest.fixture
def consentido(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


def test_rota_pede_renda_e_nao_mostra_divida_alheia(consentido, cliente):
    divida = consentido.post("/dividas", json=NOVA).json()["id"]
    assert consentido.get(f"/dividas/{divida}/contraproposta").status_code == 409, "sem renda"
    consentido.patch("/perfil", json={"renda_mensal_centavos": 285_000, "gasto_essencial_centavos": 210_000})

    r = consentido.get(f"/dividas/{divida}/contraproposta")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["parcela_centavos"] == 75_000 and corpo["credor"] == "Banco Alfa"
    assert "[seu CPF]" in corpo["texto"] and "carla@exemplo.com" not in corpo["texto"]
    assert corpo["calculo"]["fonte"] == "motor_deterministico"

    cliente.post("/auth/cadastro", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"})
    token = cliente.post("/auth/sessoes", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"}).json()["token"]
    assert cliente.get(
        f"/dividas/{divida}/contraproposta", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 404
