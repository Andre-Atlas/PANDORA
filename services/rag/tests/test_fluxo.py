"""Resposta em fluxo: rascunho palavra por palavra, sem deixar escapar a marca de abstenção, e o `final` completo."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.generate import fluxo
from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, SEM_RESPOSTA
from pandora_rag.generate.gateway import Completude, Gateway
from pandora_rag.servico.app import criar_app


def eventos_de(emitidos):
    return [(e, d.get("texto")) for e, d in emitidos]


def test_transmissor_repassa_as_partes():
    emitidos = []
    t = fluxo.Transmissor(lambda e, d: emitidos.append((e, d)))
    t.inicio()
    for p in ["O prazo", " é de", " cinco anos [1]."]:
        t.parte(p)
    assert eventos_de(emitidos) == [("parcial", "O prazo"), ("parcial", " é de"), ("parcial", " cinco anos [1].")]


@pytest.mark.parametrize("partes", [[SEM_RESPOSTA], ["NAO_", "SUST", "ENTADO"], [" NA", "O_SUSTENTADO", " (sem fonte)"]])
def test_transmissor_nunca_mostra_a_marca_de_abstencao(partes):
    emitidos = []
    t = fluxo.Transmissor(lambda e, d: emitidos.append((e, d)))
    t.inicio()
    for p in partes:
        t.parte(p)
    assert emitidos == []


def test_transmissor_libera_o_que_comeca_parecido_mas_nao_e_a_marca():
    emitidos = []
    t = fluxo.Transmissor(lambda e, d: emitidos.append((e, d)))
    t.inicio()
    t.parte("NA")
    assert emitidos == []
    t.parte("DA impede")
    assert eventos_de(emitidos) == [("parcial", "NADA impede")]


def test_segunda_geracao_manda_apagar_o_rascunho():
    emitidos = []
    t = fluxo.Transmissor(lambda e, d: emitidos.append((e, d)))
    t.inicio()
    t.parte("Primeira versão")
    t.inicio()
    t.parte("Segunda")
    assert [e for e, _ in emitidos] == ["parcial", "reinicio", "parcial"]


class _RespostaEmFluxo:
    def __init__(self, linhas):
        self.linhas = linhas

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        return self

    def iter_lines(self):
        yield from self.linhas


def test_gateway_em_fluxo_entrega_cada_pedaco_e_soma_o_texto(monkeypatch):
    linhas = [json.dumps({"message": {"content": p}, "done": False}) for p in ["O ", "prazo ", "[1]."]]
    linhas.append(json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 50, "eval_count": 3}))
    pedidos = []

    def stream(metodo, url, json, timeout):
        pedidos.append(json)
        return _RespostaEmFluxo(linhas)

    monkeypatch.setattr(httpx, "stream", stream)
    gw = Gateway(config={"modelos": {"m": {"provedor": "ollama", "id": "qwen2.5:14b"}}})
    partes = []
    c = gw.gerar("m", "sis", "usr", ao_parte=partes.append)
    assert partes == ["O ", "prazo ", "[1]."]
    assert (c.texto, c.tokens_in, c.tokens_out) == ("O prazo [1].", 50, 3)
    assert pedidos[0]["stream"] is True and pedidos[0]["keep_alive"] == "2h"


class GatewayEmFluxo(GatewayFalso):
    def __init__(self, partes):
        super().__init__("".join(partes))
        self.partes = partes

    def gerar(self, chave, sistema, usuario, max_tokens=1024, json_modo=False, ao_parte=None):
        self.usuarios.append(usuario)
        for p in self.partes:
            if ao_parte:
                ao_parte(p)
        return Completude(self.texto, "qwen-falso", 1, 1, 0.0, 0.1, {})


class RetrieverDeTeste(RetrieverFalso):
    embedder = None


def ler_sse(texto: str) -> list[tuple[str, dict]]:
    saida = []
    for bloco in texto.strip().split("\n\n"):
        linhas = dict(l.split(": ", 1) for l in bloco.splitlines())
        saida.append((linhas["event"], json.loads(linhas["data"])))
    return saida


def conversar_em_fluxo(gw, mensagem):
    with TestClient(criar_app(lambda: RetrieverDeTeste(), lambda: gw, "qwen25-14b", 0.02)) as c:
        esperar_pronto(c)
        r = c.post("/agente/fluxo", json={"mensagem": mensagem})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        return ler_sse(r.text)


def test_agente_em_fluxo_manda_o_rascunho_e_depois_a_resposta_final():
    eventos = conversar_em_fluxo(GatewayEmFluxo(["O prazo é ", "de cinco anos [1]."]), "Qual é o prazo do plano de repactuação?")
    assert [e for e, _ in eventos] == ["parcial", "parcial", "final"]
    assert "".join(d["texto"] for e, d in eventos if e == "parcial") == "O prazo é de cinco anos [1]."
    final = eventos[-1][1]
    assert final["texto"] == "O prazo é de cinco anos [1]." and [x["n"] for x in final["citacoes"]] == [1]


def test_agente_em_fluxo_com_abstencao_so_manda_o_final():
    eventos = conversar_em_fluxo(GatewayEmFluxo([SEM_RESPOSTA]), "Qual é o prazo do plano de repactuação?")
    assert [e for e, _ in eventos] == ["final"]
    assert eventos[0][1]["abstencao"] is True and eventos[0][1]["texto"] == MENSAGEM_ABSTENCAO


def test_agente_em_fluxo_avisa_erro_depois_de_comecar():
    class Quebrado(GatewayFalso):
        def gerar(self, *a, **k):
            raise RuntimeError("caiu")

    eventos = conversar_em_fluxo(Quebrado(), "Qual é o prazo do plano de repactuação?")
    assert eventos == [("erro", {"status": 502, "detail": "falha ao responder: RuntimeError"})]
