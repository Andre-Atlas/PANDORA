"""O que os motores precisam de fora: séries do Banco Central, detectores e o gerador de PDF."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Protocol
from uuid import UUID

from pandora_api.dominio.anomalia import Atipica
from pandora_api.dominio.apostas import IndicioDeAposta
from pandora_api.dominio.divida import Serie
from pandora_api.dominio.dossie import Dossie
from pandora_api.dominio.loja import Empresa
from pandora_api.dominio.transacao import Transacao


class TaxasBCB(Protocol):
    """Séries do SGS. O que não puder ser obtido simplesmente não vem: nada é inventado."""

    def ultimas(self, codigos: Sequence[str]) -> dict[str, Serie]: ...

    def historico(self, codigo: str, quantos: int) -> list[Serie]:
        """Os `quantos` pontos mais recentes já publicados, do mais antigo para o mais novo."""
        ...


class DetectorDeApostas(Protocol):
    versao_modelo: str

    def __call__(self, transacao: Transacao) -> IndicioDeAposta | None: ...


class DetectorDeContrapartes(Protocol):
    versao_modelo: str

    def __call__(self, transacoes: Sequence[Transacao]) -> frozenset[UUID]:
        """Ids dos envios que vão para a mesma contraparte com jeito de casa de aposta (RF04)."""
        ...


class DetectorDeAnomalias(Protocol):
    versao_modelo: str

    def avaliar(self, historico: Sequence[Transacao], novas: frozenset[UUID]) -> list[Atipica]:
        """Pontua as transações `novas` comparando com o restante do histórico da própria pessoa."""
        ...


class GeradorDeDossie(Protocol):
    def gerar(self, dossie: Dossie) -> bytes:
        """PDF."""
        ...


class ConsultaDeLoja(Protocol):
    """Bases públicas. Para fora vão só o CNPJ ou o domínio, e só quando a pessoa pede a conferência."""

    def empresa(self, cnpj: str) -> Empresa | None:
        """None quando o CNPJ não consta. Levanta `ConsultaIndisponivel`."""
        ...

    def registro_do_dominio(self, dominio: str) -> date | None:
        """Quando o domínio foi registrado; None quando a base não informa. Levanta `ConsultaIndisponivel`."""
        ...
