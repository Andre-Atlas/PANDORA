"""Log de monitoramento: uma linha JSON por requisição, id de correlação e 500 tratado."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.monitoramento import CABECALHO, ligar_repasse, log
from pandora_api.adaptadores.rag.http import AssistenteHttp


@pytest.fixture
def linhas(caplog: pytest.LogCaptureFixture):
    log.propagate = True  # deixa o caplog ver; em produção a saída é só stdout
    caplog.set_level(logging.INFO, logger=log.name)
    yield lambda: [json.loads(r.getMessage()) for r in caplog.records if r.name == log.name]
    log.propagate = False


def test_cada_requisicao_gera_uma_linha_com_rota_molde_status_e_tempo(autenticado: TestClient, linhas) -> None:
    r = autenticado.delete("/dividas/00000000-0000-4000-8000-000000000000")
    assert r.status_code == 404
    rid = r.headers[CABECALHO]
    assert len(rid) >= 8

    linha = [x for x in linhas() if x["evento"] == "http"][-1]
    assert linha["id"] == rid
    assert linha["metodo"] == "DELETE"
    assert linha["rota"] == "/dividas/{divida_id}"  # o molde: o id da dívida não vai para o log
    assert linha["status"] == 404
    assert linha["ms"] >= 0
    assert "carla" not in json.dumps(linhas())  # e-mail do cadastro fica fora


def test_id_recebido_e_reaproveitado_e_id_estranho_e_trocado(cliente: TestClient) -> None:
    assert cliente.get("/saude", headers={CABECALHO: "teste-abc-123"}).headers[CABECALHO] == "teste-abc-123"
    trocado = cliente.get("/saude", headers={CABECALHO: "<script>"}).headers[CABECALHO]
    assert trocado != "<script>" and trocado.isalnum()


def test_healthcheck_nao_enche_o_log(cliente: TestClient, linhas) -> None:
    cliente.get("/saude")
    assert not [x for x in linhas() if x.get("rota") == "/saude"]


def test_erro_nao_tratado_vira_problem_json_com_o_id(conteiner, linhas) -> None:
    app = criar_app(conteiner)

    @app.get("/explode")
    def explode() -> None:
        raise RuntimeError("dado sensível que não pode vazar")

    r = TestClient(app, raise_server_exceptions=False).get("/explode")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/problem+json")
    rid = r.headers[CABECALHO]
    assert rid in r.json()["detail"]
    eventos = {x["evento"]: x for x in linhas()}
    assert eventos["erro_nao_tratado"]["erro"] == "RuntimeError"
    assert eventos["http"]["status"] == 500
    assert "sensível" not in json.dumps(linhas())


def test_id_segue_no_pedido_ao_rag(conteiner) -> None:
    recebidos: list[str | None] = []

    def rag(pedido: httpx.Request) -> httpx.Response:
        recebidos.append(pedido.headers.get(CABECALHO))
        return httpx.Response(503)

    assistente = AssistenteHttp("http://rag", httpx.Client(base_url="http://rag", transport=httpx.MockTransport(rag)))
    app = criar_app(conteiner)

    @app.get("/pergunta-ao-rag")
    def pergunta() -> dict:
        try:
            assistente.responder("o que é o rotativo?")
        except Exception:
            pass
        return {}

    TestClient(app).get("/pergunta-ao-rag", headers={CABECALHO: "conversa-0001"})
    assert recebidos == ["conversa-0001"]


def test_ligar_repasse_nao_duplica_o_gancho() -> None:
    cliente = ligar_repasse(ligar_repasse(httpx.Client()))
    assert len(cliente.event_hooks["request"]) == 1
