"""Log de monitoramento do serviço do RAG: uma linha JSON por requisição e uma por conversa no grafo.

O `X-Request-Id` que a API manda é reaproveitado, então a mesma conversa aparece com o mesmo id no
log da API e aqui. Nada do texto da pessoa, dos anexos ou da resposta entra no log: só rota, status,
tempo, quais agentes rodaram e os sinais da resposta (abstenção, crise, bloqueio CVM, origem).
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

from fastapi import FastAPI, Request

CABECALHO = "X-Request-Id"
_ID_VALIDO = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_id_atual: contextvars.ContextVar[str | None] = contextvars.ContextVar("pandora_rag_request_id", default=None)

log = logging.getLogger("pandora.rag.monitoramento")


def _configurar_log() -> None:
    if log.handlers:
        return
    saida = logging.StreamHandler(sys.stdout)
    saida.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(saida)
    log.setLevel(logging.INFO)
    log.propagate = False


def registrar_evento(evento: str, nivel: int = logging.INFO, **campos: object) -> None:
    linha = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), "servico": "rag", "evento": evento}
    rid = _id_atual.get()
    if rid:
        linha["id"] = rid
    linha.update(campos)
    log.log(nivel, json.dumps(linha, ensure_ascii=False, default=str))


def registrar_monitoramento(app: FastAPI) -> None:
    _configurar_log()

    @app.middleware("http")
    async def monitorar(request: Request, call_next):
        recebido = request.headers.get(CABECALHO, "")
        rid = recebido if _ID_VALIDO.match(recebido) else uuid.uuid4().hex[:16]
        marca = _id_atual.set(rid)
        inicio = time.perf_counter()
        try:
            resposta = await call_next(request)
            resposta.headers[CABECALHO] = rid
            if request.url.path != "/saude":
                rota = getattr(request.scope.get("route"), "path", None) or "(sem rota)"
                registrar_evento(
                    "http",
                    logging.ERROR if resposta.status_code >= 500 else logging.INFO,
                    metodo=request.method,
                    rota=rota,
                    status=resposta.status_code,
                    ms=round((time.perf_counter() - inicio) * 1000, 1),
                )
            return resposta
        finally:
            _id_atual.reset(marca)
