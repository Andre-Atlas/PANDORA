"""Troca de dívida cara por barata (RF06): o caso do Rafael, a portabilidade e a condição do limite."""

from decimal import Decimal

import pytest
from test_dividas import analisada

from pandora_api.dominio.divida import Modalidade
from pandora_api.dominio.erros import DadosInsuficientes, RespostaInvalida
from pandora_api.dominio.financeiro import mensal_para_anual
from pandora_api.dominio.pedido_de_troca import pede_troca
from pandora_api.dominio.troca import PedidoDeTroca, simular_troca

D = Decimal


def ao_ano(mensal: str) -> str:
    return str((mensal_para_anual(D(mensal) / 100) * 100).quantize(D("0.01")))


def do_rafael(**parcelas):
    cheque = analisada(credor="Banco A cheque", modalidade=Modalidade.CHEQUE_ESPECIAL, saldo=260_000, cet=ao_ano("7.9"))
    pessoal = analisada(
        credor="Banco A empréstimo",
        saldo=600_000,
        cet=ao_ano("5.2"),
        parcela_mensal_centavos=52_000,
        **parcelas,
    )
    consignado = analisada(
        credor="Banco B",
        modalidade=Modalidade.CONSIGNADO,
        saldo=1_800_000,
        cet=ao_ano("1.85"),
        parcela_mensal_centavos=64_000,
    )
    return [cheque, pessoal, consignado]


def test_rafael_troca_cheque_e_emprestimo_pela_taxa_do_consignado_dele():
    t = simular_troca(do_rafael(), PedidoDeTroca(margem_livre_centavos=45_000))

    assert [(i.credor, i.mensal_centavos, i.so_juros) for i in t.dividas] == [
        ("Banco A cheque", 20_540, True),
        ("Banco A empréstimo", 52_000, False),
    ]
    assert t.mensal_hoje_centavos == 72_540
    assert t.acaba_em_meses is None
    assert (t.novo.valor_centavos, t.novo.juros_mensal_percentual, t.novo.taxa_informada) == (860_000, D("1.85"), False)
    # 8.600 × 0,0185 ÷ (1 − 1,0185^−36) = 329,33, a conta da ficha (~R$ 329, economia de ~R$ 396).
    assert t.novo.parcela_centavos == 32_933
    assert t.diferenca_mensal_centavos == 39_607
    assert t.cabe_na_margem is True
    assert t.novo.total_centavos == 860_000 + t.novo.juros_centavos


def test_o_mesmo_prazo_mostra_que_o_cheque_so_com_juros_nao_acaba():
    t = simular_troca(do_rafael(), PedidoDeTroca())

    # 36 meses × R$ 205,40 de juros, mais os juros do empréstimo pessoal até quitar.
    assert t.no_prazo.ainda_deve_centavos == 260_000
    assert t.no_prazo.juros_centavos > 36 * 20_540
    assert t.no_prazo.pago_centavos == t.no_prazo.juros_centavos + 600_000


def test_pagando_o_mesmo_que_hoje_quita_bem_antes():
    t = simular_troca(do_rafael(), PedidoDeTroca())

    assert t.pagando_o_mesmo.meses == 14
    assert t.pagando_o_mesmo.juros_centavos < t.novo.juros_centavos


def test_com_cheque_especial_reduzir_o_limite_e_condicao():
    t = simular_troca(do_rafael(), PedidoDeTroca(limite_novo_centavos=50_000))

    volta = t.se_o_limite_voltar
    assert volta.limite_novo_centavos == 50_000
    assert volta.mensal_centavos == t.novo.parcela_centavos + 20_540
    assert volta.divida_total_centavos == 860_000 + 260_000


def test_sem_cheque_especial_nao_ha_condicao_do_limite():
    dividas = do_rafael()
    t = simular_troca(dividas, PedidoDeTroca(divida_ids=(dividas[1].divida.id,)))

    assert t.se_o_limite_voltar is None
    assert t.novo.valor_centavos == 600_000


def test_prazo_mais_longo_e_avisado():
    t = simular_troca(do_rafael(parcelas_restantes=19), PedidoDeTroca())

    assert any("acabaria em 19 meses" in a and "vai até 36" in a for a in t.avisos)
    assert t.dividas[1].meses_restantes == 19


def test_portabilidade_mantem_o_prazo_que_falta():
    t = simular_troca(do_rafael(parcelas_restantes=19), PedidoDeTroca(juros_portabilidade_mensal=D("3")))

    (p,) = t.portabilidades
    assert (p.credor, p.meses, p.parcela_atual_centavos) == ("Banco A empréstimo", 19, 52_000)
    # 6.000 × 0,03 ÷ (1 − 1,03^−19) = 418,88.
    assert p.parcela_nova_centavos == 41_888
    assert p.juros_novos_centavos < p.juros_atuais_centavos


def test_portabilidade_com_parcela_menor_e_mais_juros_e_avisada():
    t = simular_troca(do_rafael(parcelas_restantes=19), PedidoDeTroca(juros_portabilidade_mensal=D("5.5")))

    assert t.portabilidades[0].parcela_nova_centavos < 52_000
    assert any("não reduz os juros" in a for a in t.avisos)


def test_margem_menor_que_a_parcela_e_avisada():
    t = simular_troca(do_rafael(), PedidoDeTroca(margem_livre_centavos=30_000))

    assert t.cabe_na_margem is False
    assert any("margem livre" in a and "R$ 300,00" in a for a in t.avisos)


def test_taxa_informada_que_nao_ajuda_e_dita_por_divida():
    dividas = do_rafael()
    t = simular_troca(dividas, PedidoDeTroca(divida_ids=(dividas[1].divida.id,), juros_mensal=D("6")))

    assert t.novo.taxa_informada is True
    assert any("não ajuda" in a for a in t.avisos)


def test_nenhuma_divida_mais_cara_que_a_oferta():
    with pytest.raises(DadosInsuficientes, match="não ajudaria"):
        simular_troca(do_rafael(), PedidoDeTroca(juros_mensal=D("9")))


def test_sem_consignado_pede_a_taxa_oferecida():
    with pytest.raises(DadosInsuficientes, match="juros ao mês"):
        simular_troca(do_rafael()[:2], PedidoDeTroca())


def test_emprestimo_informal_nao_entra():
    informal = analisada(credor="Vizinho", modalidade=Modalidade.INFORMAL, saldo=80_000, cet="700")

    with pytest.raises(RespostaInvalida, match="Defensoria"):
        simular_troca([informal], PedidoDeTroca(divida_ids=(informal.divida.id,), juros_mensal=D("2")))


# --- a pergunta na conversa ------------------------------------------------


@pytest.mark.parametrize(
    "mensagem",
    [
        "Vale a pena pegar mais consignado pra quitar o cheque especial e o empréstimo pessoal?",
        "Compensa fazer um consignado para pagar o cartão?",
        "Devo trocar o rotativo por um empréstimo mais barato?",
        "consignado pra zerar o cheque especial, o que acha",
    ],
)
def test_reconhece_a_pergunta_da_troca(mensagem):
    assert pede_troca(mensagem)


@pytest.mark.parametrize(
    "mensagem",
    [
        "Como faço para pagar meu empréstimo atrasado?",
        "Peguei um empréstimo e não consigo pagar",
        "Quero fazer um consignado para viajar",
        "Posso trocar a data da parcela?",
    ],
)
def test_outras_conversas_sobre_emprestimo_nao_disparam(mensagem):
    assert not pede_troca(mensagem)


# --- API -------------------------------------------------------------------


def cadastrar(cliente, **campos):
    r = cliente.post("/dividas", json={"dias_atraso": 0, **campos})
    assert r.status_code == 201, r.text
    return r.json()


def test_troca_pela_api_so_faz_a_conta(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    cadastrar(autenticado, credor="Banco A", modalidade="cheque_especial", saldo_centavos=260_000, juros_mensal="7.9")
    cadastrar(
        autenticado,
        credor="Banco B",
        modalidade="consignado",
        saldo_centavos=1_800_000,
        juros_mensal="1.85",
        parcela_mensal_centavos=64_000,
    )
    antes = autenticado.get("/dividas").json()

    r = autenticado.post("/dividas/troca", json={"margem_livre_centavos": 45_000})

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["novo"]["valor_centavos"] == 260_000
    assert corpo["se_o_limite_voltar"]["limite_novo_centavos"] == 50_000
    assert corpo["calculo"]["entradas"]
    assert autenticado.get("/dividas").json() == antes


def test_troca_pela_api_recusa_divida_de_fora(autenticado):
    r = autenticado.post(
        "/dividas/troca", json={"divida_ids": ["00000000-0000-0000-0000-000000000000"], "juros_mensal": "2"}
    )

    assert r.status_code == 422, r.text


def test_troca_exige_conta(cliente):
    assert cliente.post("/dividas/troca", json={}).status_code == 401


def test_a_pergunta_na_conversa_leva_a_conta_para_a_elpis(autenticado, assistente):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    cadastrar(autenticado, credor="Banco A", modalidade="cheque_especial", saldo_centavos=260_000, juros_mensal="7.9")
    cadastrar(
        autenticado,
        credor="Banco B",
        modalidade="consignado",
        saldo_centavos=1_800_000,
        juros_mensal="1.85",
        parcela_mensal_centavos=64_000,
    )

    r = autenticado.post("/chat", json={"pergunta": "Vale a pena pegar mais consignado pra quitar o cheque especial?"})

    assert r.status_code == 200 and r.json()["simulou_troca"] is True
    (pedido,) = assistente.pedidos
    assert pedido.contexto.troca.novo.valor_centavos == 260_000


def test_sem_consentimento_a_conversa_nao_ve_as_dividas(autenticado, assistente):
    r = autenticado.post("/chat", json={"pergunta": "Vale a pena pegar consignado pra quitar o cheque especial?"})

    assert r.json()["simulou_troca"] is False
    assert assistente.pedidos[0].contexto.troca is None
