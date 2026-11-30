"""O LightGBM precisa do OpenMP do sistema. Num Mac sem ele, os testes do modelo são pulados:
rodam na CI e na imagem Docker da API."""

from __future__ import annotations

import pytest


def _lightgbm_disponivel() -> bool:
    try:
        import lightgbm  # noqa: F401
    except OSError:
        return False
    return True


def pytest_collection_modifyitems(config, items):
    if _lightgbm_disponivel():
        return
    pular = pytest.mark.skip(reason="LightGBM sem OpenMP nesta máquina (rode na imagem Docker da API)")
    for item in items:
        if "modelo" in item.keywords:
            item.add_marker(pular)
