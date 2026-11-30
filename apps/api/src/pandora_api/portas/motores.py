"""O que os motores precisam de fora: séries do Banco Central, detectores e o gerador de PDF."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from pandora_api.dominio.anomalia import Atipica
from pandora_api.dominio.apostas import IndicioDeAposta
from pandora_api.dominio.divida import Serie
from pandora_api.dominio.dossie import Dossie
from pandora_api.dominio.transacao import Transacao


class TaxasBCB(Protocol):
    """Séries do SGS. O que não puder ser obtido simplesmente não vem: nada é inventado."""

    def ultimas(self, codigos: Sequence[str]) -> dict[str, Serie]: ...

    def historico(self, codigo: str, quantos: int) -> list[Serie]:
        """Os `quantos` pontos mais recentes já publicados, do mais antigo para o mais novo."""
        ...


class DetectorDeApostas(Protocol):
    def __call__(self, transacao: Transacao) -> IndicioDeAposta | None: ...


class DetectorDeAnomalias(Protocol):
    def avaliar(self, historico: Sequence[Transacao], novas: frozenset[UUID]) -> list[Atipica]:
        """Pontua as transações `novas` comparando com o restante do histórico da própria pessoa."""
        ...


class GeradorDeDossie(Protocol):
    def gerar(self, dossie: Dossie) -> bytes:
        """PDF."""
        ...
