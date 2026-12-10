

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


def test_com_proxy_o_trafego_vai_pelo_proxy():
    """Em hospedagem sem rede privada, o RAG do PC é alcançado por um proxy SOCKS5 (Tailscale em userspace)."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    import pytest

    from pandora_api.adaptadores.rag.http import AssistenteHttp
    from pandora_api.dominio.erros import AssistenteIndisponivel

    class Direto(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = json.dumps({"texto": "x", "citacoes": [], "avisos": [], "abstencao": False}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Direto)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{servidor.server_port}"
    try:
        # Proxy inexistente: se o pedido fosse direto, o servidor responderia 200.
        with pytest.raises(AssistenteIndisponivel):
            AssistenteHttp(url, proxy="socks5h://127.0.0.1:1").responder("oi")
    finally:
        servidor.shutdown()
