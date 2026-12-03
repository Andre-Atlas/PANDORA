"""Previsão (RF13), apostas (RF04), score (RF10), atípicos (RF11) e dossiê (RF12)."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest

from pandora_api.dominio.apostas import e_aposta, resumir
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida
from pandora_api.dominio.dossie import montar_proposta, ratear
from pandora_api.dominio.orcamento import montar_orcamento, montar_piso
from pandora_api.dominio.perfil import Perfil
from pandora_api.dominio.previsao import prever
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.repasse import TipoReferencia, avisar
from pandora_api.dominio.score import Componente, calcular_score, nota_do_custo
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)
from pandora_api.dominio.travas import TipoTrava, Trava

D = Decimal
HOJE = date(2026, 11, 10)
"""O dia do `RelogioParado`."""


def mov(
    dia: date,
    valor: int,
    descricao: str = "SUPERMERCADO BOM PRECO",
    categoria: Categoria = Categoria.ALIMENTACAO,
    hora: int = 12,
    essencial: bool | None = None,
    forma: FormaPagamento = FormaPagamento.PIX,
    mcc: str | None = None,
    origem: OrigemCategoria = OrigemCategoria.MODELO,
) -> Transacao:
    return Transacao(
        id=uuid4(),
        conta_id="conta-1",
        data_hora=datetime(dia.year, dia.month, dia.day, hora, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=valor,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        mcc=mcc,
        categoria=categoria,
        origem_categoria=origem,
        confianca_categoria=0.9,
        versao_modelo="falso",
        essencial=valor < 0 and categoria == Categoria.ALIMENTACAO if essencial is None else essencial,
    )


def mes_a_mes(renda: int = 300_000, aluguel: int = 120_000, meses=(7, 8, 9, 10), mercado: int = 20_000):
    """Salário no dia 5, aluguel no dia 10 e mercado toda semana."""
    lista = []
    for m in meses:
        lista.append(mov(date(2026, m, 5), renda, "SALARIO EMPRESA", Categoria.RENDA))
        lista.append(mov(date(2026, m, 10), -aluguel, "ALUGUEL", Categoria.MORADIA, essencial=True))
        lista += [mov(date(2026, m, d), -mercado) for d in (3, 10, 17, 24)]
    return lista


# --- previsão ---------------------------------------------------------------


def test_historico_curto_nao_gera_previsao():
    curto = [mov(HOJE - timedelta(days=n), -1_000) for n in range(1, 30)]

    assert prever(curto, HOJE, 30, 0) is None
    assert prever([], HOJE, 30, 0) is None


def test_salario_e_aluguel_caem_nas_datas_de_sempre():
    p = prever(mes_a_mes(meses=(7, 8, 9, 10)), date(2026, 11, 1), 30, 50_000)

    nomes = {r.descricao: r for r in p.recorrentes}
    assert nomes["SALARIO EMPRESA"].proximas == (date(2026, 11, 5),)
    assert nomes["ALUGUEL"].valor_centavos == -120_000
    assert len(p.dias) == 30 and p.saldo_informado
    assert p.dias[-1].saldo_centavos == 50_000 + p.total_entradas_centavos - p.total_saidas_centavos
    assert all(d.inferior_centavos <= d.saldo_centavos <= d.superior_centavos for d in p.dias)


def test_quem_gasta_mais_do_que_ganha_recebe_o_alerta_com_antecedencia():
    p = prever(mes_a_mes(renda=150_000, aluguel=140_000), date(2026, 11, 1), 90, 100_000)

    assert p.dia_do_furo is not None and p.probabilidade_de_furo > 0.5
    assert "negativo" in p.alerta
    assert (p.dia_do_furo - date(2026, 11, 1)).days >= 0


def test_sem_saldo_informado_a_previsao_diz_que_partiu_de_zero():
    p = prever(mes_a_mes(), date(2026, 11, 1), 30, None)

    assert not p.saldo_informado and p.saldo_inicial_centavos == 0
    assert "saldo atual" in p.observacoes[0]
    assert p.dia_do_furo is None and p.alerta is None, "sobra dinheiro no mês: sem alarme pelo dia 1"


def test_sem_saldo_o_alerta_so_vem_se_as_saidas_passam_as_entradas_no_periodo():
    p = prever(mes_a_mes(renda=150_000, aluguel=140_000), date(2026, 11, 1), 30, None)

    assert p.dia_do_furo is None and p.probabilidade_de_furo > 0.5
    assert "nos próximos 30 dias as saídas passam as entradas" in p.alerta


def test_extrato_velho_e_avisado():
    p = prever(mes_a_mes(meses=(5, 6, 7, 8)), date(2026, 11, 1), 30, 0)

    assert any("lançamento mais recente" in o for o in p.observacoes)


def test_o_futuro_nao_entra_na_previsao():
    base = mes_a_mes()
    com_futuro = [*base, mov(date(2026, 11, 20), -9_000_000)]

    assert prever(com_futuro, date(2026, 11, 1), 30, 0) == prever(base, date(2026, 11, 1), 30, 0)


# --- orçamento --------------------------------------------------------------


def _raios(transacoes):
    return [montar_raio_x(m, transacoes) for m in sorted({t.mes for t in transacoes})]


def test_orcamento_usa_a_media_dos_tres_ultimos_meses_fechados():
    transacoes = mes_a_mes() + [mov(date(2026, 11, 2), -999_999)]

    o = montar_orcamento(_raios(transacoes), "2026-11", None)

    assert o.meses == ("2026-08", "2026-09", "2026-10")
    assert (o.renda_centavos, o.minimo_existencial_centavos, o.folga_centavos) == (300_000, 200_000, 100_000)


def test_sobra_desconta_todos_os_gastos_e_limita_o_quanto_poupar():
    """Teste de uso de 03/12/2026: folga de R$ 2.129 para quem terminava o mês com R$ 15."""
    from pandora_api.dominio.conversa import ContextoDaPessoa

    transacoes = [
        mov(date(2026, 10, 5), 340_000, "SALARIO", Categoria.RENDA),
        mov(date(2026, 10, 6), -88_000, "ALUGUEL", Categoria.MORADIA, essencial=True),
        mov(date(2026, 10, 9), -230_000, "IFOOD", Categoria.ALIMENTACAO, essencial=False),
        mov(date(2026, 10, 20), -21_000, "SHOPEE", Categoria.COMPRAS_IMPULSO, essencial=False),
        mov(date(2026, 10, 21), -50_000, "APLICACAO CDB", Categoria.INVESTIMENTO),
    ]

    [raio] = _raios(transacoes)
    o = montar_orcamento([raio], "2026-11", None)

    assert (raio.folga_centavos, raio.gasto_total_centavos, raio.sobra_centavos) == (252_000, 339_000, 1_000)
    assert o.sobra_centavos == 1_000
    assert ContextoDaPessoa(orcamento=o).sobra_para_poupar_centavos == 1_000


def test_sem_renda_medida_vale_a_declarada_e_sem_nenhuma_nao_ha_orcamento():
    so_gastos = [mov(date(2026, 10, 3), -20_000)]
    perfil = Perfil(uuid4(), datetime.now(FUSO_DA_PESSOA), renda_mensal_centavos=250_000)

    o = montar_orcamento(_raios(so_gastos), "2026-11", perfil)

    assert (o.renda_centavos, o.renda_declarada, o.minimo_existencial_centavos) == (250_000, True, 20_000)
    assert montar_orcamento(_raios(so_gastos), "2026-11", None) is None


def test_piso_de_renda_e_o_pior_mes_recente():
    transacoes = [
        mov(date(2026, m, 5), valor, "REPASSE", Categoria.RENDA)
        for m, valor in ((8, 180_000), (9, 320_000), (10, 260_000))
    ]

    piso = montar_piso(_raios(transacoes), "2026-11")

    assert (piso.piso_centavos, piso.tipica_centavos, piso.sobra_dos_meses_bons_centavos) == (180_000, 260_000, 80_000)
    assert montar_piso(_raios(transacoes[:1]), "2026-11") is None


# --- apostas ----------------------------------------------------------------


def _aposta(dia, valor, hora=12, **extra):
    return mov(dia, valor, "PIX BETANO", Categoria.APOSTAS_BETS, hora=hora, essencial=False, **extra)


def test_perda_liquida_noite_e_logo_depois_de_receber(detector_apostas):
    transacoes = [
        mov(date(2026, 11, 5), 300_000, "SALARIO", Categoria.RENDA, hora=8),
        _aposta(date(2026, 11, 5), -20_000, hora=23),
        _aposta(date(2026, 11, 8), -10_000, hora=14),
        _aposta(date(2026, 11, 9), 5_000),
        _aposta(date(2026, 8, 1), -99_000),
    ]

    r = resumir(transacoes, detector_apostas, date(2026, 11, 1), HOJE)

    assert (r.quantidade, r.apostado_centavos, r.premios_centavos) == (2, 30_000, 5_000)
    assert r.perda_liquida_centavos == 25_000
    assert (r.noturnas, r.noturnas_centavos) == (1, 20_000)
    assert (r.apos_receber, r.apos_receber_centavos) == (1, 20_000)
    assert r.dias_desde_a_ultima == 2
    assert r.percentual_da_renda == D("8.3")
    assert [m.perda_centavos for m in r.meses] == [25_000]


def test_meia_noite_em_ponto_e_hora_desconhecida(detector_apostas):
    r = resumir([_aposta(date(2026, 11, 5), -100, hora=0)], detector_apostas, date(2026, 11, 1), HOJE)

    assert (r.com_horario, r.noturnas) == (0, 0)


def test_a_correcao_da_pessoa_vence_o_detector(detector_apostas):
    compra = mov(date(2026, 11, 5), -100, "PIX BETANO", Categoria.LAZER)
    corrigida = mov(date(2026, 11, 5), -100, "PIX BETANO", Categoria.LAZER, origem=OrigemCategoria.PESSOA)

    assert e_aposta(compra, detector_apostas) is not None
    assert e_aposta(corrigida, detector_apostas) is None


def test_compra_comum_nao_vira_aposta(detector_apostas):
    for descricao in ("SUPERMERCADO BOM PRECO", "STEAM GAMES", "LOTERICA CENTRAL"):
        t = mov(date(2026, 11, 5), -100, descricao, mcc="7995" if "LOTERICA" in descricao else None)
        assert e_aposta(t, detector_apostas) is None, descricao


# --- score ------------------------------------------------------------------


def test_nota_do_custo_interpola_entre_as_faixas():
    assert [nota_do_custo(D(c)) for c in (0, 30, 45, 400, 900)] == [100, 80, 70, 0, 0]


def test_componente_sem_dado_sai_da_conta_e_e_avisado():
    o = montar_orcamento(_raios(mes_a_mes()), "2026-11", None)

    score = calcular_score(o, [], None, None)

    assert [c.nome for c in score.componentes] == [Componente.COMPROMETIMENTO_RENDA, Componente.CUSTO_MEDIO_DIVIDA]
    assert score.valor == 100
    assert sum(c.peso for c in score.componentes) == D("1.0000")
    assert any("guardado" in a for a in score.ausentes)


def test_parcela_no_extrato_sem_divida_cadastrada_nao_vale_nota_maxima():
    o = montar_orcamento(_raios(mes_a_mes()), "2026-11", None)

    score = calcular_score(
        o, [], Perfil(uuid4(), datetime.now(FUSO_DA_PESSOA), reserva_centavos=0), None, paga_dividas_no_extrato=True
    )

    assert [c.nome for c in score.componentes] == [Componente.RESERVA]
    assert any("nenhuma está cadastrada" in a for a in score.ausentes)


def test_extrato_longo_sem_aposta_vale_nota_maxima_no_componente(detector_apostas):
    """Teste de uso de 03/12/2026: sem aposta, o componente sumia e o score ficava só com a reserva (0)."""
    o = montar_orcamento(_raios(mes_a_mes()), "2026-11", None)
    sem_apostas = resumir(mes_a_mes(), detector_apostas, date(2026, 6, 1), HOJE)
    perfil = Perfil(uuid4(), datetime.now(FUSO_DA_PESSOA), reserva_centavos=0)

    curto = calcular_score(o, [], perfil, sem_apostas, paga_dividas_no_extrato=True, dias_de_extrato=20)
    longo = calcular_score(o, [], perfil, sem_apostas, paga_dividas_no_extrato=True, dias_de_extrato=90)

    assert [c.nome for c in curto.componentes] == [Componente.RESERVA]
    assert [(c.nome, c.valor) for c in longo.componentes] == [
        (Componente.RESERVA, 0),
        (Componente.DIAS_SEM_APOSTAS, 100),
    ]
    assert longo.valor == 50


def test_divida_quitada_no_cadastro_continua_contando():
    from test_dividas import analisada

    o = montar_orcamento(_raios(mes_a_mes()), "2026-11", None)

    score = calcular_score(o, [analisada(saldo=0)], None, None, paga_dividas_no_extrato=True)

    assert Componente.COMPROMETIMENTO_RENDA in [c.nome for c in score.componentes]


def test_score_pela_api_percebe_a_parcela_no_extrato(consentido, lancar):
    lancar(mes_a_mes(meses=(8, 9, 10)))
    lancar([mov(date(2026, 10, 12), -40_000, "PARCELA EMPRESTIMO", Categoria.DIVIDA_JUROS)])
    consentido.patch("/perfil", json={"reserva_centavos": 0})

    score = consentido.get("/score").json()

    assert "comprometimento_renda" not in [c["nome"] for c in score["componentes"]]
    assert any("nenhuma está cadastrada" in a for a in score["ausentes"])


def test_so_falta_cadastrar_a_divida_e_o_aviso_diz_isso(consentido, lancar):
    lancar(mes_a_mes(meses=(8, 9, 10)))
    lancar([mov(date(2026, 10, 12), -40_000, "PARCELA EMPRESTIMO", Categoria.DIVIDA_JUROS)])

    resposta = consentido.get("/score")

    assert resposta.status_code == 409, resposta.text
    assert "nenhuma dívida está cadastrada" in resposta.json()["detail"]


def test_sem_renda_e_sem_divida_nao_ha_score():
    assert calcular_score(None, [], None, None) is None


# --- proposta do dossiê -----------------------------------------------------


@pytest.mark.parametrize(
    ("valor", "pesos"), [(100, [1, 1, 1]), (75_000, [420_000, 580_000, 36_000]), (1, [5, 7]), (0, [3])]
)
def test_rateio_nao_perde_nem_cria_centavo(valor, pesos):
    partes = ratear(valor, pesos)

    assert sum(partes) == valor and all(p >= 0 for p in partes)


def test_proposta_respeita_sessenta_meses():
    from test_dividas import analisada

    (grande,) = montar_proposta([analisada(saldo=10_000_000)], 10_000)

    assert (grande.meses, grande.saldo_ao_fim_centavos) == (60, 9_400_000)
    assert montar_proposta([analisada()], 0) == ()


# --- API --------------------------------------------------------------------


@pytest.fixture
def consentido(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


@pytest.fixture
def lancar(consentido, repos):
    dono: UUID = next(iter(repos[0].dados))
    return lambda transacoes: repos[4].adicionar(dono, list(transacoes))


@pytest.mark.parametrize("horizonte", [30, 60, 90])
def test_previsao_pela_api(consentido, lancar, horizonte):
    lancar(mes_a_mes(meses=(8, 9, 10)))
    consentido.patch("/perfil", json={"saldo_atual_centavos": 80_000})

    p = consentido.get("/previsao", params={"horizonte": horizonte}).json()

    assert len(p["pontos"]) == horizonte and p["saldo_inicial_centavos"] == 80_000
    assert p["pontos"][0]["data"] == "2026-11-10"
    assert p["calculo"]["fonte"] == "motor_deterministico"


def test_saldo_de_hoje_nao_serve_para_outra_data(consentido, lancar):
    lancar(mes_a_mes(meses=(7, 8, 9)))
    consentido.patch("/perfil", json={"saldo_atual_centavos": 80_000})

    p = consentido.get("/previsao", params={"a_partir_de": "2026-10-01"}).json()

    assert (p["saldo_informado"], p["saldo_inicial_centavos"]) == (False, 0)


def test_apostas_pela_api_com_o_aviso_legal(consentido, lancar):
    from pandora_api.adaptadores.deteccao.apostas import DetectorSpa

    lancar([_aposta(date(2026, 11, 5), -20_000, hora=23), _aposta(date(2026, 10, 1), -10_000)])

    r = consentido.get("/apostas", params={"meses": 2}).json()

    assert (r["perda_liquida_centavos"], r["noturnas"]) == (30_000, 1)
    assert "1.394" in r["aviso_legal"]
    assert r["versao_modelo"] == DetectorSpa.versao_modelo
    assert len(r["transacoes"]) == 2
    assert consentido.get("/apostas", params={"meses": 1}).json()["perda_liquida_centavos"] == 20_000
    assert consentido.get("/apostas", params={"meses": 13}).status_code == 422


def test_golpe_aparece_nos_atipicos_e_compra_comum_nao(consentido, lancar):
    from pandora_api.adaptadores.deteccao.anomalias import AnomaliasIsolationForest

    rotina = [
        mov(HOJE - timedelta(days=n), -3_000 - (n % 7) * 100, "PADARIA PAO QUENTE", hora=8 + n % 10)
        for n in range(8, 120, 2)
    ]
    golpe = mov(HOJE - timedelta(days=1), -450_000, "PIX CONTA DESCONHECIDA", Categoria.TRANSFERENCIA, hora=2)
    comum = mov(HOJE - timedelta(days=2), -3_200, "PADARIA PAO QUENTE", hora=9)
    lancar([*rotina, golpe, comum])

    achados = consentido.get("/atipicos", params={"dias": 7}).json()

    assert [a["transacao"]["id"] for a in achados] == [str(golpe.id)]
    assert achados[0]["pontuacao"] >= 0.8 and achados[0]["motivos"]
    assert achados[0]["versao_modelo"] == AnomaliasIsolationForest.versao_modelo


def test_piso_de_renda_e_score_pela_api(consentido, lancar):
    lancar(mes_a_mes(meses=(8, 9, 10)))
    consentido.patch("/perfil", json={"reserva_centavos": 600_000})

    assert consentido.get("/orcamento/piso").json()["piso_centavos"] == 300_000
    score = consentido.get("/score").json()
    reserva = next(c for c in score["componentes"] if c["nome"] == "reserva")
    assert reserva["valor"] == 50, "seis meses de R$ 2.000 pedem R$ 12.000"
    assert score["calculo"]["fonte"] == "motor_deterministico"


def test_dossie_em_pdf(consentido, lancar):
    import pdfplumber

    lancar(mes_a_mes(meses=(8, 9, 10)))
    assert consentido.post("/dossie").status_code == 409, "sem dívida"
    consentido.post(
        "/dividas",
        json={"credor": "Banco <Alfa> & Cia", "modalidade": "credito_pessoal", "saldo_centavos": 580_000},
    )

    r = consentido.post("/dossie")

    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    with pdfplumber.open(BytesIO(r.content)) as pdf:
        texto = " ".join("\n".join(p.extract_text() for p in pdf.pages).split())
    for trecho in ("14.181", "Banco <Alfa> & Cia", "R$ 5.800,00", "carla@exemplo.com"):
        assert trecho in texto
    assert "R$ 1.000,00" in texto, "a folga vira a parcela proposta"


# --- aviso do repasse --------------------------------------------------------

AGORA_DO_REPASSE = datetime(2026, 11, 11, 9, 15, tzinfo=FUSO_DA_PESSOA)
"""Uma quarta-feira, minutos depois do repasse."""


def _repasse(dia, valor=112_000):
    return mov(dia, valor, "REPASSE SEMANAL", Categoria.RENDA, hora=9)


def _semanas_com_aposta():
    quartas = (date(2026, 10, 14), date(2026, 10, 21), date(2026, 10, 28), date(2026, 11, 4))
    return [
        *(_repasse(d) for d in quartas),
        *(_aposta(d, -8_000, hora=11) for d in quartas),
        _aposta(date(2026, 10, 18), -50_000),  # fora das 24 h: não entra
        _aposta(date(2026, 10, 7), -30_000, hora=11),  # quinto recebimento para trás: não entra
        _repasse(date(2026, 10, 7)),
        _repasse(date(2026, 11, 11)),
    ]


def _trava(tipo, **campos):
    return Trava(uuid4(), uuid4(), tipo, 24, datetime(2026, 11, 1, tzinfo=FUSO_DA_PESSOA), **campos)


def _divida(credor, parcela, modalidade=Modalidade.FINANCIAMENTO):
    agora = datetime(2026, 11, 1, tzinfo=FUSO_DA_PESSOA)
    return Divida(
        uuid4(), uuid4(), credor, modalidade, 500_000, None, parcela, 12, None, 0, OrigemDivida.MANUAL, agora, agora
    )


def test_repasse_compara_o_apostado_com_a_parcela(detector_apostas):
    a = avisar(_semanas_com_aposta(), detector_apostas, [], [_divida("Moto", 45_000)], AGORA_DO_REPASSE)

    assert (a.data_da_entrada, a.entrada_centavos) == (date(2026, 11, 11), 112_000)
    assert (a.entradas_comparadas, a.apostado_apos_centavos) == (4, 32_000)
    assert (a.referencia.credor, a.referencia.valor_centavos, a.proporcao_pct) == ("Moto", 45_000, 71)
    assert a.pausa_noturna_ativa is False


def test_repasse_sem_divida_usa_o_maior_gasto_essencial(detector_apostas):
    gasolina = [mov(date(2026, m, 10), -20_000, "POSTO", Categoria.TRANSPORTE, essencial=True) for m in (8, 9, 10, 11)]
    mercado = [mov(date(2026, m, 12), -5_000, "MERCADO", Categoria.ALIMENTACAO) for m in (8, 9, 10)]
    pausa = _trava(TipoTrava.PAUSA_NOTURNA, inicio=time(23), fim=time(3))

    a = avisar([*_semanas_com_aposta(), *gasolina, *mercado], detector_apostas, [pausa], [], AGORA_DO_REPASSE)

    assert a.referencia.tipo == TipoReferencia.GASTO_MENSAL
    assert (a.referencia.categoria, a.referencia.valor_centavos) == (Categoria.TRANSPORTE, 20_000)
    assert a.proporcao_pct == 160
    assert a.pausa_noturna_ativa is True


def test_sem_aposta_e_sem_pedido_nao_ha_aviso(detector_apostas):
    assert avisar([_repasse(date(2026, 11, 11))], detector_apostas, [], [], AGORA_DO_REPASSE) is None


def test_repasse_antigo_so_avisa_no_dia_escolhido(detector_apostas):
    semanas = _semanas_com_aposta()[:-1]  # o dinheiro desta quarta ainda não está no extrato
    quinta = AGORA_DO_REPASSE + timedelta(days=1)
    aviso = _trava(TipoTrava.AVISO_POS_RENDA, dia_da_semana=2)

    assert avisar(semanas, detector_apostas, [], [], AGORA_DO_REPASSE) is None
    assert avisar(semanas, detector_apostas, [aviso], [], quinta) is None
    a = avisar(semanas, detector_apostas, [aviso], [], AGORA_DO_REPASSE)
    assert (a.data_da_entrada, a.entrada_centavos, a.apostado_apos_centavos) == (None, None, 32_000)


def test_pausa_desligada_nao_conta_como_ativa(detector_apostas):
    pedido = AGORA_DO_REPASSE - timedelta(hours=25)
    pausa = _trava(TipoTrava.PAUSA_NOTURNA, inicio=time(23), fim=time(3), desligamento_pedido_em=pedido)

    a = avisar(_semanas_com_aposta(), detector_apostas, [pausa], [], AGORA_DO_REPASSE)

    assert a.pausa_noturna_ativa is False
    assert a.referencia is None and a.proporcao_pct is None


def test_rota_do_repasse_comeca_sem_aviso(autenticado):
    assert autenticado.get("/apostas/repasse").json() == {"aviso": None}

    autenticado.post("/travas", json={"tipo": "aviso_pos_renda", "dia_da_semana": HOJE.weekday()})
    aviso = autenticado.get("/apostas/repasse").json()["aviso"]

    assert (aviso["entrada_centavos"], aviso["apostado_apos_centavos"], aviso["referencia"]) == (None, 0, None)


# --- cartões e faturas na previsão (RF13) --------------------------------------


def _compras_do_cartao(conta="CARTAO-1"):
    compras = []
    for dia in (date(2026, 9, 20), date(2026, 10, 3), date(2026, 10, 18), date(2026, 11, 2), date(2026, 11, 8)):
        t = mov(dia, -30_000, "LOJA ONLINE", Categoria.COMPRAS_IMPULSO, forma=FormaPagamento.CARTAO_CREDITO)
        compras.append(replace(t, conta_id=conta))
    return compras


def test_cartao_cadastrado_poe_a_fatura_na_previsao(consentido, lancar):
    lancar(mes_a_mes(meses=(8, 9, 10)))
    lancar(_compras_do_cartao())
    consentido.patch("/perfil", json={"saldo_atual_centavos": 500_000})

    pendentes = consentido.get("/cartoes").json()["contas_para_cadastrar"]
    assert pendentes == [{"conta_id": "CARTAO-1", "lancamentos": 5}]
    criado = consentido.post(
        "/cartoes", json={"apelido": "Roxinho", "conta_id": "CARTAO-1", "dia_fechamento": 1, "dia_vencimento": 15}
    )
    assert criado.status_code == 201, criado.text
    assert consentido.get("/cartoes").json()["contas_para_cadastrar"] == []

    previsao = consentido.get("/previsao", params={"horizonte": 30}).json()

    (fatura,) = previsao["faturas"]
    assert fatura["apelido"] == "Roxinho"
    assert fatura["vencimento"] == "2026-11-15"
    assert fatura["lancado_centavos"] >= 30_000


def test_cartao_repetido_conflita_e_apagar_funciona(consentido, lancar):
    lancar(_compras_do_cartao())
    dados = {"apelido": "Roxinho", "conta_id": "CARTAO-1", "dia_fechamento": 1, "dia_vencimento": 15}
    cartao = consentido.post("/cartoes", json=dados).json()

    assert consentido.post("/cartoes", json=dados).status_code == 409
    assert consentido.post("/cartoes", json=dados | {"conta_id": "OUTRO", "dia_vencimento": 1}).status_code == 422
    assert consentido.delete(f"/cartoes/{cartao['id']}").status_code == 204
    assert consentido.delete(f"/cartoes/{cartao['id']}").status_code == 404
    assert consentido.get("/cartoes").json()["cartoes"] == []


def test_cartao_pede_consentimento(autenticado):
    resposta = autenticado.post(
        "/cartoes", json={"apelido": "Roxinho", "conta_id": "CARTAO-1", "dia_fechamento": 1, "dia_vencimento": 15}
    )

    assert resposta.status_code == 403
