"""Gate de CI para os detectores de apostas (RF04) e anomalias (RF11).

Roda sem LightGBM / libomp.dylib para bloquear regressões na CI e localmente.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from pandora_ml._versao import versao_componente
from pandora_ml.anomalias import LIMIAR, VERSAO_MODELO, Lancamento, avaliar
from pandora_ml.apostas.contrapartes import (
    chave_da_contraparte,
    contrapartes_com_rajada_noturna,
    depositos_fracionados,
    e_premio_recebido,
)
from pandora_ml.apostas.detector import detectar_aposta
from pandora_ml.apostas.operadoras import carregar_operadoras
from pandora_ml.apostas.versao import VERSAO_DETECTOR, versao_detector

SAIDA = Path(__file__).resolve().parents[1] / "sintetico" / "saida"

META_RECALL_APOSTAS = 0.95
META_PRECISAO_APOSTAS = 0.90
META_RECALL_ANOMALIAS = 0.80
TETO_FPR_ANOMALIAS = 0.05
PERSONAS_RECORTE_FRAUDE = frozenset({"antonio_67", "mariana_28"})


def test_versoes_dos_detectores_sao_deterministicas(tmp_path):
    assert re.fullmatch(r"apostas-.+-[0-9a-f]{8}", VERSAO_DETECTOR)
    assert re.fullmatch(r"anomalias-.+-[0-9a-f]{8}", VERSAO_MODELO)

    versao_detector.cache_clear()
    assert versao_detector() == VERSAO_DETECTOR
    versao_detector.cache_clear()
    assert versao_detector() == VERSAO_DETECTOR

    ausente = tmp_path / "nao_existe.py"
    assert re.fullmatch(r"teste-.+-[0-9a-f]{8}", versao_componente("teste", (ausente,)))
    assert versao_componente("teste", (ausente,)) == versao_componente("teste", (ausente,))


def test_gate_recall_e_precisao_do_detector_de_apostas():
    d = pd.read_csv(SAIDA / "transacoes.csv").merge(
        pd.read_csv(SAIDA / "rotulos_verdadeiros.csv")[["transaction_id", "is_bet_verdadeiro"]],
        on="transaction_id",
    )
    operadoras = carregar_operadoras()
    regras = pd.Series(
        [detectar_aposta(m, x, operadoras)["is_bet"] for m, x in zip(d.mcc, d.description_masked, strict=True)],
        index=d.index,
    )
    ts = pd.to_datetime(d.posted_at)
    chave = d.description_masked.map(chave_da_contraparte)
    contraparte = pd.Series(False, index=d.index)
    for _, g in d.groupby("persona_id"):
        suspeitas = contrapartes_com_rajada_noturna(
            zip(
                ts.loc[g.index].dt.to_pydatetime(),
                (g.amount * 100).round().astype(int),
                g.description_masked,
                strict=True,
            )
        )
        premio = pd.Series(
            [e_premio_recebido(int(round(v * 100)), x) for v, x in zip(g.amount, g.description_masked, strict=True)],
            index=g.index,
        )
        contraparte.loc[g.index] = chave.loc[g.index].isin(suspeitas) & ((g.amount < 0) | premio)
        # O produto também marca depósito fracionado: o gate mede o conjunto que a pessoa vê.
        momentos = list(ts.loc[g.index].dt.to_pydatetime())
        com_hora = [i for i, m in enumerate(momentos) if (m.hour, m.minute, m.second) != (0, 0, 0)]
        lancamentos = [
            (momentos[i], int(round(g.amount.iloc[i] * 100)), g.description_masked.iloc[i]) for i in com_hora
        ]
        for posicao in depositos_fracionados(lancamentos):
            contraparte.loc[g.index[com_hora[posicao]]] = True

    marcadas = regras | contraparte
    reais = d.is_bet_verdadeiro
    assert int(reais.sum()) > 0
    assert int(marcadas.sum()) > 0
    verdadeiros_positivos = int((marcadas & reais).sum())
    recall = verdadeiros_positivos / int(reais.sum())
    precisao = verdadeiros_positivos / int(marcadas.sum())

    assert recall >= META_RECALL_APOSTAS, f"recall={recall:.4f} < {META_RECALL_APOSTAS}"
    assert precisao >= META_PRECISAO_APOSTAS, f"precisao={precisao:.4f} < {META_PRECISAO_APOSTAS}"


def test_gate_recall_e_fpr_do_detector_de_anomalias():
    d = pd.read_csv(SAIDA / "transacoes.csv").merge(
        pd.read_csv(SAIDA / "rotulos_verdadeiros.csv")[["transaction_id", "is_fraud_verdadeiro"]],
        on="transaction_id",
    )

    tp_recorte = 0
    fn_recorte = 0
    fp_recorte = 0
    tn_recorte = 0
    fp_global = 0
    tn_global = 0

    for pid, g in d.groupby("persona_id"):
        g = g.sort_values("posted_at")
        saidas = g[g.amount < 0]
        if len(saidas) < 50:
            continue
        corte = int(len(saidas) * 0.6)
        alvos_df = saidas.iloc[corte:]
        novas = frozenset(alvos_df.transaction_id.astype(str))
        lancamentos = [
            Lancamento(
                id=str(r.transaction_id),
                momento=pd.Timestamp(r.posted_at).to_pydatetime().replace(tzinfo=None),
                valor_centavos=int(round(r.amount * 100)),
                forma_pagamento=str(r.payment_method),
                descricao=str(r.description_masked),
                renda=(r.category == "RENDA" and r.amount > 0),
                aposta=(r.category == "APOSTAS_BETS"),  # a API passa a categoria detectada; a aposta tem alerta próprio
            )
            for r in g.itertuples()
        ]
        resultados = {r.id: r for r in avaliar(lancamentos, novas)}
        for row in alvos_df.itertuples():
            tid = str(row.transaction_id)
            if tid not in resultados:
                continue
            resultado = resultados[tid]
            assert resultado.versao_modelo == VERSAO_MODELO
            atipica = resultado.pontuacao >= LIMIAR
            if not row.is_fraud_verdadeiro:
                tn_global += 1
                if atipica:
                    fp_global += 1
            if pid in PERSONAS_RECORTE_FRAUDE:
                if row.is_fraud_verdadeiro:
                    if atipica:
                        tp_recorte += 1
                    else:
                        fn_recorte += 1
                else:
                    tn_recorte += 1
                    if atipica:
                        fp_recorte += 1

    assert tp_recorte + fn_recorte > 0
    assert tn_recorte > 0
    assert tn_global > 0

    recall_recorte = tp_recorte / (tp_recorte + fn_recorte)
    fpr_recorte = fp_recorte / tn_recorte
    fpr_global = fp_global / tn_global

    assert recall_recorte >= META_RECALL_ANOMALIAS, (
        f"recall_recorte={recall_recorte:.4f} ({tp_recorte}/{tp_recorte + fn_recorte}) < {META_RECALL_ANOMALIAS}"
    )
    assert fpr_recorte <= TETO_FPR_ANOMALIAS, (
        f"fpr_recorte={fpr_recorte:.4f} ({fp_recorte}/{tn_recorte}) > {TETO_FPR_ANOMALIAS}"
    )
    assert fpr_global <= TETO_FPR_ANOMALIAS, (
        f"fpr_global={fpr_global:.4f} ({fp_global}/{tn_global}) > {TETO_FPR_ANOMALIAS}"
    )
