"""Conversões usadas por mais de um grupo de rotas."""

from __future__ import annotations

from collections.abc import Iterable

from pandora_api.adaptadores.http.esquemas import Calculo, EntradaCalculo, TransacaoSaida
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.transacao import Transacao


def calculo(entradas: Iterable[Entrada]) -> Calculo:
    return Calculo(entradas=[EntradaCalculo(nome=e.nome, valor=e.valor) for e in entradas])


def transacao(t: Transacao) -> TransacaoSaida:
    return TransacaoSaida.model_validate(t)
