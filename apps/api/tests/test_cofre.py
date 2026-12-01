"""Cofre do Benefício (RF11): saídas nas 48 horas depois de o benefício cair, e a trava que liga o aviso."""

from datetime import UTC, datetime
from uuid import UUID

from test_humor import lancamento

from pandora_api.adaptadores.deteccao.apostas import DetectorSpa
from pandora_api.dominio.cofre import e_beneficio, vigiar
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria

AGORA = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


def em(mes, dia, hora=0, minuto=0):
    return datetime(2026, mes, dia, hora, minuto, tzinfo=FUSO_DA_PESSOA)


def beneficio(quando, valor=70_000, descricao="CRÉDITO BOLSA FAMÍLIA"):
    return lancamento(quando, valor, Categoria.RENDA, descricao=descricao)


def extrato():
    return [
        beneficio(em(10, 17, 6, 40)),
        lancamento(em(10, 17, 23, 12), -12_000, Categoria.APOSTAS_BETS, descricao="PIX ENVIADO BET.BR"),
        lancamento(em(10, 18, 2, 5), -20_000, descricao="PIX ENVIADO JOGOS ONLINE"),
        lancamento(em(10, 18, 9, 0), -5_000, descricao="MERCADO"),  # R$ 50 exatos não passa do limite
        lancamento(em(10, 19, 6, 41), -9_000, descricao="DEPOIS DAS 48 HORAS"),
        lancamento(em(10, 17, 6, 39), -9_000, descricao="ANTES DO CREDITO"),
    ]


def test_conta_so_o_que_saiu_acima_de_50_reais_nas_48_horas_seguintes():
    (credito,) = vigiar(extrato(), DetectorSpa(), AGORA)

    assert [(s.descricao, s.valor_centavos) for s in credito.saidas] == [
        ("PIX ENVIADO BET.BR", 12_000),
        ("PIX ENVIADO JOGOS ONLINE", 20_000),
    ]
    assert credito.saiu_centavos == 32_000 and credito.saidas[0].aposta


def test_sem_hora_no_extrato_vale_o_dia_do_credito_e_os_dois_seguintes():
    dias = [lancamento(em(10, dia), -6_000, descricao=f"DIA {dia}") for dia in (16, 17, 18, 19, 20)]

    (credito,) = vigiar([beneficio(em(10, 17)), *dias], DetectorSpa(), AGORA)

    assert [s.descricao for s in credito.saidas] == ["DIA 17", "DIA 18", "DIA 19"]


def test_so_beneficios_recentes_do_mais_novo_ao_mais_antigo():
    creditos = vigiar(
        [beneficio(em(8, 17)), beneficio(em(9, 17)), beneficio(em(10, 17)), beneficio(em(11, 20))],
        DetectorSpa(),
        AGORA,
    )

    assert [c.data_hora.month for c in creditos] == [10, 9]


def test_reconhece_o_nome_do_beneficio_com_ou_sem_acento_e_so_em_entrada():
    for descricao in ("BOLSA FAMILIA", "Crédito INSS", "BPC LOAS", "AUXÍLIO BRASIL", "SEGURO-DESEMPREGO"):
        assert e_beneficio(beneficio(em(10, 1), descricao=descricao)), descricao
    assert not e_beneficio(beneficio(em(10, 1), -100, "BOLSA FAMILIA"))
    for descricao in ("PIX RECEBIDO DIARIA", "SALARIO", "BENEFICIARIO TESTE"):
        assert not e_beneficio(beneficio(em(10, 1), descricao=descricao)), descricao


def test_rota_diz_se_a_pessoa_pediu_o_aviso_e_a_trava_espera_para_desligar(autenticado, repos, relogio):
    usuario = autenticado.get("/eu").json()["id"]
    repos[4].adicionar(UUID(usuario), extrato())

    antes = autenticado.get("/protecao/beneficio").json()
    assert (antes["ligado"], antes["limite_centavos"], antes["horas"]) == (False, 5_000, 48)

    trava = autenticado.post("/travas", json={"tipo": "cofre_do_beneficio", "resfriamento_horas": 48})
    assert trava.status_code == 201, trava.text
    assert trava.json()["inicio"] is None and trava.json()["valendo_agora"] is False

    corpo = autenticado.get("/protecao/beneficio").json()
    assert corpo["ligado"] is True
    (credito,) = corpo["creditos"]
    assert (credito["saiu_centavos"], len(credito["saidas"])) == (32_000, 2)
    assert credito["calculo"]["fonte"] == "motor_deterministico"

    # Pedir para desligar não desliga na hora.
    autenticado.post(f"/travas/{trava.json()['id']}/desligamento")
    assert autenticado.get("/protecao/beneficio").json()["ligado"] is True
    relogio.avancar(hours=49)
    login = {"email": "carla@exemplo.com", "senha": "senha-forte-1"}
    autenticado.headers["Authorization"] = f"Bearer {autenticado.post('/auth/sessoes', json=login).json()['token']}"
    assert autenticado.get("/protecao/beneficio").json()["ligado"] is False


def test_rota_exige_sessao(cliente):
    assert cliente.get("/protecao/beneficio").status_code == 401
