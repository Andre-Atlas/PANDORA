"""Log de monitoramento: uma linha JSON por requisição, com um id que segue até o serviço do RAG.

A linha leva método, rota (o molde, como `/dividas/{divida_id}`, nunca o caminho com ids), status e
tempo. Corpo, cabeçalhos e consulta ficam de fora: neles há dados pessoais. O mesmo id volta no
cabeçalho `X-Request-Id` da resposta e vai no pedido ao RAG, que o grava no log dele; assim uma
conversa pode ser seguida da tela até o grafo de agentes.

Erro não tratado vira 500 em `application/problem+json`, com o id no `detail` para achar no log.
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

CABECALHO = "X-Request-Id"
_ID_VALIDO = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_id_atual: contextvars.ContextVar[str | None] = contextvars.ContextVar("pandora_request_id", default=None)

log = logging.getLogger("pandora.monitoramento")


def _configurar_log() -> None:
    """Saída própria em stdout: o uvicorn só configura os loggers dele."""
    if log.handlers:
        return
    saida = logging.StreamHandler(sys.stdout)
    saida.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(saida)
    log.setLevel(logging.INFO)
    log.propagate = False


def id_da_requisicao() -> str | None:
    return _id_atual.get()


def registrar_evento(evento: str, nivel: int = logging.INFO, **campos: object) -> None:
    """Grava um evento em JSON. Só campos sem dado pessoal: tipos, contagens, nomes de agentes, tempos."""
    linha = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), "servico": "api", "evento": evento}
    rid = _id_atual.get()
    if rid:
        linha["id"] = rid
    linha.update(campos)
    log.log(nivel, json.dumps(linha, ensure_ascii=False, default=str))


def repassar_id(pedido: httpx.Request) -> None:
    """Gancho do httpx: leva o id da requisição em curso ao serviço chamado."""
    rid = _id_atual.get()
    if rid and CABECALHO not in pedido.headers:
        pedido.headers[CABECALHO] = rid


def ligar_repasse(cliente: httpx.Client) -> httpx.Client:
    ganchos = cliente.event_hooks
    if repassar_id not in ganchos["request"]:
        ganchos["request"] = [*ganchos["request"], repassar_id]
        cliente.event_hooks = ganchos
    return cliente


def _rota(request: Request) -> str:
    rota = request.scope.get("route")
    return getattr(rota, "path", None) or "(sem rota)"


def registrar_monitoramento(app: FastAPI) -> None:
    _configurar_log()

    @app.middleware("http")
    async def monitorar(request: Request, call_next):
        recebido = request.headers.get(CABECALHO, "")
        rid = recebido if _ID_VALIDO.match(recebido) else uuid.uuid4().hex[:16]
        marca = _id_atual.set(rid)
        inicio = time.perf_counter()
        try:
            try:
                resposta = await call_next(request)
            except Exception as exc:  # o que nenhum tratador pegou: tipo no log, nada do corpo
                registrar_evento("erro_nao_tratado", logging.ERROR, rota=_rota(request), erro=type(exc).__name__)
                resposta = JSONResponse(
                    {
                        "type": "urn:pandora:erro:interno",
                        "title": "Algo deu errado do nosso lado.",
                        "status": 500,
                        "detail": f"Código para o suporte: {rid}",
                    },
                    status_code=500,
                    media_type="application/problem+json",
                )
            ms = round((time.perf_counter() - inicio) * 1000, 1)
            resposta.headers[CABECALHO] = rid
            if request.url.path != "/saude":  # o healthcheck do Docker bate a cada poucos segundos
                nivel = logging.ERROR if resposta.status_code >= 500 else logging.INFO
                registrar_evento(
                    "http",
                    nivel,
                    metodo=request.method,
                    rota=_rota(request),
                    status=resposta.status_code,
                    ms=ms,
                )
            return resposta
        finally:
            _id_atual.reset(marca)
