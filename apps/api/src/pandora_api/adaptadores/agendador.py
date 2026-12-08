"""Tarefas demoradas em segundo plano, uma de cada vez, no próprio processo da API."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread

logger = logging.getLogger("pandora.agendador")


class AgendadorEmThread:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pandora-tarefa")

    def agendar(self, tarefa: Callable[[], None]) -> None:
        self._executor.submit(tarefa)

    def encerrar(self) -> None:
        """Não espera: o que ficar pela metade é marcado como interrompido na próxima subida."""
        self._executor.shutdown(wait=False, cancel_futures=True)


class Periodico:
    """Repete uma tarefa curta, numa thread própria, enquanto o processo estiver de pé."""

    def __init__(self, tarefa: Callable[[], object], a_cada_s: float, primeira_em_s: float) -> None:
        self._tarefa = tarefa
        self._a_cada_s = a_cada_s
        self._primeira_em_s = primeira_em_s
        self._parar = Event()
        self._thread = Thread(target=self._rodar, name="pandora-periodico", daemon=True)

    def iniciar(self) -> None:
        self._thread.start()

    def encerrar(self) -> None:
        self._parar.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    def _rodar(self) -> None:
        espera = self._primeira_em_s
        while not self._parar.wait(espera):
            espera = self._a_cada_s
            try:
                self._tarefa()
            except Exception as erro:  # uma rodada com falha não pode acabar com as próximas
                logger.error("tarefa periódica falhou: %s", type(erro).__name__)
