"""Limite de requisições (#88)."""

import pytest

from pandora_api.adaptadores.http.limite import Limite, MuitasRequisicoes

SENHA_ERRADA = {"email": "carla@exemplo.com", "senha": "senha-errada-1"}


def test_login_repetido_responde_429_com_o_tempo_de_espera(cliente, relogio):
    for _ in range(10):
        assert cliente.post("/auth/sessoes", json=SENHA_ERRADA).status_code == 401
    r = cliente.post("/auth/sessoes", json=SENHA_ERRADA)
    assert r.status_code == 429
    assert r.headers["content-type"] == "application/problem+json"
    assert r.headers["retry-after"] == "60"
    assert r.json()["type"] == "urn:pandora:erro:muitas-requisicoes"

    relogio.avancar(seconds=61)
    assert cliente.post("/auth/sessoes", json=SENHA_ERRADA).status_code == 401


def test_cadastro_e_login_dividem_o_mesmo_limite(cliente):
    for _ in range(10):
        cliente.post("/auth/sessoes", json=SENHA_ERRADA)
    r = cliente.post("/auth/cadastro", json={"email": "novo@exemplo.com", "senha": "senha-forte-1"})
    assert r.status_code == 429


def test_chat_e_porque_da_trilha_dividem_o_limite_do_modelo(autenticado, assistente):
    for _ in range(20):
        assert autenticado.post("/chat", json={"pergunta": "O que é o rotativo?"}).status_code == 200
    assert autenticado.post("/chat", json={"pergunta": "O que é o rotativo?"}).status_code == 429
    r = autenticado.post("/trilha/licoes/rotativo/porque", json={"pergunta_idx": 0, "opcao": 1})
    assert r.status_code == 429
    assert len(assistente.pedidos) == 20 and assistente.chamadas == []  # acima do limite, o modelo nem é consultado


def test_preparar_tem_limite_proprio_e_nao_gasta_o_da_conversa(autenticado, assistente):
    texto = {"pergunta": "O que é o crédito rotativo?"}
    for _ in range(60):
        assert autenticado.post("/chat/preparar", json=texto).status_code == 204
    assert autenticado.post("/chat/preparar", json=texto).status_code == 429
    assert autenticado.post("/chat", json=texto).status_code == 200


def test_cada_endereco_tem_a_sua_conta(relogio):
    limite = Limite(1, relogio)
    limite.registrar("10.0.0.1")
    limite.registrar("10.0.0.2")
    with pytest.raises(MuitasRequisicoes):
        limite.registrar("10.0.0.1")


def test_zero_desliga(relogio):
    limite = Limite(0, relogio)
    for _ in range(100):
        limite.registrar("10.0.0.1")
