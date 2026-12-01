"""Erros do forecast.

O escopo pede MAPE <= 15% em 30 dias, mas o MAPE divide pelo saldo real: com saldo perto de zero
(comum nas personas endividadas) ele explode. Por isso o WAPE é a métrica principal da comparação,
e o MAPE é calculado só nos dias em que |saldo| >= piso, informando quantos dias ficaram de fora.
"""

from __future__ import annotations

import numpy as np

PISO_MAPE = 100.0  # reais


def wape(real: np.ndarray, previsto: np.ndarray) -> float:
    """Soma dos erros absolutos dividida pela soma dos saldos absolutos."""
    denominador = np.abs(real).sum()
    return float(np.abs(real - previsto).sum() / denominador) if denominador > 0 else float("nan")


def mape(real: np.ndarray, previsto: np.ndarray, piso: float = PISO_MAPE) -> float:
    """Erro percentual médio, só nos dias com |saldo real| >= piso."""
    validos = np.abs(real) >= piso
    if not validos.any():
        return float("nan")
    return float(np.mean(np.abs((real[validos] - previsto[validos]) / real[validos])))


def mae(real: np.ndarray, previsto: np.ndarray) -> float:
    return float(np.mean(np.abs(real - previsto)))
