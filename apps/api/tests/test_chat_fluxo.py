"""`POST /chat/fluxo`: o rascunho da Elpis chega enquanto o modelo escreve, e o `final` é a resposta que vale."""

import json

import httpx
import pytest

from pandora_api.adaptadores.rag.http import AssistenteHttp
from pandora_api.dominio.erros import AssistenteIndisponivel, RespostaInvalida
from pandora_api.portas.assistente import PedidoDeConversa


def ler_sse(texto: str) -> list[tuple[str, dict]]:
    saida = []
    for bloco in texto.strip().split("\n\n"):
        linhas = dict(linha.split(": ", 1) for linha in bloco.splitlines())
        saida.append((linhas["event"], json.loads(linhas["data"])))
    return saida


def _em_fluxo(assistente, partes):
    def conversar_em_fluxo(pedido, ao_parcial):
        for p in partes:
            ao_parcial("parcial", p)
        return assistente.conversar(pedido)

    assistente.conversar_em_fluxo = conversar_em_fluxo


def test_rascunho_e_resposta_final(autenticado, assistente):
    _em_fluxo(assistente, ["O plano dura ", "até cinco anos [1]."])
    r = autenticado.post("/chat/fluxo", json={"pergunta": "Quanto tempo dura o plano?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    eventos = ler_sse(r.text)
    assert [e for e, _ in eventos] == ["parcial", "parcial", "final"]
    assert "".join(d["texto"] for e, d in eventos if e == "parcial") == "O plano dura até cinco anos [1]."
    final = eventos[-1][1]
    assert final["texto"] == "O plano dura até cinco anos [1]." and final["citacoes"][0]["norma"]
    assert final == autenticado.post("/chat", json={"pergunta": "Quanto tempo dura o plano?"}).json()


def test_assistente_sem_fluxo_manda_so_o_final(autenticado, assistente):
    eventos = ler_sse(autenticado.post("/chat/fluxo", json={"pergunta": "Quanto tempo dura o plano?"}).text)
    assert [e for e, _ in eventos] == ["final"]


def test_crise_nao_passa_pelo_modelo_nem_tem_rascunho(autenticado, assistente):
    _em_fluxo(assistente, ["não deveria aparecer"])
    eventos = ler_sse(autenticado.post("/chat/fluxo", json={"pergunta": "não aguento mais, quero morrer"}).text)
    assert [e for e, _ in eventos] == ["final"] and eventos[0][1]["crise"] is True
    assert assistente.pedidos == []


def test_falha_depois_de_comecar_vira_evento_de_erro(autenticado, assistente):
    assistente.indisponivel = True
    eventos = ler_sse(autenticado.post("/chat/fluxo", json={"pergunta": "Quanto tempo dura o plano?"}).text)
    titulo = "A Elpis não está disponível agora."
    assert eventos == [("erro", {"type": "urn:pandora:erro:elpis-indisponivel", "title": titulo, "status": 503})]


def test_fluxo_pede_login(cliente):
    assert cliente.post("/chat/fluxo", json={"pergunta": "oi"}).status_code == 401


# --- adaptador: lê o SSE do RAG ----------------------------------------------

FINAL = {
    "texto": "O plano dura até cinco anos [1].",
    "abstencao": False,
    "citacoes": [],
    "modelo": "qwen2.5:7b",
    "latencia_s": 2.0,
    "crise": False,
    "bloqueio_cvm": False,
    "agentes": ["educador"],
}


def _sse(*eventos) -> bytes:
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in eventos).encode()


def _rag(responder) -> AssistenteHttp:
    cliente = httpx.Client(base_url="http://rag", transport=httpx.MockTransport(responder))
    return AssistenteHttp("http://rag", cliente=cliente)


def test_adaptador_repassa_parciais_e_le_o_final():
    vistos = []
    corpo = _sse(("parcial", {"texto": "O plano "}), ("reinicio", {}), ("parcial", {"texto": "dura"}), ("final", FINAL))
    rag = _rag(lambda pedido: vistos.append(pedido.url.path) or httpx.Response(200, content=corpo))
    recebidos = []
    r = rag.conversar_em_fluxo(PedidoDeConversa("plano?"), lambda e, t: recebidos.append((e, t)))
    assert vistos == ["/agente/fluxo"]
    assert recebidos == [("parcial", "O plano "), ("reinicio", ""), ("parcial", "dura")]
    assert r.texto == FINAL["texto"] and r.agentes == ("educador",)


def test_adaptador_cai_para_o_agente_quando_o_rag_nao_tem_fluxo():
    def responder(pedido):
        if pedido.url.path == "/agente/fluxo":
            return httpx.Response(404, json={"detail": "Not Found"})
        return httpx.Response(200, json=FINAL)

    assert _rag(responder).conversar_em_fluxo(PedidoDeConversa("plano?"), lambda *_: None).texto == FINAL["texto"]


@pytest.mark.parametrize(
    ("corpo", "erro"),
    [
        (_sse(("parcial", {"texto": "x"})), AssistenteIndisponivel),  # terminou sem final
        (_sse(("erro", {"status": 502, "detail": "falha"})), AssistenteIndisponivel),
        (b"event: final\ndata: {quebrado\n\n", AssistenteIndisponivel),
    ],
)
def test_adaptador_trata_fluxo_estranho_como_indisponivel(corpo, erro):
    with pytest.raises(erro):
        _rag(lambda _: httpx.Response(200, content=corpo)).conversar_em_fluxo(PedidoDeConversa("oi"), lambda *_: None)


def test_adaptador_anexo_que_o_rag_nao_abre_vira_aviso():
    from pandora_api.dominio.conversa import identificar_anexo

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    corpo = _sse(("erro", {"status": 422, "detail": "anexo"}))
    with pytest.raises(RespostaInvalida):
        _rag(lambda _: httpx.Response(200, content=corpo)).conversar_em_fluxo(
            PedidoDeConversa(anexo=identificar_anexo("p.png", png)), lambda *_: None
        )
