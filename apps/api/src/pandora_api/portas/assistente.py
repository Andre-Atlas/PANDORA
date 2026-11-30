from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from pandora_api.dominio.citacao import Citacao, OrigemCitacao

OrigemResposta = Literal["corpus", "web", "misto"]

__all__ = ["AssistenteElpis", "Citacao", "OrigemCitacao", "OrigemResposta", "RespostaElpis"]


@dataclass(frozen=True)
class RespostaElpis:
    texto: str
    abstencao: bool
    modelo: str
    citacoes: tuple[Citacao, ...] = field(default_factory=tuple)
    crise: bool = False
    # Consulta monitorada: de onde vieram as fontes e o aviso que o RAG pede para mostrar.
    origem_resposta: OrigemResposta = "corpus"
    aviso: str | None = None


class AssistenteElpis(Protocol):
    """Quem responde com fontes. A implementação real chama o serviço do RAG."""

    def responder(self, pergunta: str, contexto: str | None = None) -> RespostaElpis: ...
