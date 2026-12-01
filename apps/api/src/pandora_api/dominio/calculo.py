"""O que entrou numa conta, para a pessoa conferir (o selo "Calculado" do front)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entrada:
    nome: str
    valor: str
