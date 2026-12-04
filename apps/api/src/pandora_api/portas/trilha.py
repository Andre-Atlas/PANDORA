from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pandora_api.dominio.trilha import CicloDeTrilha, Etapa, Licao, Tema
from pandora_api.portas.repositorios import ApagaDadosDoUsuario


class RepositorioTrilha(Protocol):
    def etapas(self) -> list[Etapa]: ...


class RepositorioCiclosDeTrilha(ApagaDadosDoUsuario, Protocol):
    """Só acrescenta: um ciclo novo nunca apaga nem reescreve os anteriores."""

    def acrescentar(self, ciclo: CicloDeTrilha) -> None: ...

    def do_usuario(self, usuario_id: UUID) -> list[CicloDeTrilha]:
        """Do mais antigo para o mais novo."""
        ...


class GeradorDeLicoes(Protocol):
    """Quem escreve uma lição nova com fontes (o RAG). Recebe só o tema, nada sobre a pessoa."""

    def gerar(self, tema: Tema, licao_id: str) -> Licao | None:
        """`None` quando as fontes não bastam para uma lição com perguntas válidas."""
        ...
