"""Forecast (#60): série diária, baselines, métricas e trava do teste no backtesting."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pandora_ml.forecast import backtest
from pandora_ml.forecast.baselines import PREVISORES, ingenuo, sazonal_30, sazonal_mensal
from pandora_ml.forecast.dados import PASTA_PADRAO, Base, carregar
from pandora_ml.forecast.metricas import mape, wape


def _serie(valores, inicio="2025-11-01") -> pd.Series:
    return pd.Series(np.asarray(valores, dtype=float), index=pd.date_range(inicio, periods=len(valores), freq="D"))


def _base_artificial(dias=365, corte="2026-08-01") -> Base:
    """Duas personas com ciclo mensal; depois do corte o saldo vira NaN, então qualquer vazamento aparece."""
    indice = pd.date_range("2025-11-01", periods=dias, freq="D", name="data")
    ciclo = 1000 - 30 * (indice.day.to_numpy() % 30)
    saldo = pd.DataFrame({"ana": ciclo + 500.0, "bia": ciclo - 2000.0}, index=indice)
    corte_ts = pd.Timestamp(corte)
    saldo.loc[saldo.index >= corte_ts] = np.nan
    meses = pd.period_range("2025-11", "2026-10", freq="M").astype(str)
    mensal = pd.DataFrame(
        [{"persona_id": p, "ano_mes": m, "renda_mes": r} for p, r in [("ana", 3000), ("bia", 3000)] for m in meses]
    )
    return Base(saldo=saldo, transacoes=pd.DataFrame(), mensal=mensal, grupos={"ana": "treino", "bia": "validacao"},
                corte_teste=corte_ts)


# --- base real --------------------------------------------------------------------------------

dados_presentes = pytest.mark.skipif(not (PASTA_PADRAO / "transacoes.csv").exists(), reason="base sintética ausente")


@dados_presentes
def test_serie_diaria_bate_com_o_saldo_final_de_cada_mes():
    base = carregar()
    assert base.saldo.shape == (365, 10)
    assert not base.saldo.isna().any().any()
    for linha in base.mensal.itertuples():
        fim_do_mes = pd.Period(linha.ano_mes, freq="M").end_time.normalize()
        assert base.saldo.at[fim_do_mes, linha.persona_id] == pytest.approx(linha.saldo_final, abs=0.01)


@dados_presentes
def test_corte_do_teste_vem_do_split():
    base = carregar()
    assert base.corte_teste == pd.Timestamp("2026-08-01")
    assert base.ultimo_dia_de_treino == pd.Timestamp("2026-07-31")


# --- baselines --------------------------------------------------------------------------------


def test_ingenuo_repete_o_ultimo_saldo():
    assert ingenuo(_serie([1, 2, 3]), 4).tolist() == [3, 3, 3, 3]


def test_sazonal_30_acerta_serie_periodica():
    padrao = np.arange(30) * 10.0
    serie = _serie(np.tile(padrao, 4))
    assert np.allclose(sazonal_30(serie, 45), np.tile(padrao, 2)[:45])


def test_sazonal_mensal_segue_o_dia_do_mes_e_a_deriva():
    # Saldo = 10 x dia do mês + 100 por mês: ciclo de calendário com deriva constante.
    indice = pd.date_range("2025-11-01", "2026-03-31", freq="D")
    mes = (indice.year - 2025) * 12 + indice.month
    serie = pd.Series(10.0 * indice.day + 100.0 * mes, index=indice)
    historico = serie.loc[:"2026-02-15"]
    previsto = pd.Series(sazonal_mensal(historico, 40), index=pd.date_range("2026-02-16", periods=40, freq="D"))
    # Nos dias que existem nos dois meses (até 28), a previsão é exata.
    comparaveis = previsto.index.day <= 28
    assert np.allclose(previsto[comparaveis], serie.loc[previsto.index][comparaveis])


def test_ets_acerta_aproximadamente_serie_periodica():
    pytest.importorskip("statsmodels")
    padrao = 500 + 200 * np.sin(np.arange(30) / 30 * 2 * np.pi)
    serie = _serie(np.tile(padrao, 5))
    previsto = PREVISORES["ets"](serie, 30)
    assert wape(padrao, previsto) < 0.05


@pytest.mark.parametrize("nome", ["ingenuo", "sazonal_30", "sazonal_mensal"])
def test_previsores_devolvem_um_valor_por_dia(nome):
    serie = _serie(np.random.default_rng(0).normal(0, 100, 120))
    assert PREVISORES[nome](serie, 90).shape == (90,)


# --- métricas ---------------------------------------------------------------------------------


def test_wape_e_mape_com_piso():
    real = np.array([1000.0, -1000.0, 10.0])
    previsto = np.array([900.0, -1100.0, 60.0])
    assert wape(real, previsto) == pytest.approx(250 / 2010)
    assert mape(real, previsto, piso=100) == pytest.approx(0.10)  # o dia com saldo 10 fica de fora
    assert np.isnan(mape(np.array([5.0]), np.array([1.0]), piso=100))


# --- backtesting e vazamento ------------------------------------------------------------------


def test_origens_respeitam_o_limite_e_o_historico_minimo():
    indice = pd.date_range("2025-11-01", "2026-07-31", freq="D")
    limite = pd.Timestamp("2026-07-31")
    for horizonte in (30, 60, 90):
        lista = backtest.origens(indice, horizonte, limite, passo=7, treino_min=90)
        assert lista, horizonte
        assert lista[-1] + pd.Timedelta(days=horizonte) == limite
        assert lista[0] >= indice[0] + pd.Timedelta(days=89)
        assert all((b - a).days == 7 for a, b in zip(lista, lista[1:], strict=False))


def test_modo_de_desenvolvimento_nunca_toca_os_meses_de_teste():
    # Depois do corte o saldo é NaN: se algum previsor ou alvo encostar no teste, aparece NaN.
    resultados = backtest.executar(_base_artificial(), modelos=["ingenuo", "sazonal_30", "sazonal_mensal"])
    assert not resultados.empty
    assert np.isfinite(resultados[["soma_erro_abs", "soma_real_abs"]].to_numpy()).all()
    ultimo_alvo = pd.to_datetime(resultados["origem"]) + pd.to_timedelta(resultados["horizonte"], unit="D")
    assert ultimo_alvo.max() <= pd.Timestamp("2026-07-31")


def test_modo_final_comeca_no_ultimo_dia_de_treino():
    base = _base_artificial()
    base.saldo.loc[:] = base.saldo.ffill()  # no modo final o teste existe
    resultados = backtest.executar(base, modelos=["ingenuo"], horizontes=(30,), final=True)
    assert pd.to_datetime(resultados["origem"]).min() >= pd.Timestamp("2026-07-31")


def test_resumo_aponta_o_melhor_baseline_por_horizonte():
    resultados = backtest.executar(_base_artificial(), modelos=["ingenuo", "sazonal_30"], horizontes=(30,))
    resumo = backtest.resumir(resultados, {"final": False})
    assert resumo["melhor_baseline_por_horizonte_wape"] == {30: "sazonal_30"}
    assert backtest.tabela_markdown(
        resultados, {"final": False, "passo": 7, "treino_min": 90, "limite": "2026-07-31", "piso_mape": 100}
    ).startswith("# Forecast")
