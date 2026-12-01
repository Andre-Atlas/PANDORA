"""Painel do Casal (RF16, persona 07): opt-in das duas pessoas, só metas escolhidas e saldo somado."""

from __future__ import annotations

import pytest

SALARIO = (
    "data;descricao;valor;forma_pagamento\n"
    + "".join(
        f"2026-{mes:02d}-05T09:00:00;SALARIO ESCOLA;5200.00;TED\n"
        f"2026-{mes:02d}-12T09:00:00;ALUGUEL IMOBILIARIA;-1800.00;BOLETO\n"
        f"2026-{mes:02d}-18T20:00:00;MERCADO SEGREDO {mes};-640.00;DEBITO\n"
        for mes in (8, 9, 10, 11)
    )
).encode()


def _conta(cliente, email: str, finalidades=("diagnostico_financeiro", "painel_do_casal")) -> str:
    dados = {"email": email, "senha": "senha-forte-1"}
    cliente.post("/auth/cadastro", json=dados)
    token = cliente.post("/auth/sessoes", json=dados).json()["token"]
    _usar(cliente, token)
    for finalidade in finalidades:
        cliente.post("/consentimentos", json={"finalidade": finalidade, "versao_termo": "2026-11"})
    return token


def _usar(cliente, token: str) -> None:
    cliente.headers["Authorization"] = f"Bearer {token}"


def _com_extrato(cliente, saldo: int, meta: str) -> str:
    assert cliente.post("/extratos", files={"arquivo": ("e.csv", SALARIO, "text/csv")}).status_code < 300
    assert cliente.patch("/perfil", json={"saldo_atual_centavos": saldo}).status_code == 200
    return cliente.post("/metas", json={"nome": meta, "alvo_centavos": 600_000}).json()["id"]


def _convidar(cliente) -> str:
    corpo = {"seu_nome": "Rafael", "nome_da_outra_pessoa": "Camila"}
    resposta = cliente.post("/casal/convite", json=corpo)
    assert resposta.status_code == 201
    return resposta.json()["codigo"]


@pytest.fixture
def casal(cliente):
    """Dois com extrato, saldo e uma meta cada; o convite aceito."""
    rafael = _conta(cliente, "rafael@exemplo.com")
    meta_dele = _com_extrato(cliente, 100_000, "Escola da filha")
    cliente.post("/metas", json={"nome": "Surpresa", "alvo_centavos": 50_000})
    codigo = _convidar(cliente)
    camila = _conta(cliente, "camila@exemplo.com")
    meta_dela = _com_extrato(cliente, 250_000, "Reforma")
    assert cliente.post("/casal/convites/aceite", json={"codigo": codigo}).status_code == 201
    return cliente, (rafael, meta_dele), (camila, meta_dela)


def test_convite_diz_o_que_aparece_antes_do_aceite(cliente):
    _conta(cliente, "rafael@exemplo.com")
    codigo = _convidar(cliente)
    assert cliente.get("/casal").json()["situacao"] == "convite_enviado"
    assert cliente.post("/casal/convites/consulta", json={"codigo": codigo}).status_code == 422, "o próprio"

    _conta(cliente, "camila@exemplo.com", finalidades=())
    previa = cliente.post("/casal/convites/consulta", json={"codigo": codigo}).json()
    assert (previa["de"], previa["para"]) == ("Rafael", "Camila")
    assert "Lançamentos" in previa["nao_aparece"] and "diferença" in previa["deducao"]
    sem = cliente.post("/casal/convites/aceite", json={"codigo": codigo})
    assert sem.status_code == 403, "sem autorizar, não entra"
    assert cliente.get("/casal").json()["situacao"] == "sem_painel"


def test_so_as_metas_escolhidas_e_o_saldo_somado_aparecem(casal):
    cliente, (rafael, meta_dele), (camila, meta_dela) = casal
    inicial = cliente.get("/casal").json()
    assert inicial["situacao"] == "ativo" and inicial["com"] == "Rafael" and inicial["metas"] == []
    assert inicial["saldo"]["hoje_centavos"] == 350_000
    assert inicial["saldo"]["menor_centavos"] <= 350_000

    cliente.put("/casal/metas", json={"metas": [meta_dela]})
    _usar(cliente, rafael)
    painel = cliente.put("/casal/metas", json={"metas": [meta_dele]}).json()
    assert {(m["de"], m["nome"], m["minha"]) for m in painel["metas"]} == {
        ("Rafael", "Escola da filha", True),
        ("Camila", "Reforma", False),
    }
    texto = cliente.get("/casal").text
    for segredo in ("MERCADO SEGREDO", "ALUGUEL", "SALARIO"):
        assert segredo not in texto
    assert "Surpresa" not in str(painel["metas"])

    _usar(cliente, camila)
    dela = cliente.get("/casal").json()
    assert "Surpresa" not in str(dela), "meta não escolhida não aparece nem na lista da outra"
    assert [m["nome"] for m in dela["minhas_metas"]] == ["Reforma"]
    assert dela["saldo"] == painel["saldo"], "a soma é a mesma para os dois"


def test_nao_da_para_mostrar_a_meta_da_outra_pessoa(casal):
    cliente, (_, meta_dele), _ = casal
    assert cliente.put("/casal/metas", json={"metas": [meta_dele]}).status_code == 422


def test_sem_o_saldo_de_um_nao_ha_soma(casal):
    cliente, (rafael, _), (camila, _) = casal
    cliente.patch("/perfil", json={"saldo_atual_centavos": None})
    _usar(cliente, rafael)
    painel = cliente.get("/casal").json()
    assert painel["saldo"] is None and painel["sem_saldo"] == ["Camila"]


def test_retirar_a_autorizacao_pausa_para_os_dois(casal):
    cliente, (rafael, _), (camila, meta_dela) = casal
    cliente.put("/casal/metas", json={"metas": [meta_dela]})
    for c in cliente.get("/consentimentos").json():
        if c["finalidade"] == "painel_do_casal":
            assert cliente.post(f"/consentimentos/{c['id']}/revogacao").status_code == 200
    for token in (rafael, camila):
        _usar(cliente, token)
        painel = cliente.get("/casal").json()
        assert (painel["situacao"], painel["metas"], painel["saldo"]) == ("pausado", [], None)


def test_um_sai_e_nada_continua_a_mostra(casal):
    cliente, (rafael, meta_dele), (camila, meta_dela) = casal
    cliente.put("/casal/metas", json={"metas": [meta_dela]})
    _usar(cliente, rafael)
    assert cliente.delete("/casal").status_code == 204
    assert cliente.delete("/casal").status_code == 404
    _usar(cliente, camila)
    assert cliente.get("/casal").json()["situacao"] == "sem_painel"

    codigo = _convidar(cliente)
    _usar(cliente, rafael)
    novo = cliente.post("/casal/convites/aceite", json={"codigo": codigo}).json()
    assert novo["metas"] == [], "o painel novo começa vazio"


def test_uma_pessoa_fica_em_um_painel_so_e_o_codigo_vale_uma_vez(casal):
    cliente, (rafael, _), (camila, _) = casal
    corpo = {"seu_nome": "Camila", "nome_da_outra_pessoa": "Outra"}
    assert cliente.post("/casal/convite", json=corpo).status_code == 409
    _conta(cliente, "terceira@exemplo.com")
    codigo = _convidar(cliente)
    _usar(cliente, camila)
    assert cliente.post("/casal/convites/aceite", json={"codigo": codigo}).status_code == 409
    _conta(cliente, "quarta@exemplo.com")
    assert cliente.post("/casal/convites/aceite", json={"codigo": codigo}).status_code == 201
    _conta(cliente, "quinta@exemplo.com")
    assert cliente.post("/casal/convites/aceite", json={"codigo": codigo}).status_code == 404


def test_apagar_a_conta_desfaz_o_painel(casal):
    cliente, (rafael, _), (camila, _) = casal
    assert cliente.delete("/eu/dados").status_code == 204
    _usar(cliente, rafael)
    assert cliente.get("/casal").json()["situacao"] == "sem_painel"
