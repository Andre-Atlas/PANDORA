"""Perfil, metas e reserva (RF13/RF14), perfil de investidor (RF14) e travas (RF11)."""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import uuid4

import pytest
from falsos import TaxasFalsas

from pandora_api.dominio.meta import Meta
from pandora_api.dominio.reserva import (
    Classe,
    aliquota_de_ir,
    degraus,
    inflacao_acumulada,
    simular_reserva,
)
from pandora_api.dominio.suitability import PERGUNTAS, PerfilDeInvestidor, avaliar
from pandora_api.dominio.transacao import FUSO_DA_PESSOA
from pandora_api.dominio.travas import SituacaoTrava, TipoTrava, Trava

D = Decimal
AGORA = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
SEGURAS = {
    "objetivo": "longo_prazo",
    "prazo": "mais_5_anos",
    "reserva": "completa",
    "dividas": "nenhuma",
    "conhecimento": "variado",
    "oscilacao": "aportaria",
}


@pytest.fixture
def consentido(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


# --- travas -----------------------------------------------------------------


def _noturna(**extra) -> Trava:
    return Trava(uuid4(), uuid4(), TipoTrava.PAUSA_NOTURNA, 24, AGORA, time(23), time(3), **extra)


@pytest.mark.parametrize(
    ("hora", "vale"), [(22, False), (23, True), (0, True), (2, True), (3, False), (12, False)]
)
def test_pausa_noturna_atravessa_a_meia_noite_no_horario_de_brasilia(hora, vale):
    assert _noturna().valendo_agora(datetime(2026, 11, 10, hora, tzinfo=FUSO_DA_PESSOA)) is vale


def test_pedir_de_novo_nao_reinicia_a_espera():
    pedida = _noturna().pedir_desligamento(AGORA)

    assert pedida.pedir_desligamento(AGORA.replace(hour=20)) == pedida
    assert pedida.situacao(AGORA.replace(day=11, hour=11)) == SituacaoTrava.DESLIGANDO
    assert pedida.situacao(AGORA.replace(day=11, hour=12)) == SituacaoTrava.DESLIGADA


def test_trava_so_desliga_depois_da_espera(autenticado, relogio):
    r = autenticado.post("/travas", json={"tipo": "pausa_noturna", "resfriamento_horas": 48})
    assert r.status_code == 201, "proteger-se não depende de consentimento"
    trava = r.json()
    assert (trava["inicio"], trava["fim"], trava["situacao"]) == ("23:00:00", "03:00:00", "ativa")
    url = f"/travas/{trava['id']}"

    assert autenticado.post("/travas", json={"tipo": "pausa_noturna"}).status_code == 409
    assert autenticado.delete(url).status_code == 409
    pedido = autenticado.post(f"{url}/desligamento").json()
    assert (pedido["situacao"], pedido["desliga_em"]) == ("desligando", "2026-11-12T12:00:00Z")
    relogio.avancar(hours=47)
    # A sessão dura 24 h: entra de novo para seguir.
    token = autenticado.post("/auth/sessoes", json={"email": "carla@exemplo.com", "senha": "senha-forte-1"})
    autenticado.headers["Authorization"] = f"Bearer {token.json()['token']}"
    assert autenticado.delete(url).status_code == 409

    relogio.avancar(hours=1)
    assert autenticado.get("/travas").json()[0]["situacao"] == "desligada"
    assert autenticado.delete(f"{url}/desligamento").status_code == 404, "para voltar, liga outra"
    assert autenticado.delete(url).status_code == 204
    assert autenticado.get("/travas").json() == []


def test_desistir_de_desligar_mantem_a_trava(autenticado):
    trava = autenticado.post("/travas", json={"tipo": "aviso_pos_renda", "dia_da_semana": 1}).json()
    assert trava["valendo_agora"], "10/11/2026 é uma terça-feira"
    autenticado.post(f"/travas/{trava['id']}/desligamento")

    mantida = autenticado.delete(f"/travas/{trava['id']}/desligamento").json()

    assert (mantida["situacao"], mantida["desliga_em"]) == ("ativa", None)


@pytest.mark.parametrize(
    "corpo",
    [
        {"tipo": "aviso_pos_renda"},
        {"tipo": "pausa_noturna", "resfriamento_horas": 1},
        {"tipo": "pausa_noturna", "inicio": "22:00", "fim": "22:00"},
        {"tipo": "outra"},
    ],
)
def test_trava_invalida(autenticado, corpo):
    assert autenticado.post("/travas", json=corpo).status_code == 422


# --- perfil e metas ---------------------------------------------------------


def test_perfil_muda_so_o_que_vem_e_null_apaga(autenticado):
    assert autenticado.patch("/perfil", json={"sentimento": 2}).status_code == 403, "sem consentimento"
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    assert autenticado.get("/perfil").json()["sentimento"] is None

    autenticado.patch("/perfil", json={"sentimento": 2, "preocupacao": "apostas", "reserva_centavos": 100})
    perfil = autenticado.patch("/perfil", json={"reserva_centavos": None, "tipo_renda": "variavel"}).json()

    assert (perfil["sentimento"], perfil["preocupacao"], perfil["tipo_renda"]) == (2, "apostas", "variavel")
    assert perfil["reserva_centavos"] is None
    assert autenticado.patch("/perfil", json={"cpf": "1"}).status_code == 422


def test_aporte_mensal_da_meta_arredonda_para_cima():
    meta = Meta(uuid4(), uuid4(), "Viagem", 100_000, 0, date(2027, 2, 1), AGORA)

    assert meta.aporte_mensal_necessario(date(2026, 11, 10)) == 33_334
    assert meta.aporte_mensal_necessario(date(2027, 2, 1)) is None


def test_ciclo_de_uma_meta(consentido):
    nova = {"nome": "Reserva do CPF 529.982.247-25", "alvo_centavos": 100_000, "prazo": "2027-01-15"}
    meta = consentido.post("/metas", json=nova).json()
    assert "529.982" not in meta["nome"]
    assert (meta["falta_centavos"], meta["aporte_mensal_necessario_centavos"]) == (100_000, 50_000)

    url = f"/metas/{meta['id']}"
    alterada = consentido.patch(url, json={"guardado_centavos": 40_000, "prazo": None}).json()
    assert (alterada["falta_centavos"], alterada["prazo"]) == (60_000, None)
    assert consentido.patch(url, json={"nome": None}).status_code == 422
    assert consentido.delete(url).status_code == 204
    assert consentido.delete(url).status_code == 404


# --- reserva ----------------------------------------------------------------


def test_degraus_com_o_que_ja_foi_guardado():
    quinze, um, tres, seis = degraus(200_000, 200_000, 50_000)

    assert (quinze.nivel, um.nivel, tres.nivel) == (1, 1, D("0.3333"))
    assert (um.meses_para_completar, tres.meses_para_completar, seis.meses_para_completar) == (0, 8, 20)
    assert degraus(200_000, 0)[0].meses_para_completar is None


def test_imposto_regressivo_e_inflacao_pedem_doze_pontos():
    assert [aliquota_de_ir(d) for d in (180, 360, 720, 721)] == [D("0.225"), D("0.20"), D("0.175"), D("0.15")]
    ipca = TaxasFalsas().ipca
    assert inflacao_acumulada(ipca[:11]) is None
    assert inflacao_acumulada(ipca).quantize(D("1e-10")) == (D("1.004") ** 12 - 1).quantize(D("1e-10"))


def test_simulacao_confere_com_a_conta_feita_a_mao():
    taxas = TaxasFalsas()

    s = simular_reserva(0, 12, 100_000, taxas.series["432"], taxas.series["12"], taxas.ipca)

    por_classe = {c.classe: c for c in s.classes}
    selic = por_classe[Classe.TITULO_SELIC]
    assert (selic.bruto_centavos, selic.imposto_centavos, selic.liquido_centavos) == (113_750, 2_750, 111_000)
    poupanca = por_classe[Classe.POUPANCA]
    assert (poupanca.bruto_centavos, poupanca.imposto_centavos) == (106_168, 0)
    assert selic.poder_de_compra_centavos < selic.liquido_centavos


def test_reserva_pela_api(consentido, taxas):
    assert consentido.get("/reserva").status_code == 409, "sem gasto essencial conhecido"
    consentido.patch("/perfil", json={"gasto_essencial_centavos": 200_000})

    r = consentido.get("/reserva", params={"aporte_mensal_centavos": 10_000}).json()

    assert (r["essencial_centavos"], r["guardado_informado"]) == (200_000, False)
    assert [d["valor_centavos"] for d in r["degraus"]] == [100_000, 200_000, 600_000, 1_200_000]

    corpo = {"aporte_mensal_centavos": 10_000, "meses": 6}
    s = consentido.post("/reserva/simulacao", json=corpo).json()
    assert {c["classe"] for c in s["classes"]} == {"titulo_selic", "renda_fixa_cdi", "poupanca"}
    assert s["aportado_centavos"] == 60_000 and "recomendação" in s["avisos"][0]
    taxas.fora_do_ar = True
    assert consentido.post("/reserva/simulacao", json=corpo).status_code == 503


# --- perfil de investidor ---------------------------------------------------


def test_cada_resposta_que_trava_deixa_o_perfil_conservador():
    assert avaliar(uuid4(), SEGURAS, AGORA).perfil == PerfilDeInvestidor.ARROJADO
    for pergunta, opcao in (("prazo", "menos_1_ano"), ("reserva", "nada"), ("dividas", "caras")):
        r = avaliar(uuid4(), SEGURAS | {pergunta: opcao}, AGORA)
        assert (r.perfil, len(r.motivos)) == (PerfilDeInvestidor.CONSERVADOR, 1), pergunta


def test_faixas_de_pontos():
    meio = SEGURAS | {"objetivo": "meta", "conhecimento": "renda_fixa", "oscilacao": "esperaria"}
    assert avaliar(uuid4(), meio, AGORA).perfil == PerfilDeInvestidor.MODERADO
    assert avaliar(uuid4(), meio | {"prazo": "1_a_5_anos", "reserva": "parcial", "dividas": "controladas",
                                    "oscilacao": "sairia"}, AGORA).perfil == PerfilDeInvestidor.CONSERVADOR


def test_questionario_pela_api(consentido):
    perguntas = consentido.get("/suitability/perguntas").json()
    assert [p["id"] for p in perguntas] == [p.id for p in PERGUNTAS]
    assert "pontos" not in perguntas[0]["opcoes"][0]
    assert consentido.get("/suitability").status_code == 404

    faltando = {k: v for k, v in SEGURAS.items() if k != "prazo"}
    assert consentido.post("/suitability", json={"respostas": faltando}).status_code == 422
    assert consentido.post("/suitability", json={"respostas": SEGURAS | {"x": "y"}}).status_code == 422

    r = consentido.post("/suitability", json={"respostas": SEGURAS}).json()
    assert (r["perfil"], r["versao"]) == ("arrojado", "2026-11")
    assert consentido.get("/suitability").json() == r
