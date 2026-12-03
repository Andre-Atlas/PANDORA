from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OrigemCitacao = Literal["corpus", "web"]


@dataclass(frozen=True)
class Citacao:
    """Fonte oficial que sustenta uma afirmação. Mesmo formato da `Citacao` do RAG."""

    n: int
    norma: str
    artigo: str | None
    link: str
    trecho: str
    pagina: int | None = None
    ressalva: str | None = None
    # "web": página oficial consultada na hora (consulta monitorada), ainda sem curadoria.
    origem: OrigemCitacao = "corpus"
    consultado_em: str | None = None
    data_coleta: str | None = None
