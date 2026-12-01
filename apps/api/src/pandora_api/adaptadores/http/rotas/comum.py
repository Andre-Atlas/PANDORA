"""Conversões usadas por mais de um grupo de rotas."""

from __future__ import annotations

from collections.abc import Iterable

from pandora_api.adaptadores.http.esquemas import (
    Calculo,
    ClasseSimulada,
    EntradaCalculo,
    SimulacaoSaida,
    TransacaoSaida,
)
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.reserva import SimulacaoDeReserva
from pandora_api.dominio.transacao import Transacao


def calculo(entradas: Iterable[Entrada]) -> Calculo:
    return Calculo(entradas=[EntradaCalculo(nome=e.nome, valor=e.valor) for e in entradas])


def transacao(t: Transacao) -> TransacaoSaida:
    return TransacaoSaida.model_validate(t)


def simulacao(s: SimulacaoDeReserva) -> SimulacaoSaida:
    return SimulacaoSaida(
        meses=s.meses,
        aportado_centavos=s.aportado_centavos,
        classes=[ClasseSimulada.model_validate(x) for x in s.classes],
        inflacao_anual_percentual=s.inflacao_anual_percentual,
        avisos=list(s.avisos),
        calculo=calculo(s.entradas),
    )
