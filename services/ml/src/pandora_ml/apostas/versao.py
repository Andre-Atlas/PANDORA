"""Versão determinística do detector de apostas (regras + base oficial SPA/MF)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pandora_ml._versao import versao_componente

_PASTA = Path(__file__).resolve().parent
_ARQUIVOS = (
    _PASTA / "detector.py",
    _PASTA / "contrapartes.py",
    _PASTA / "operadoras.py",
    _PASTA / "dados" / "operadoras_spa.csv",
    _PASTA / "dados" / "apelidos_intermediadores.json",
)


@lru_cache(maxsize=1)
def versao_detector() -> str:
    """Devolve uma versão determinística ligada às regras e à lista de operadoras."""
    return versao_componente("apostas", _ARQUIVOS)


VERSAO_DETECTOR = versao_detector()
