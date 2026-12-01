import json
from pathlib import Path

import pytest

from pandora_api.exportar_openapi import DESTINO, gerar

ROTAS_DO_CONTRATO = {
    ("post", "/extratos"),
    ("get", "/extratos/{extrato_id}"),
    ("get", "/transacoes"),
    ("patch", "/transacoes/{transacao_id}/categoria"),
    ("get", "/raio-x"),
    ("get", "/dividas"),
    ("get", "/score"),
    ("post", "/plano"),
    ("get", "/previsao"),
    ("get", "/orcamento/piso"),
    ("post", "/dividas"),
    ("patch", "/dividas/{divida_id}"),
    ("delete", "/dividas/{divida_id}"),
    ("post", "/dossie"),
    ("get", "/apostas"),
    ("get", "/atipicos"),
    ("get", "/travas"),
    ("post", "/travas"),
    ("post", "/travas/{trava_id}/desligamento"),
    ("delete", "/travas/{trava_id}/desligamento"),
    ("delete", "/travas/{trava_id}"),
    ("get", "/perfil"),
    ("patch", "/perfil"),
    ("get", "/metas"),
    ("post", "/metas"),
    ("get", "/reserva"),
    ("post", "/reserva/simulacao"),
    ("get", "/suitability/perguntas"),
    ("post", "/suitability"),
    ("post", "/chat"),
    ("post", "/chat/anexos"),
    ("post", "/verificacoes"),
    ("get", "/trilha"),
    ("get", "/trilha/licoes/{licao_id}"),
    ("post", "/trilha/licoes/{licao_id}/porque"),
    ("post", "/consentimentos"),
    ("delete", "/eu/dados"),
}


def test_openapi_json_esta_atualizado():
    assert Path(DESTINO).exists(), "Rode: uv run python -m pandora_api.exportar_openapi"
    assert Path(DESTINO).read_text(encoding="utf-8") == gerar(), (
        "openapi.json desatualizado. Rode: uv run python -m pandora_api.exportar_openapi "
        "e, no front, npm run api:tipos -w @pandora/web"
    )


def test_contrato_cobre_todas_as_areas_da_issue():
    caminhos = json.loads(gerar())["paths"]
    presentes = {(metodo, caminho) for caminho, ops in caminhos.items() for metodo in ops}
    assert ROTAS_DO_CONTRATO <= presentes, ROTAS_DO_CONTRATO - presentes


def test_operation_ids_unicos_e_legiveis():
    doc = json.loads(gerar())
    ids = [op["operationId"] for ops in doc["paths"].values() for op in ops.values()]
    assert len(ids) == len(set(ids)), ids
    assert "cadastrar" in ids and "perguntar" in ids


def test_rotas_protegidas_pedem_bearer():
    doc = json.loads(gerar())
    publicas = {
        ("get", "/saude"),
        ("post", "/auth/cadastro"),
        ("post", "/auth/sessoes"),
        # Trilha: o conteúdo é o mesmo para todos e nenhum dado pessoal é guardado.
        ("get", "/trilha"),
        ("get", "/trilha/licoes/{licao_id}"),
        ("post", "/trilha/licoes/{licao_id}/porque"),
        # Chamado pela Pluggy, que não tem conta aqui. Só existe com URL pública configurada e não lê o corpo
        # como verdade (ver test_open_finance.py).
        ("post", "/webhooks/pluggy"),
    }
    for caminho, ops in doc["paths"].items():
        for metodo, op in ops.items():
            if (metodo, caminho) not in publicas:
                assert op.get("security"), f"{metodo.upper()} {caminho} sem segurança"


def test_nenhuma_rota_do_contrato_responde_501():
    doc = json.loads(gerar())
    for caminho, ops in doc["paths"].items():
        for metodo, op in ops.items():
            assert "501" not in op["responses"], f"{metodo.upper()} {caminho}"


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [
        ("get", "/dividas"),
        ("get", "/score"),
        ("get", "/previsao"),
        ("get", "/apostas"),
        ("get", "/atipicos"),
        ("get", "/travas"),
        ("get", "/perfil"),
        ("get", "/metas"),
        ("get", "/reserva"),
        ("get", "/suitability"),
        ("get", "/orcamento/piso"),
        ("post", "/dossie"),
    ],
)
def test_motores_exigem_sessao(cliente, metodo, caminho):
    assert cliente.request(metodo.upper(), caminho).status_code == 401


@pytest.mark.parametrize(
    ("metodo", "caminho", "status"),
    [
        # Sem nenhum dado, cada cálculo diz o que falta; as listas vêm vazias.
        ("get", "/dividas", 200),
        ("get", "/metas", 200),
        ("get", "/travas", 200),
        ("get", "/perfil", 200),
        ("get", "/apostas", 200),
        ("get", "/atipicos", 200),
        ("get", "/score", 409),
        ("get", "/previsao?horizonte=60", 409),
        ("get", "/orcamento/piso", 409),
        ("get", "/reserva", 409),
        ("post", "/dossie", 409),
        ("get", "/suitability", 404),
    ],
)
def test_conta_nova_nao_recebe_dado_inventado(autenticado, metodo, caminho, status):
    r = autenticado.request(metodo.upper(), caminho)
    assert r.status_code == status, r.text
    if status >= 400:
        assert r.headers["content-type"] == "application/problem+json"


def test_entradas_invalidas_sao_recusadas(cliente, autenticado):
    assert cliente.get("/transacoes", headers={"Authorization": "Bearer x"}).status_code == 401
    assert autenticado.get("/raio-x?mes=outubro").status_code == 422
    assert autenticado.get("/previsao?horizonte=45").status_code == 422
