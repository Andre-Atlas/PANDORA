"""Orçamento em envelopes, empréstimo informal, juros já pagos e resumo da semana (persona 06, caso 3)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from test_dividas import analisada, orcamento
from test_humor import em, lancamento

from pandora_api.adaptadores.deteccao.apostas import DetectorSpa
from pandora_api.dominio.contraproposta import montar_contraproposta
from pandora_api.dominio.divida import Modalidade, TipoAlerta
from pandora_api.dominio.dossie import montar_dossie
from pandora_api.dominio.envelopes import ajustar, envelope_de, montar_envelopes
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.juros_pagos import juros_pagos
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.perfil import Envelope
from pandora_api.dominio.plano import Metodo, montar_plano
from pandora_api.dominio.resumo_semanal import resumir_semana
from pandora_api.dominio.transacao import Categoria


def gasto(valor, categoria, descricao="LOJA", dia=10, mes=10, essencial=True):
    return lancamento(em(dia, mes=mes), -valor, categoria, essencial, descricao)


EXTRATO = [
    gasto(18_500, Categoria.ALIMENTACAO, "MERCADINHO", mes=9),
    gasto(24_000, Categoria.ALIMENTACAO, "MERCADINHO"),
    gasto(11_500, Categoria.UTILIDADES, "REVENDA DE GAS"),
    gasto(7_001, Categoria.TRANSPORTE, "POSTO GASOLINA"),
    gasto(9_000, Categoria.APOSTAS_BETS, "BET.BR APOSTAS", essencial=False),
]
MEDIDO = Orcamento(156_000, (18_500 + 24_000 + 11_500 + 7_001 + 1) // 2, ("2026-09", "2026-10"), False, False)


@pytest.mark.parametrize(
    ("descricao", "categoria", "esperado"),
    [
        ("REVENDA DE GAS", Categoria.UTILIDADES, Envelope.GAS),
        ("ULTRAGAZ BOTIJAO", Categoria.ALIMENTACAO, Envelope.GAS),
        ("Gás de cozinha", Categoria.MORADIA, Envelope.GAS),
        ("POSTO GASOLINA", Categoria.TRANSPORTE, Envelope.TRANSPORTE),
        ("EMBASA AGUA", Categoria.UTILIDADES, Envelope.AGUA_E_LUZ),
        ("CONTA DE INTERNET", Categoria.UTILIDADES, Envelope.OUTROS),
        ("TELEFONIA CELULAR", Categoria.UTILIDADES, Envelope.OUTROS),
        ("CONTA DE ENERGIA", Categoria.UTILIDADES, Envelope.AGUA_E_LUZ),
        ("MATERIAL ESCOLAR", Categoria.EDUCACAO, Envelope.ESCOLA),
        ("BARBEIRO", Categoria.LAZER, Envelope.OUTROS),
    ],
)
def test_cada_lancamento_vai_para_um_envelope(descricao, categoria, esperado):
    assert envelope_de(gasto(100, categoria, descricao)) == esperado


def test_envelopes_somam_o_minimo_existencial_sem_sobrar_centavo():
    envelopes = montar_envelopes(MEDIDO, EXTRATO, {})

    assert sum(e.valor_centavos or 0 for e in envelopes) == MEDIDO.minimo_existencial_centavos
    por_nome = {e.envelope: e.valor_centavos for e in envelopes}
    assert por_nome[Envelope.ALIMENTACAO] == 21_250
    assert por_nome[Envelope.ESCOLA] is None, "aparece vazio, para a pessoa informar"
    assert Envelope.MORADIA not in por_nome and Envelope.OUTROS not in por_nome


def test_valor_informado_substitui_a_media_e_entra_no_minimo():
    informados = {Envelope.ALIMENTACAO: 40_000, Envelope.AGUA_E_LUZ: 9_500}

    ajustado = ajustar(MEDIDO, EXTRATO, informados)
    envelopes = montar_envelopes(ajustado, EXTRATO, informados)

    assert ajustado.minimo_existencial_centavos == MEDIDO.minimo_existencial_centavos - 21_250 + 40_000 + 9_500
    diferenca = ajustado.minimo_existencial_centavos - MEDIDO.minimo_existencial_centavos
    assert ajustado.ajuste_informado_centavos == diferenca
    assert sum(e.valor_centavos or 0 for e in envelopes) == ajustado.minimo_existencial_centavos
    comida = next(e for e in envelopes if e.envelope == Envelope.ALIMENTACAO)
    assert (comida.valor_centavos, comida.no_extrato_centavos) == (40_000, 21_250)
    assert any("envelopes que você informou" in e.nome for e in ajustado.entradas)


@pytest.mark.parametrize(("informado", "minimo"), [(30_000, 100_000), (130_000, 130_000)])
def test_sem_extrato_vale_o_maior_entre_o_declarado_e_os_envelopes(informado, minimo):
    declarado = Orcamento(156_000, 100_000, (), True, True)

    assert ajustar(declarado, [], {Envelope.ALIMENTACAO: informado}).minimo_existencial_centavos == minimo


# --- Empréstimo informal ------------------------------------------------------


def agiota(**extra):
    campos = dict(
        credor="Seu Zé",
        modalidade=Modalidade.INFORMAL,
        saldo=80_000,
        cet="791.61",
        parcela_mensal_centavos=16_000,
        saldo_original_centavos=80_000,
    )
    return analisada(**campos | extra)


def agua():
    return analisada(
        credor="Embasa", modalidade=Modalidade.SERVICO_ESSENCIAL, saldo=19_000, dias_atraso=45
    )


def test_informal_traz_a_orientacao_com_a_lei():
    a = agiota()

    alerta = next(x for x in a.alertas if x.tipo == TipoAlerta.CREDITO_INFORMAL)
    for trecho in ("Lei 1.521/1951, art. 4º", "Defensoria Pública", "190", "Não enfrente"):
        assert trecho in alerta.mensagem


def test_plano_nao_manda_pagar_o_informal_e_separa_o_que_ja_se_paga():
    fiado = analisada(credor="Mercadinho", modalidade=Modalidade.OUTRA, saldo=42_000)

    plano = montar_plano([agiota(), fiado, agua()], orcamento(156_000, 110_000), Metodo.AVALANCHE)

    assert [i.divida_id for i in plano.ordem][0] != fiado.divida.id, "água atrasada primeiro"
    assert len(plano.ordem) == 2
    assert plano.folga_mensal_centavos == 46_000 - 16_000
    assert plano.total_dividas_centavos == 80_000 + 42_000 + 19_000
    assert any("não entra no plano" in x and "R$ 160,00" in x and "190" in x for x in plano.alertas)


def test_so_com_informal_nao_ha_ordem_nem_repactuacao():
    plano = montar_plano([agiota()], orcamento(156_000, 150_000), Metodo.AVALANCHE)

    assert plano.ordem == () and not plano.requer_repactuacao and plano.folga_mensal_centavos == 0


def test_informal_fica_fora_do_dossie():
    d = montar_dossie(datetime(2026, 11, 10), "x@exemplo.com", orcamento(156_000, 110_000), [], [agiota(), agua()])

    assert [a.divida.credor for a in d.fora] == ["Seu Zé"]
    assert all(p.divida.divida.modalidade != Modalidade.INFORMAL for p in d.proposta)
    assert sum(p.parcela_centavos for p in d.proposta) <= 46_000 - 16_000
    assert any("Empréstimo informal" in o and "R$ 160,00" in o for o in d.observacoes)


def test_juros_ja_pagos_da_ficha():
    r = juros_pagos(agiota().divida, 3)

    assert (r.pago_centavos, r.abatido_centavos, r.juros_centavos) == (48_000, 0, 48_000)
    assert r.percentual_do_emprestado == Decimal("60.0")


def test_juros_pagos_desconta_o_que_a_divida_diminuiu():
    r = juros_pagos(agiota(saldo=50_000).divida, 3)

    assert (r.abatido_centavos, r.juros_centavos) == (30_000, 18_000)


def test_juros_pagos_pede_os_dados():
    with pytest.raises(DadosInsuficientes):
        juros_pagos(agiota(saldo_original_centavos=None).divida, 3)


def test_as_outras_dividas_seguem_com_carta():
    plano = montar_plano([agiota(), agua()], orcamento(156_000, 110_000), Metodo.AVALANCHE)

    assert montar_contraproposta(agua(), plano, date(2026, 11, 10)).texto


# --- Resumo da semana ---------------------------------------------------------


DETECTOR = DetectorSpa()


def test_resumo_conta_so_os_ultimos_sete_dias():
    extrato = [
        lancamento(em(3), 70_000, Categoria.RENDA, False, "BOLSA FAMILIA"),
        gasto(24_000, Categoria.ALIMENTACAO, dia=5, mes=11),
        gasto(12_000, Categoria.APOSTAS_BETS, "BET.BR", dia=9, mes=11, essencial=False),
        gasto(99_000, Categoria.ALIMENTACAO, dia=2, mes=11),
    ]

    r = resumir_semana(extrato, DETECTOR, date(2026, 11, 9))

    assert (r.desde, r.lancamentos, r.entrou_centavos, r.gasto_centavos) == (date(2026, 11, 3), 3, 70_000, 36_000)
    assert (r.apostas, r.apostas_centavos, r.maior_categoria) == (1, 12_000, Categoria.ALIMENTACAO)
    assert r.texto == (
        "De 03/11 a 09/11: entraram R$ 700,00 e você gastou R$ 360,00. Para o essencial foram R$ 240,00. "
        "O maior gasto fora as apostas foi Alimentação, R$ 240,00. Houve 1 envio para apostas, somando R$ 120,00."
    )


def test_resumo_nao_chama_aposta_de_compra():
    bet = gasto(15_000, Categoria.COMPRAS_IMPULSO, "PIX ENVIADO JOGOS ONLINE BET", dia=9, mes=11, essencial=False)

    r = resumir_semana([bet], DETECTOR, date(2026, 11, 9))

    assert r.maior_categoria is None and "maior gasto" not in r.texto
    assert "1 envio para apostas, somando R$ 150,00" in r.texto


def test_resumo_sem_semana_diz_ate_quando_ha_dados():
    r = resumir_semana([gasto(100, Categoria.ALIMENTACAO, dia=31)], DETECTOR, date(2026, 11, 20))

    assert r.lancamentos == 0 and "O último que tenho é de 31/10" in r.texto
    assert "Envie um print" in resumir_semana([], DETECTOR, date(2026, 11, 20)).texto


# --- API ----------------------------------------------------------------------

INFORMAL = {
    "credor": "Seu Zé",
    "modalidade": "informal",
    "saldo_centavos": 80_000,
    "juros_mensal": "20",
    "parcela_mensal_centavos": 16_000,
    "saldo_original_centavos": 80_000,
}


@pytest.fixture
def consentido(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


def _com_extrato(cliente, repos):
    usuario = UUID(cliente.get("/eu").json()["id"])
    repos[4].adicionar(usuario, [*EXTRATO, lancamento(em(5, mes=10), 156_000, Categoria.RENDA, False, "DIARIAS")])


def test_rota_dos_envelopes_com_agua_primeiro_e_informal_fora(consentido, repos):
    _com_extrato(consentido, repos)
    consentido.post("/dividas", json=INFORMAL)
    consentido.post(
        "/dividas",
        json={"credor": "Embasa", "modalidade": "servico_essencial", "saldo_centavos": 19_000, "dias_atraso": 45},
    )
    assert consentido.patch("/perfil", json={"envelopes": {"escola": 5_000}}).status_code == 200

    r = consentido.get("/orcamento/envelopes")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["essenciais_centavos"] == sum(e["valor_centavos"] or 0 for e in corpo["envelopes"])
    assert corpo["sobra_centavos"] == corpo["renda_centavos"] - corpo["essenciais_centavos"]
    assert next(e for e in corpo["envelopes"] if e["envelope"] == "escola")["informado_centavos"] == 5_000
    assert [d["credor"] for d in corpo["dividas"]] == ["Embasa"]
    assert corpo["fora_do_plano"][0]["pago_hoje_centavos"] == 16_000
    assert "Defensoria" in corpo["fora_do_plano"][0]["orientacao"]
    plano = consentido.post("/plano", json={"metodo": "avalanche"}).json()
    assert plano["minimo_existencial_centavos"] == corpo["essenciais_centavos"]


def test_perfil_apaga_os_envelopes_e_recusa_valor_negativo(consentido):
    consentido.patch("/perfil", json={"envelopes": {"gas": 12_000}})
    assert consentido.get("/perfil").json()["envelopes"] == {"gas": 12_000}
    assert consentido.patch("/perfil", json={"envelopes": {"gas": -1}}).status_code == 422
    assert consentido.patch("/perfil", json={"envelopes": {"lazer": 1}}).status_code == 422
    assert consentido.patch("/perfil", json={"envelopes": None}).json()["envelopes"] is None


def test_envelopes_sem_renda_pede_dados(consentido):
    assert consentido.get("/orcamento/envelopes").status_code == 409


def test_rotas_do_informal(consentido, cliente):
    divida = consentido.post("/dividas", json=INFORMAL).json()
    assert Decimal(divida["cet_anual"]) == Decimal("791.61")
    consentido.patch("/perfil", json={"renda_mensal_centavos": 156_000, "gasto_essencial_centavos": 110_000})

    r = consentido.get(f"/dividas/{divida['id']}/juros-pagos?meses=3")
    assert r.status_code == 200, r.text
    assert r.json()["juros_centavos"] == 48_000 and r.json()["percentual_do_emprestado"] == "60.0"
    assert consentido.get(f"/dividas/{divida['id']}/juros-pagos?meses=0").status_code == 422
    assert consentido.get(f"/dividas/{uuid4()}/juros-pagos?meses=3").status_code == 404

    carta = consentido.get(f"/dividas/{divida['id']}/contraproposta")
    assert carta.status_code == 409 and "Defensoria" in carta.json()["detail"]

    cliente.post("/auth/cadastro", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"})
    token = cliente.post("/auth/sessoes", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"}).json()["token"]
    assert cliente.get(
        f"/dividas/{divida['id']}/juros-pagos?meses=3", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 404


def test_rota_do_resumo(consentido, repos):
    _com_extrato(consentido, repos)

    r = consentido.get("/resumo-semanal?ate=2026-10-11")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert (corpo["lancamentos"], corpo["apostas"]) == (5, 1)
    assert corpo["texto"].startswith("De 05/10 a 11/10")
    assert "O último que tenho" in consentido.get("/resumo-semanal").json()["texto"]
