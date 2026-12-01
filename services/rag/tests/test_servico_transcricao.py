"""`POST /transcrever`: só a fala vira texto, sem modelo de linguagem e sem guardar o áudio."""

from __future__ import annotations

import base64

from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso

from pandora_rag.servico.app import criar_app

AUDIO = base64.b64encode(b"RIFF----WAVEfmt ").decode()


def _cliente(transcrever=None):
    return TestClient(criar_app(lambda: RetrieverFalso(), lambda: GatewayFalso(), "x", None, transcrever=transcrever))


def test_devolve_o_que_foi_dito():
    recebidos = []

    def ouvir(dados: bytes) -> str:
        recebidos.append(dados)
        return "hoje o dia foi pesado"

    with _cliente(ouvir) as c:
        r = c.post("/transcrever", json={"conteudo_base64": AUDIO})

    assert r.status_code == 200 and r.json() == {"texto": "hoje o dia foi pesado"}
    assert recebidos == [base64.b64decode(AUDIO)]


def test_audio_ilegivel_vira_422_sem_ecoar_o_conteudo():
    def quebra(_: bytes) -> str:
        raise ValueError("Arquivo de áudio não contém faixa de áudio legível.")

    with _cliente(quebra) as c:
        ilegivel = c.post("/transcrever", json={"conteudo_base64": AUDIO})
        torto = c.post("/transcrever", json={"conteudo_base64": "isto não é base64"})

    assert ilegivel.status_code == 422 and AUDIO not in ilegivel.text
    assert torto.status_code == 422


def test_sem_transcritor_configurado():
    with _cliente() as c:
        assert c.post("/transcrever", json={"conteudo_base64": AUDIO}).status_code == 501
