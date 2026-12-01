"""Baselines que qualquer modelo do forecast precisa superar (#60).

Todo previsor recebe só o histórico até a origem (inclusive) e devolve `horizonte` valores,
um por dia seguinte. Quem garante que o histórico não tem futuro é o backtesting.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd

Previsor = Callable[[pd.Series, int], np.ndarray]
UM_MES = pd.DateOffset(months=1)
PERIODO = 30


def ingenuo(historico: pd.Series, horizonte: int) -> np.ndarray:
    """O saldo de hoje se repete."""
    return np.full(horizonte, float(historico.iloc[-1]))


def sazonal_30(historico: pd.Series, horizonte: int, periodo: int = PERIODO) -> np.ndarray:
    """Sazonal ingênuo clássico: o saldo de daqui a h dias é o de h dias atrás no ciclo de 30 dias."""
    valores = historico.to_numpy(dtype=float)
    if len(valores) < periodo:
        return ingenuo(historico, horizonte)
    estendido = list(valores)
    for _ in range(horizonte):
        estendido.append(estendido[-periodo])
    return np.array(estendido[len(valores):])


def sazonal_mensal(historico: pd.Series, horizonte: int) -> np.ndarray:
    """Repete o desenho do último mês de calendário, somando a variação líquida desse mês.

    Para a data d: saldo(d) = saldo(d - 1 mês) + [saldo(origem) - saldo(origem - 1 mês)].
    Alinha pelo dia do mês, então o salário do dia 5 continua caindo no dia 5.
    """
    origem = historico.index[-1]
    if origem - UM_MES < historico.index[0]:
        return ingenuo(historico, horizonte)
    deriva = float(historico.iloc[-1] - historico.loc[origem - UM_MES])
    previsto: dict[pd.Timestamp, float] = {}
    for data in pd.date_range(origem + pd.Timedelta(days=1), periods=horizonte, freq="D"):
        referencia = data - UM_MES
        base = historico.loc[referencia] if referencia <= origem else previsto[referencia]
        previsto[data] = float(base) + deriva
    return np.array(list(previsto.values()))


def ets(historico: pd.Series, horizonte: int, periodo: int = PERIODO) -> np.ndarray:
    """ETS aditivo com tendência amortecida e sazonalidade de 30 dias (statsmodels).

    Tudo aditivo porque o saldo pode ser negativo. Se o ajuste falhar, cai no ingênuo.
    """
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    y = historico.to_numpy(dtype=float)
    sazonal = "add" if len(y) >= 2 * periodo else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            ajuste = ExponentialSmoothing(
                y,
                trend="add",
                damped_trend=True,
                seasonal=sazonal,
                seasonal_periods=periodo if sazonal else None,
                initialization_method="estimated",
            ).fit()
            previsto = np.asarray(ajuste.forecast(horizonte), dtype=float)
        except (ValueError, np.linalg.LinAlgError):
            return ingenuo(historico, horizonte)
    if not np.all(np.isfinite(previsto)):
        return ingenuo(historico, horizonte)
    return previsto


PREVISORES: dict[str, Previsor] = {
    "ingenuo": ingenuo,
    "sazonal_30": sazonal_30,
    "sazonal_mensal": sazonal_mensal,
    "ets": ets,
}
