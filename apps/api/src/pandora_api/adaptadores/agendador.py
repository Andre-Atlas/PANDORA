"""Tarefas demoradas em segundo plano, uma de cada vez, no próprio processo da API."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class AgendadorEmThread:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pandora-tarefa")

    def agendar(self, tarefa: Callable[[], None]) -> None:
        self._executor.submit(tarefa)

    def encerrar(self) -> None:
        """Não espera: o que ficar pela metade é marcado como interrompido na próxima subida."""
        self._executor.shutdown(wait=False, cancel_futures=True)
