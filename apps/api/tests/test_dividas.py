"""Mapa de dívidas (RF03) e plano (RF06): regras no domínio e o caminho pela API."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from falsos import ITEM, TaxasFalsas

from pandora_api.dominio import renovacao
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida, TipoAlerta, analisar
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.plano import Metodo, montar_plano, ordenar, simular
from pandora_api.portas.open_finance import DividaNoBanco

D = Decimal
SERIES = TaxasFalsas().series
AGORA = datetime(2026, 11, 10, tzinfo=UTC)


def divida(credor="Banco", modalidade=Modalidade.CREDITO_PESSOAL, saldo=100_000, cet=None, **extra):
    campos = dict(
        id=uuid4(),
        usuario_id=uuid4(),
        credor=credor,
        modalidade=modalidade,
        saldo_centavos=saldo,
        cet_anual=None if cet is None else D(cet),
        parcela_mensal_centavos=None,
        parcelas_restantes=None,
        saldo_original_centavos=None,
        dias_atraso=0,
        origem=OrigemDivida.MANUAL,
        criada_em=AGORA,
        atualizada_em=AGORA,
    )
    return Divida(**campos | extra)


def analisada(**kw):
    return analisar(divida(**kw), SERIES)


def tipos(a):
    return {x.tipo for x in a.alertas}


def orcamento(renda=285_000, essencial=210_000):
    return Orcamento(renda, essencial, ("2026-10",), False, False)


# --- comparação com o Banco Central ----------------------------------------


def test_rotativo_compara_com_a_serie_anual():
    a = analisada(modalidade=Modalidade.ROTATIVO_CARTAO, cet="500")

    assert (a.serie.codigo, a.media_bcb_anual) == ("22022", D("445.99"))
    assert tipos(a) == {TipoAlerta.ACIMA_MEDIA_BCB}
    assert any("SGS 25477" in e.nome for e in a.entradas)


def test_serie_mensal_vira_anual_por_juros_compostos():
    a = analisada(modalidade=Modalidade.CHEQUE_ESPECIAL, cet="100")

    assert a.media_bcb_anual == ((D("1.0742") ** 12 - 1) * 100).quantize(D("0.01"))
    assert tipos(a) == set()


def test_taxa_nao_informada_usa_a_media_e_avisa():
    a = analisada(modalidade=Modalidade.CONSIGNADO_INSS)

    assert a.divida.cet_anual is None
    assert a.cet_usado == a.media_bcb_anual == D("23.43")
    assert tipos(a) == {TipoAlerta.TAXA_ESTIMADA}


def test_sem_serie_e_sem_taxa_nao_inventa_juros():
    a = analisada(modalidade=Modalidade.OUTRA)

    assert (a.cet_usado, a.taxa_mensal) == (None, 0)
    assert tipos(a) == {TipoAlerta.TAXA_NAO_INFORMADA}


def test_banco_central_fora_do_ar_mostra_a_divida_sem_comparacao():
    a = analisar(divida(modalidade=Modalidade.ROTATIVO_CARTAO, cet=D("500")), {})

    assert (a.media_bcb_anual, a.serie, tipos(a)) == (None, None, set())


def test_alertas_de_corte_teto_do_rotativo_e_cheque_especial():
    luz = analisada(modalidade=Modalidade.SERVICO_ESSENCIAL, dias_atraso=45)
    rotativo = analisada(modalidade=Modalidade.ROTATIVO_CARTAO, saldo=420_001, saldo_original_centavos=210_000)
    cheque = analisada(modalidade=Modalidade.CHEQUE_ESPECIAL, cet="200")

    assert tipos(luz) == {TipoAlerta.RISCO_CORTE}
    assert TipoAlerta.TETO_ROTATIVO in tipos(rotativo)
    assert "R$ 0,01" in next(x.mensagem for x in rotativo.alertas if x.tipo == TipoAlerta.TETO_ROTATIVO)
    assert TipoAlerta.TETO_CHEQUE_ESPECIAL in tipos(cheque), "200% a.a. são 9,59% ao mês"


# --- plano ------------------------------------------------------------------


@pytest.fixture
def carla():
    return [
        analisada(credor="Cartão", modalidade=Modalidade.ROTATIVO_CARTAO, saldo=420_000, cet="448"),
        analisada(credor="Empréstimo", saldo=580_000, cet="90", parcela_mensal_centavos=40_000),
        analisada(
            credor="Luz", modalidade=Modalidade.SERVICO_ESSENCIAL, saldo=36_000, dias_atraso=45
        ),
    ]


def test_avalanche_comeca_pelo_essencial_atrasado_e_depois_pelo_maior_cet(carla):
    assert [a.divida.credor for a in ordenar(carla, Metodo.AVALANCHE)] == ["Luz", "Cartão", "Empréstimo"]


def test_bola_de_neve_vai_do_menor_saldo_ao_maior(carla):
    assert [a.divida.credor for a in ordenar(carla, Metodo.BOLA_DE_NEVE)] == ["Luz", "Cartão", "Empréstimo"]
    pequena = analisada(credor="Loja", saldo=5_000, cet="10")
    assert [a.divida.credor for a in ordenar([*carla, pequena], Metodo.BOLA_DE_NEVE)][:2] == ["Luz", "Loja"]
    assert [a.divida.credor for a in ordenar([*carla, pequena], Metodo.AVALANCHE)][-1] == "Loja"


def test_plano_nunca_gasta_mais_que_a_folga(carla):
    plano = montar_plano(carla, orcamento(), Metodo.AVALANCHE)

    assert plano.minimo_existencial_centavos == 210_000
    assert plano.folga_mensal_centavos == 75_000
    assert sum(i.pagamento_primeiro_mes_centavos for i in plano.ordem) <= 75_000
    # A parcela contratada é paga primeiro e o resto vai para a luz, a primeira da fila.
    assert [i.pagamento_primeiro_mes_centavos for i in plano.ordem] == [35_000, 0, 40_000]


def test_simulacao_exata_de_duas_dividas_sem_juros():
    a = analisada(credor="A", modalidade=Modalidade.OUTRA, saldo=100_000)
    b = analisada(credor="B", modalidade=Modalidade.OUTRA, saldo=50_000)

    resultado = simular([a, b], 60_000)

    assert (resultado.quita, resultado.meses, resultado.juros_centavos) == (True, 3, 0)


def test_juros_do_primeiro_mes_entram_na_conta():
    a = analisada(modalidade=Modalidade.OUTRA, saldo=100_000, cet="12.6825030131969721")

    resultado = simular([a], 101_000)

    assert (resultado.meses, resultado.juros_centavos) == (1, 1_000)


def test_rotativo_nunca_passa_do_teto_de_juros_na_simulacao():
    a = analisada(modalidade=Modalidade.ROTATIVO_CARTAO, saldo=100_000, cet="448")

    resultado = simular([a], 16_000)

    assert resultado.quita
    assert resultado.juros_centavos == 100_000


def test_folga_menor_que_os_juros_nao_quita():
    a = analisada(modalidade=Modalidade.OUTRA, saldo=10_000_000, cet="200")

    resultado = simular([a], 1_000)

    assert (resultado.quita, resultado.meses, resultado.juros_centavos) == (False, None, None)


def test_essencial_maior_que_a_renda_pede_repactuacao(carla):
    plano = montar_plano(carla, orcamento(renda=200_000, essencial=210_000), Metodo.AVALANCHE)

    assert (plano.folga_mensal_centavos, plano.deficit_vital_centavos, plano.requer_repactuacao) == (0, 10_000, True)
    assert all(i.pagamento_primeiro_mes_centavos == 0 for i in plano.ordem)
    assert "14.181" in plano.alertas[0]


def test_parcelas_acima_da_folga_pedem_repactuacao(carla):
    plano = montar_plano(carla, orcamento(essencial=260_000), Metodo.AVALANCHE)

    assert plano.requer_repactuacao
    assert "parcelas" in plano.alertas[0]


def test_rotativo_que_ja_bateu_no_teto_nao_passa_na_frente_no_avalanche():
    no_teto = analisada(
        credor="Teto", modalidade=Modalidade.ROTATIVO_CARTAO, saldo=420_000, cet="500", saldo_original_centavos=180_000
    )
    que_cresce = analisada(credor="Cresce", saldo=250_000, cet="90")

    plano = montar_plano([no_teto, que_cresce], orcamento(renda=300_000), Metodo.AVALANCHE)

    assert [i.divida_id for i in plano.ordem] == [que_cresce.divida.id, no_teto.divida.id]
    assert "14.690" in plano.ordem[1].motivo
    assert plano.simulacao.juros_centavos <= plano.outra_simulacao.juros_centavos


# --- API --------------------------------------------------------------------

NOVA = {"credor": "Banco Alfa", "modalidade": "rotativo_cartao", "saldo_centavos": 420_000, "cet_anual": "448"}


@pytest.fixture
def consentido(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


def test_cadastrar_exige_consentimento(autenticado):
    r = autenticado.post("/dividas", json=NOVA)

    assert r.status_code == 403
    assert autenticado.get("/dividas").json() == []


def test_ciclo_de_cadastro_alteracao_e_exclusao(consentido):
    criada = consentido.post("/dividas", json=NOVA).json()

    assert criada["origem"] == "manual"
    assert (criada["cet_anual"], criada["media_bcb_cet_anual"], criada["serie_sgs"]) == ("448", "445.99", "22022")
    assert criada["alertas"][0]["tipo"] == "acima_media_bcb"
    assert criada["calculo"]["fonte"] == "motor_deterministico"

    alterada = consentido.patch(f"/dividas/{criada['id']}", json={"saldo_centavos": 300_000, "cet_anual": None}).json()
    assert (alterada["saldo_centavos"], alterada["cet_anual"], alterada["credor"]) == (300_000, None, "Banco Alfa")
    assert alterada["alertas"][0]["tipo"] == "taxa_estimada"

    assert consentido.delete(f"/dividas/{criada['id']}").status_code == 204
    assert consentido.get("/dividas").json() == []


def test_juros_ao_mes_viram_cet_anual(consentido):
    corpo = {"credor": "Loja", "modalidade": "outra", "saldo_centavos": 1_000, "juros_mensal": "1"}

    assert consentido.post("/dividas", json=corpo).json()["cet_anual"] == "12.68"
    r = consentido.post("/dividas", json=corpo | {"cet_anual": "10"})
    assert r.status_code == 422 and "não os dois" in r.json()["detail"]


def test_dado_pessoal_no_nome_do_credor_e_mascarado(consentido):
    corpo = NOVA | {"credor": "Empréstimo do CPF 529.982.247-25"}

    assert "529.982" not in consentido.post("/dividas", json=corpo).text


@pytest.mark.parametrize(
    "mudanca",
    [{"saldo_centavos": -1}, {"modalidade": "agiota"}, {"credor": ""}, {"dias_atraso": -3}, {"extra": 1}],
)
def test_entrada_invalida(consentido, mudanca):
    assert consentido.post("/dividas", json=NOVA | mudanca).status_code == 422


def test_campos_obrigatorios_nao_podem_ser_apagados(consentido):
    criada = consentido.post("/dividas", json=NOVA).json()

    r = consentido.patch(f"/dividas/{criada['id']}", json={"credor": None})

    assert r.status_code == 422


def test_divida_de_outra_pessoa_nao_aparece(consentido, cliente):
    criada = consentido.post("/dividas", json=NOVA).json()
    outro = {"email": "diego@exemplo.com", "senha": "senha-forte-2"}
    cliente.post("/auth/cadastro", json=outro)
    cliente.headers["Authorization"] = f"Bearer {cliente.post('/auth/sessoes', json=outro).json()['token']}"
    cliente.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})

    assert cliente.get("/dividas").json() == []
    assert cliente.patch(f"/dividas/{criada['id']}", json={"saldo_centavos": 1}).status_code == 404
    assert cliente.delete(f"/dividas/{criada['id']}").status_code == 404


def _do_banco(**extra):
    base = dict(
        id_externo=f"openfinance:{ITEM}:emprestimo:1",
        credor="Pluggy Bank · Crédito pessoal",
        modalidade=Modalidade.CREDITO_PESSOAL,
        saldo_centavos=500_000,
    )
    return DividaNoBanco(**base | extra)


@pytest.fixture
def conectada(consentido, banco, agendador, repos):
    dono = str(next(iter(repos[0].dados)))
    banco.criar_item(dono)
    banco.dividas_no_banco = [_do_banco()]

    def sincronizar():
        r = consentido.post("/open-finance/conexoes", json={"item_id": str(ITEM)})
        assert r.status_code == 202
        agendador.rodar()
        return consentido.get("/dividas").json()

    return sincronizar


def test_dividas_do_banco_entram_e_a_pessoa_completa_o_que_falta(consentido, banco, conectada):
    (importada,) = conectada()
    assert (importada["origem"], importada["cet_anual"]) == ("open_finance", None)

    url = f"/dividas/{importada['id']}"
    assert consentido.patch(url, json={"saldo_centavos": 1}).status_code == 422
    assert consentido.patch(url, json={"cet_anual": "80", "parcela_mensal_centavos": 30_000}).status_code == 200

    banco.dividas_no_banco = [_do_banco(saldo_centavos=470_000)]
    (depois,) = conectada()
    assert (depois["id"], depois["saldo_centavos"]) == (importada["id"], 470_000)
    assert (depois["cet_anual"], depois["parcela_mensal_centavos"]) == ("80", 30_000)


def test_divida_ignorada_nao_volta_na_sincronizacao(consentido, conectada):
    (importada,) = conectada()

    assert consentido.delete(f"/dividas/{importada['id']}").status_code == 204

    assert conectada() == []


def test_quitada_no_banco_sai_do_mapa_e_falha_parcial_mantem_o_que_havia(consentido, banco, conectada):
    conectada()
    banco.dividas_fora_do_ar = True
    assert len(conectada()) == 1
    conexao = consentido.get("/open-finance/conexoes").json()[0]
    assert conexao["status"] == "atualizada"
    assert any("empréstimos" in a for a in conexao["avisos"])

    banco.dividas_fora_do_ar = False
    banco.dividas_no_banco = []
    assert conectada() == []


def test_desconectar_leva_as_dividas_do_banco_e_deixa_as_manuais(consentido, conectada):
    consentido.post("/dividas", json=NOVA)
    assert len(conectada()) == 2

    conexao = consentido.get("/open-finance/conexoes").json()[0]
    consentido.delete(f"/open-finance/conexoes/{conexao['id']}")

    assert [d["origem"] for d in consentido.get("/dividas").json()] == ["manual"]


def test_plano_pela_api_com_renda_declarada(consentido):
    consentido.patch("/perfil", json={"renda_mensal_centavos": 285_000, "gasto_essencial_centavos": 210_000})
    assert consentido.post("/plano", json={"metodo": "avalanche"}).status_code == 409, "sem dívida"
    consentido.post("/dividas", json=NOVA | {"saldo_centavos": 100_000})

    plano = consentido.post("/plano", json={"metodo": "bola_de_neve"}).json()

    assert (plano["minimo_existencial_centavos"], plano["folga_mensal_centavos"]) == (210_000, 75_000)
    assert plano["resultado"]["quita"] and plano["comparacao"]["metodo"] == "avalanche"
    assert plano["ordem"][0]["credor"] == "Banco Alfa"
    assert any("informado no perfil" in e["nome"] for e in plano["calculo"]["entradas"])


def test_com_o_consentimento_revogado_nao_grava(consentido):
    criada = consentido.post("/dividas", json=NOVA).json()
    consentimento = consentido.get("/consentimentos").json()[0]
    assert consentido.post(f"/consentimentos/{consentimento['id']}/revogacao").status_code == 200

    assert consentido.patch(f"/dividas/{criada['id']}", json={"saldo_centavos": 1}).status_code == 403


# --- renovação com troco ----------------------------------------------------


def consignado(**extra):
    campos = {"modalidade": Modalidade.CONSIGNADO_INSS, "saldo": 900_000, "parcela_mensal_centavos": 32_000}
    return analisada(**campos | {"parcelas_restantes": 60} | extra)


def test_renovacao_mostra_em_reais_o_que_se_paga_alem_do_troco():
    r = renovacao.simular(consignado(), renovacao.Proposta(200_000, 84, 32_000))

    assert (r.falta_pagar_centavos, r.pagaria_centavos) == (1_920_000, 2_688_000)
    assert (r.a_mais_centavos, r.custo_alem_do_troco_centavos, r.meses_a_mais) == (768_000, 568_000, 24)
    # A taxa devolvida iguala o troco ao valor presente das 24 parcelas extras (meses 61 a 84).
    taxa_anual = r.cet_do_troco_anual / 100
    presente = sum(D(32_000) / (1 + taxa_anual) ** (D(round(m * 365 / 12)) / 365) for m in range(61, 85))
    assert abs(presente - 200_000) < 200
    assert r.serie_sgs == "25467" and r.media_bcb_anual is not None


def test_renovacao_com_parcela_menor_nao_inventa_taxa():
    r = renovacao.simular(consignado(), renovacao.Proposta(200_000, 96, 28_000))

    assert r.cet_do_troco_anual is None
    assert r.custo_alem_do_troco_centavos == 96 * 28_000 - 1_920_000 - 200_000


def test_renovacao_sem_troco_nao_tem_taxa():
    assert renovacao.simular(consignado(), renovacao.Proposta(0, 72, 32_000)).cet_do_troco_anual is None


def test_renovacao_pede_a_parcela_e_quantas_faltam():
    with pytest.raises(DadosInsuficientes):
        renovacao.simular(consignado(parcelas_restantes=None), renovacao.Proposta(200_000, 84, 32_000))


def test_rota_da_renovacao_nao_grava_nada(consentido):
    divida_nova = NOVA | {"modalidade": "consignado_inss", "parcela_mensal_centavos": 32_000, "parcelas_restantes": 60}
    criada = consentido.post("/dividas", json=divida_nova).json()
    proposta = {"troco_centavos": 200_000, "parcelas": 84, "parcela_mensal_centavos": 32_000}

    r = consentido.post(f"/dividas/{criada['id']}/renovacao", json=proposta)

    assert r.status_code == 200
    assert r.json()["custo_alem_do_troco_centavos"] == 568_000
    assert consentido.get("/dividas").json() == [criada]
    assert consentido.post(f"/dividas/{uuid4()}/renovacao", json=proposta).status_code == 404
    assert consentido.post(f"/dividas/{criada['id']}/renovacao", json=proposta | {"parcelas": 0}).status_code == 422
