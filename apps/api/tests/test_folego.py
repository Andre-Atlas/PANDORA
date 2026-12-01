"""O fôlego sem salário e a matriz de decisões (RF08, RF13, RF14; Fernanda, casos 2 e 3)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from test_diagnostico import consentido, lancar, mes_a_mes, mov  # noqa: F401

from pandora_api.dominio.decisoes import Opcao, TipoDeDecisao, comparar, parcela_a_menos
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.folego import Ajuste, Situacao, calcular, pergunta_de_folego
from pandora_api.dominio.transacao import Categoria

HOJE = date(2026, 10, 10)
SAIDA = date(2026, 9, 14)
FERNANDA = Situacao(4_250_000, 559_000, 250_000, 5)
AJUSTES = (Ajuste("plano individual", 50_000), Ajuste("mercado", 15_000), Ajuste("contas", 8_000))


def test_o_folego_da_fernanda_com_e_sem_ajustes():
    f = calcular(FERNANDA, AJUSTES)

    assert (f.meses, f.meses_com_ajustes) == (Decimal("9.8"), Decimal("11.3"))
    assert f.essencial_com_ajustes_centavos == 486_000
    assert f.reavaliar_no_mes == 6
    assert (f.sai_do_guardado_antes_centavos, f.sai_do_guardado_depois_centavos) == (309_000, 559_000)
    assert f.linha[4].sobra_no_fim_centavos == 2_705_000
    assert f.linha[-1].numero == 10 and f.linha[-1].sobra_no_fim_centavos == 0
    assert [e.nome for e in f.entradas][:3] == [
        "Dinheiro disponível hoje",
        "Parcelas de seguro-desemprego que faltam",
        "Despesas essenciais por mês",
    ]


def test_sem_seguro_e_dinheiro_que_acaba_antes_dele():
    sem = calcular(Situacao(100_000, 50_000))
    assert (sem.meses, sem.reavaliar_no_mes, sem.meses_com_ajustes) == (Decimal("2.0"), None, None)

    antes = calcular(Situacao(0, 200_000, 100_000, 5))
    assert (antes.meses, antes.reavaliar_no_mes) == (Decimal("0.5"), None)


def test_quando_o_seguro_cobre_tudo_ha_um_teto():
    f = calcular(Situacao(10_000_000_000, 1_000))

    assert f.passa_do_teto and f.meses == Decimal(120) and len(f.linha) == 36


@pytest.mark.parametrize(
    "situacao, ajustes",
    [
        (Situacao(100, 0), ()),
        (Situacao(-1, 100), ()),
        (Situacao(100, 100, 50, 13), ()),
        (Situacao(100, 100), (Ajuste("tudo", 100),)),
        (Situacao(100, 100), (Ajuste("nada", 0),)),
    ],
)
def test_folego_recusa_o_que_nao_faz_conta(situacao, ajustes):
    with pytest.raises(RespostaInvalida):
        calcular(situacao, ajustes)


OPCOES = (
    Opcao(
        TipoDeDecisao.AMORTIZAR, "Abater o apartamento", 2_890_000, juros_ao_mes_pct=Decimal("0.9"),
        parcelas_restantes=120,
    ),
    Opcao(TipoDeDecisao.COM_CARENCIA, "Previdência do gerente", 3_000_000, carencia_meses=24),
    Opcao(TipoDeDecisao.NEGOCIO, "Franquia", 3_500_000, prazo_da_oferta=date(2026, 10, 16)),
    Opcao(TipoDeDecisao.GUARDAR, "Reserva com resgate no dia", 4_250_000),
)


def test_a_mesma_regua_para_as_opcoes_da_fernanda():
    m = comparar(FERNANDA, OPCOES, HOJE, SAIDA)
    amortizar, previdencia, franquia, guardar = m.linhas

    assert m.meses_hoje == Decimal("9.8")
    # A ficha: parcela cerca de R$ 390 menor e fôlego de 9,8 para cerca de 5.
    assert 38_500 < amortizar.reducao_na_parcela_centavos < 40_500 and amortizar.reducao_estimada
    assert amortizar.meses_depois == Decimal("5.0") and amortizar.percentual_do_caixa == Decimal("68.0")
    assert previdencia.meses_depois == Decimal("4.5")
    # Com pouco caixa o dinheiro acaba antes do seguro: as parcelas que viriam depois não contam.
    assert franquia.meses_depois == Decimal("2.7")
    assert guardar.meses_depois == m.meses_hoje and not guardar.pede_espera
    assert m.espera_ate == date(2026, 11, 13)
    assert all(x.pede_espera for x in (amortizar, previdencia, franquia))
    assert any("13/11/2026" in a for a in franquia.alertas) and any("prazo curto" in a for a in franquia.alertas)
    assert any("13.966" in p for p in franquia.perguntas)
    assert not any("prazo curto" in a for a in previdencia.alertas)


def test_a_carencia_que_acaba_antes_devolve_o_dinheiro():
    s = Situacao(1_000_000, 200_000)
    m = comparar(s, [Opcao(TipoDeDecisao.COM_CARENCIA, "curta", 600_000, carencia_meses=1)], HOJE)

    assert m.linhas[0].meses_depois == m.meses_hoje == Decimal("5.0")


def test_passados_os_60_dias_nao_ha_espera():
    m = comparar(FERNANDA, [OPCOES[2]], date(2026, 12, 1), SAIDA)

    assert m.espera_ate is None and not m.linhas[0].pede_espera


def test_amortizar_sem_a_reducao_pede_ao_banco():
    (linha,) = comparar(FERNANDA, [Opcao(TipoDeDecisao.AMORTIZAR, "abater", 1_000_000)], HOJE).linhas

    assert linha.reducao_na_parcela_centavos is None and any("Peça ao banco" in a for a in linha.alertas)
    assert linha.meses_depois < Decimal("9.8")


def test_parcela_sem_juros():
    assert parcela_a_menos(120_000, Decimal("0"), 12) == 10_000


@pytest.mark.parametrize(
    "opcoes",
    [
        [],
        [Opcao(TipoDeDecisao.NEGOCIO, "grande", 5_000_000)],
        [Opcao(TipoDeDecisao.NEGOCIO, "zero", 0)],
        [Opcao(TipoDeDecisao.COM_CARENCIA, "sem prazo", 100)],
        [Opcao(TipoDeDecisao.AMORTIZAR, "demais", 100, reducao_na_parcela_centavos=600_000)],
        [Opcao(TipoDeDecisao.GUARDAR, "x", 100)] * 7,
    ],
)
def test_matriz_recusa_o_que_nao_faz_conta(opcoes):
    with pytest.raises(RespostaInvalida):
        comparar(FERNANDA, opcoes, HOJE)


# --- API ---------------------------------------------------------------------

CAIXA = {
    "caixa_centavos": 4_250_000,
    "essencial_centavos": 559_000,
    "parcela_do_seguro_centavos": 250_000,
    "parcelas_do_seguro": 5,
}


def test_folego_pela_api(autenticado):
    ajustes = [{"descricao": "plano individual", "economia_centavos": 73_000}]

    r = autenticado.post("/transicao/folego", json={**CAIXA, "ajustes": ajustes})

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert (corpo["meses"], corpo["meses_com_ajustes"], corpo["reavaliar_no_mes"]) == ("9.8", "11.3", 6)
    assert corpo["calculo"]["entradas"] and len(corpo["linha"]) == 10
    assert autenticado.post("/transicao/folego", json={**CAIXA, "essencial_centavos": 0}).status_code == 422


def test_matriz_pela_api(autenticado):
    opcoes = [
        {"tipo": "negocio", "descricao": "Franquia", "valor_centavos": 3_500_000},
        {"tipo": "com_carencia", "descricao": "Previdência", "valor_centavos": 3_000_000, "carencia_meses": 24},
    ]

    r = autenticado.post("/transicao/decisoes", json={**CAIXA, "opcoes": opcoes, "saida": "2026-09-14"})

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert [x["tipo"] for x in corpo["linhas"]] == ["negocio", "com_carencia"]
    assert "CVM" in corpo["sem_indicacao"] and corpo["principio"] and corpo["calculo"]["entradas"]
    assert autenticado.post("/transicao/decisoes", json={**CAIXA, "opcoes": []}).status_code == 422
    futuro = {**CAIXA, "opcoes": opcoes, "saida": "2099-01-01"}
    assert autenticado.post("/transicao/decisoes", json=futuro).status_code == 422


def test_simulacoes_exigem_conta(cliente):
    assert cliente.post("/transicao/folego", json=CAIXA).status_code == 401
    assert cliente.post("/transicao/decisoes", json={**CAIXA, "opcoes": []}).status_code == 401


def test_dados_ja_conhecidos_vem_do_perfil_e_do_extrato(consentido, lancar):  # noqa: F811
    assert consentido.patch("/perfil", json={"saldo_atual_centavos": 4_000_000, "reserva_centavos": 250_000}).is_success
    antes = consentido.get("/transicao/dados").json()
    assert antes == {"caixa_centavos": 4_250_000, "essencial_centavos": None, "seguro": None}

    lancar(
        [
            *mes_a_mes(renda=480_000, aluguel=145_000, meses=(8, 9, 10), mercado=110_000),
            mov(date(2026, 10, 20), 250_000, "CREDITO SEGURO-DESEMPREGO PARC 1/5", Categoria.RENDA),
            mov(date(2026, 11, 3), 251_000, "CREDITO SEGURO DESEMPREGO PARCELA 2 DE 5", Categoria.RENDA),
        ]
    )

    depois = consentido.get("/transicao/dados").json()
    assert depois["essencial_centavos"] > 0
    assert depois["seguro"] == {
        "parcela_centavos": 251_000, "recebidas": 2, "total": 5, "restantes": 3, "ultima": "2026-11-03"
    }


def test_dados_pedem_consentimento(autenticado):
    assert autenticado.get("/transicao/dados").status_code == 403


# --- na conversa -------------------------------------------------------------


@pytest.mark.parametrize(
    "mensagem, pede",
    [
        ("Quantos meses eu aguento sem emprego?", True),
        ("Fui demitida. Quanto tempo meu dinheiro dura?", True),
        ("até quando eu seguro estando desempregado?", True),
        ("Quantos meses faltam para quitar a dívida?", False),
        ("Estou sem emprego, o que faço?", False),
    ],
)
def test_reconhece_a_pergunta_do_folego(mensagem, pede):
    assert pergunta_de_folego(mensagem) is pede


def test_a_conversa_leva_o_folego_quando_se_sabe_o_bastante(consentido, assistente):  # noqa: F811
    consentido.post("/chat", json={"pergunta": "Quantos meses eu aguento sem emprego?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.folego is None and contexto.folego_sem_dados

    consentido.patch("/perfil", json={"saldo_atual_centavos": 4_250_000, "gasto_essencial_centavos": 559_000,
                                      "renda_mensal_centavos": 250_000})
    consentido.post("/chat", json={"pergunta": "Quantos meses eu aguento sem emprego?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.folego.meses == Decimal("7.6") and not contexto.folego_sem_dados

    consentido.post("/chat", json={"pergunta": "O que é o rotativo?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.folego is None and not contexto.folego_sem_dados


def test_sem_consentimento_a_conversa_nao_calcula_o_folego(autenticado, assistente):
    autenticado.post("/chat", json={"pergunta": "Quantos meses eu aguento sem emprego?"})

    assert assistente.pedidos[0].contexto.folego_sem_dados
