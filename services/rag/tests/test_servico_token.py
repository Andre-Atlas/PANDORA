"""O RAG fora da rede local só atende quem traz o token combinado com a API."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pandora_rag.servico.app import _exigir_token


def _app():
    app = FastAPI()

    @app.get("/saude")
    def saude():
        return {"ok": True}

    @app.post("/responder")
    def responder():
        return {"ok": True}

    _exigir_token(app)
    return TestClient(app)


def test_sem_token_configurado_nada_muda(monkeypatch):
    monkeypatch.delenv("PANDORA_RAG_TOKEN", raising=False)
    assert _app().post("/responder").status_code == 200


def test_com_token_pedido_sem_ele_ou_errado_e_recusado(monkeypatch):
    monkeypatch.setenv("PANDORA_RAG_TOKEN", "segredo")
    c = _app()
    assert c.post("/responder").status_code == 401
    assert c.post("/responder", headers={"Authorization": "Bearer outro"}).status_code == 401
    assert c.post("/responder", headers={"Authorization": "Bearer segredo"}).status_code == 200


def test_saude_continua_aberta_para_conferir_se_o_rag_esta_de_pe(monkeypatch):
    monkeypatch.setenv("PANDORA_RAG_TOKEN", "segredo")
    assert _app().get("/saude").status_code == 200
