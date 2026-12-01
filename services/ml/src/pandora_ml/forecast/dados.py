"""Série diária de saldo por persona, montada a partir da base sintética (#51).

Unidade: uma pessoa. Frequência: diária. Valor: saldo consolidado do caixa no fim do dia, em reais.
Compras no cartão de crédito (`afeta_caixa = False`) não mexem no caixa; entram quando a fatura é paga.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

PASTA_PADRAO = Path(__file__).resolve().parents[3] / "sintetico" / "saida"
UM_DIA = pd.Timedelta(days=1)


@dataclass(frozen=True)
class Base:
    saldo: pd.DataFrame  # índice diário (`data`), uma coluna por persona
    transacoes: pd.DataFrame  # só as colunas usadas na análise exploratória
    mensal: pd.DataFrame  # serie_mensal.csv
    grupos: dict[str, str]  # persona -> treino | validacao | teste | holdout_generalizacao
    corte_teste: pd.Timestamp  # primeiro dia dos meses de teste, que ficam travados

    @property
    def ultimo_dia_de_treino(self) -> pd.Timestamp:
        return self.corte_teste - UM_DIA


def carregar(pasta: Path = PASTA_PADRAO) -> Base:
    """Carrega a base com um comando, como pede o critério da #51."""
    tx = pd.read_csv(
        pasta / "transacoes.csv",
        usecols=["persona_id", "posted_at", "amount", "saldo_pos_transacao", "afeta_caixa"],
    )
    mensal = pd.read_csv(pasta / "serie_mensal.csv")
    split = json.loads((pasta / "split.json").read_text(encoding="utf-8"))
    grupos = {p: g for g, ps in split["personas"].items() for p in ps}
    corte = pd.Timestamp(split["temporal_previsor"]["teste_meses"][0] + "-01")
    tx = _normalizar(tx)
    return Base(saldo=serie_diaria(tx, mensal), transacoes=tx, mensal=mensal, grupos=grupos, corte_teste=corte)


def _normalizar(tx: pd.DataFrame) -> pd.DataFrame:
    afeta = tx["afeta_caixa"].astype(str).str.strip().str.lower() == "true"
    return tx.assign(posted_at=pd.to_datetime(tx["posted_at"]), afeta_caixa=afeta)


def serie_diaria(tx: pd.DataFrame, mensal: pd.DataFrame) -> pd.DataFrame:
    """Saldo de fechamento de cada dia. Dias sem transação repetem o saldo anterior."""
    if tx["posted_at"].dtype == object or tx["afeta_caixa"].dtype != bool:
        tx = _normalizar(tx)
    caixa = tx[tx["afeta_caixa"]]
    caixa = caixa.assign(data=caixa["posted_at"].dt.normalize()).sort_values("posted_at", kind="stable")
    fechamento = caixa.groupby(["data", "persona_id"])["saldo_pos_transacao"].last().unstack("persona_id")

    meses = pd.PeriodIndex(mensal["ano_mes"], freq="M")
    dias = pd.date_range(meses.min().start_time, meses.max().end_time.normalize(), freq="D", name="data")
    fechamento = fechamento.reindex(dias).ffill()

    # Antes da primeira transação do caixa vale o saldo inicial do mês 1.
    inicial = mensal.loc[mensal["mes_idx"] == mensal["mes_idx"].min()].set_index("persona_id")["saldo_inicial"]
    fechamento = fechamento.fillna(inicial)
    fechamento.columns.name = None
    return fechamento.sort_index(axis=1).astype(float)


def tipo_de_renda(mensal: pd.DataFrame, ate: pd.Timestamp, limite_cv: float = 0.10) -> dict[str, str]:
    """`fixa` quando a renda mensal varia pouco (coeficiente de variação <= limite) nos meses de treino."""
    datas = pd.to_datetime(mensal["ano_mes"] + "-01")
    treino = mensal.loc[datas < ate]
    tipos = {}
    for persona, renda in treino.groupby("persona_id")["renda_mes"]:
        media = renda.mean()
        cv = renda.std(ddof=0) / abs(media) if media else np.inf
        tipos[persona] = "fixa" if cv <= limite_cv else "variavel"
    return tipos


def coeficiente_de_variacao_da_renda(mensal: pd.DataFrame, ate: pd.Timestamp) -> pd.Series:
    datas = pd.to_datetime(mensal["ano_mes"] + "-01")
    renda = mensal.loc[datas < ate].groupby("persona_id")["renda_mes"]
    return (renda.std(ddof=0) / renda.mean().abs()).rename("cv_renda")
