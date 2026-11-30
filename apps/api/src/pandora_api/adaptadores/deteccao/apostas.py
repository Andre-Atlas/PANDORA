"""Detector de apostas (RF04): MCC 7995 e a lista de operadoras da SPA/MF, de `services/ml`."""

from __future__ import annotations

from pandora_ml.apostas.detector import detectar_aposta
from pandora_ml.apostas.operadoras import carregar_operadoras

from pandora_api.dominio.apostas import IndicioDeAposta
from pandora_api.dominio.transacao import Categoria, Transacao

_NUNCA_APOSTA = frozenset({Categoria.RENDA})
"""Salário e outras rendas não viram aposta por coincidência de nome."""


class DetectorSpa:
    def __init__(self, operadoras: list[dict] | None = None) -> None:
        self._operadoras = operadoras if operadoras is not None else carregar_operadoras()

    def __call__(self, transacao: Transacao) -> IndicioDeAposta | None:
        if transacao.categoria in _NUNCA_APOSTA:
            return None
        resultado = detectar_aposta(transacao.mcc, transacao.descricao_mascarada, self._operadoras)
        if not resultado["is_bet"]:
            return None
        evidencias = resultado["evidencias"]
        operadora = next((e["valor"] for e in evidencias if e["tipo"] == "operadora"), None)
        return IndicioDeAposta(operadora, evidencias[0]["motivo"])
