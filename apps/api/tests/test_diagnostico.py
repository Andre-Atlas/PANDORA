"""Previsão (RF13), apostas (RF04), score (RF10), atípicos (RF11) e dossiê (RF12)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest

from pandora_api.dominio.apostas import e_aposta, resumir
from pandora_api.dominio.dossie import montar_proposta, ratear
from pandora_api.dominio.orcamento import montar_orcamento, montar_piso
from pandora_api.dominio.perfil import Perfil
from pandora_api.dominio.previsao import prever
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.score import Componente, calcular_score, nota_do_custo
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)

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
    lancar([_aposta(date(2026, 11, 5), -20_000, hora=23), _aposta(date(2026, 10, 1), -10_000)])

    r = consentido.get("/apostas", params={"meses": 2}).json()

    assert (r["perda_liquida_centavos"], r["noturnas"]) == (30_000, 1)
    assert "1.394" in r["aviso_legal"]
    assert len(r["transacoes"]) == 2
    assert consentido.get("/apostas", params={"meses": 1}).json()["perda_liquida_centavos"] == 20_000
    assert consentido.get("/apostas", params={"meses": 13}).status_code == 422


def test_golpe_aparece_nos_atipicos_e_compra_comum_nao(consentido, lancar):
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
