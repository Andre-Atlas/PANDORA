

def test_manda_o_token_do_rag_quando_configurado():
    import httpx

    from pandora_api.adaptadores.rag.http import AssistenteHttp

    vistos = []

    def tratar(req: httpx.Request) -> httpx.Response:
        vistos.append(req.headers.get("authorization"))
        return httpx.Response(200, json={"resposta": "x", "citacoes": [], "avisos": []})

    com = AssistenteHttp("http://rag", token="segredo")
    com._cliente._transport = httpx.MockTransport(tratar)  # type: ignore[attr-defined]
    try:
        com.responder("oi")
    except Exception:
        pass
    sem = AssistenteHttp("http://rag")
    sem._cliente._transport = httpx.MockTransport(tratar)  # type: ignore[attr-defined]
    try:
        sem.responder("oi")
    except Exception:
        pass
    assert vistos == ["Bearer segredo", None]
