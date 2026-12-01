"""Limite de requisições (#88): janela deslizante em memória, por endereço de quem chama.

Vale para uma instância da API. Com mais de uma, o contador precisa ficar num armazenamento compartilhado.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from threading import Lock

from pandora_api.portas.servicos import Relogio

_JANELA = timedelta(minutes=1)
_MAXIMO_DE_CHAVES = 10_000  # acima disto, as chaves sem chamada recente são descartadas


class MuitasRequisicoes(Exception):
    def __init__(self, esperar_s: int) -> None:
        super().__init__(f"Espere {esperar_s} s antes de tentar de novo.")
        self.esperar_s = esperar_s


class Limite:
    """Até `maximo` chamadas por minuto para cada chave. `maximo` 0 desliga o limite."""

    def __init__(self, maximo: int, relogio: Relogio) -> None:
        self.maximo = maximo
        self._relogio = relogio
        self._chamadas: dict[str, deque[datetime]] = {}
        self._trava = Lock()

    def registrar(self, chave: str) -> None:
        if self.maximo <= 0:
            return
        agora = self._relogio.agora()
        corte = agora - _JANELA
        with self._trava:
            if len(self._chamadas) > _MAXIMO_DE_CHAVES:
                self._chamadas = {k: v for k, v in self._chamadas.items() if v and v[-1] > corte}
            fila = self._chamadas.setdefault(chave, deque())
            while fila and fila[0] <= corte:
                fila.popleft()
            if len(fila) >= self.maximo:
                raise MuitasRequisicoes(max(1, ceil((fila[0] + _JANELA - agora).total_seconds())))
            fila.append(agora)


@dataclass(frozen=True)
class Limites:
    auth: Limite  # cadastro e login: contra tentativa de senha em massa
    chat: Limite  # rotas que chamam o modelo de linguagem
    preparo: Limite  # adiantamento enquanto a pessoa digita: não consome o limite da conversa
    convite: Limite  # tentativa de código de convite, por conta: contra adivinhação
