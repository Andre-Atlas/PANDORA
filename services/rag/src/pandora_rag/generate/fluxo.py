"""A resposta em andamento, palavra por palavra, para a tela mostrar enquanto o modelo escreve.

Quem quer ouvir (o `/agente/fluxo`) abre `ouvindo(...)`; a geração da resposta com fontes (`answer.responder`)
pergunta `atual()` e, se há ouvinte, pede ao Gateway o modo em fluxo. Nada muda para quem não ouve.

O texto em fluxo é um rascunho: a resposta final (depois do compliance, das seções fixas e da checagem das
citações) chega no fim e substitui o que foi mostrado. Por isso o `Transmissor` nunca deixa passar a marca
de abstenção (`NAO_SUSTENTADO`): ele segura o começo até saber que não é ela.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Protocol


class Ouvinte(Protocol):
    def inicio(self) -> None: ...

    def parte(self, texto: str) -> None: ...


_OUVINTE: ContextVar[Ouvinte | None] = ContextVar("pandora_ouvinte_da_resposta", default=None)


def atual() -> Ouvinte | None:
    return _OUVINTE.get()


@contextmanager
def ouvindo(ouvinte: Ouvinte) -> Iterator[Ouvinte]:
    token = _OUVINTE.set(ouvinte)
    try:
        yield ouvinte
    finally:
        _OUVINTE.reset(token)


class Transmissor:
    """Repassa as partes como eventos `parcial`; uma segunda geração (ex.: depois de consultar a web) manda
    `reinicio` para a tela apagar o rascunho anterior. A marca de abstenção nunca é transmitida."""

    def __init__(self, emitir: Callable[[str, dict[str, Any]], None], marca: str | None = None) -> None:
        if marca is None:
            from pandora_rag.generate.answer import SEM_RESPOSTA

            marca = SEM_RESPOSTA
        self._emitir, self._marca = emitir, marca
        self._geracoes = 0
        self._retido = ""
        self._liberado = False
        self._calado = False
        self.emitiu = False

    def inicio(self) -> None:
        if self._geracoes and self.emitiu:
            self._emitir("reinicio", {})
            self.emitiu = False
        self._geracoes += 1
        self._retido, self._liberado, self._calado = "", False, False

    def parte(self, texto: str) -> None:
        if self._calado or not texto:
            return
        if self._liberado:
            self._mandar(texto)
            return
        self._retido += texto
        inicio = self._retido.lstrip()
        if self._marca in inicio:
            self._calado = True
            return
        if self._marca.startswith(inicio):
            return  # ainda pode virar a marca: segura
        self._liberado = True
        self._mandar(inicio)

    def _mandar(self, texto: str) -> None:
        self.emitiu = True
        self._emitir("parcial", {"texto": texto})
