"""Recall e precisão do detector de apostas (RF04) no dataset sintético, contra os rótulos sem ruído.

Mede dois recortes: só as regras por transação e as regras somadas às contrapartes com rajada noturna
(a soma que a API aplica ao importar o extrato). Prêmios recebidos contam como aposta no rótulo.

Uso: cd services/ml && uv run --frozen python ../../evals/homologacao/apostas.py
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from pandora_ml.apostas.contrapartes import (
    chave_da_contraparte,
    contrapartes_com_rajada_noturna,
    e_premio_recebido,
)
from pandora_ml.apostas.detector import detectar_aposta
from pandora_ml.apostas.operadoras import carregar_operadoras

SAIDA = Path("sintetico/saida")
AQUI = Path(__file__).parent


def main() -> None:
    d = pd.read_csv(SAIDA / "transacoes.csv").merge(
        pd.read_csv(SAIDA / "rotulos_verdadeiros.csv")[["transaction_id", "is_bet_verdadeiro"]], on="transaction_id"
    )
    operadoras = carregar_operadoras()
    d["regras"] = [detectar_aposta(m, x, operadoras)["is_bet"] for m, x in zip(d.mcc, d.description_masked, strict=True)]
    d["ts"] = pd.to_datetime(d.posted_at)
    d["chave"] = d.description_masked.map(chave_da_contraparte)
    d["contraparte"] = False
    for _, g in d.groupby("persona_id"):
        suspeitas = contrapartes_com_rajada_noturna(
            zip(g.ts.dt.to_pydatetime(), (g.amount * 100).round().astype(int), g.description_masked, strict=True)
        )
        premio = pd.Series(
            [e_premio_recebido(int(round(v * 100)), x) for v, x in zip(g.amount, g.description_masked, strict=True)],
            index=g.index,
        )
        d.loc[g.index, "contraparte"] = g.chave.isin(suspeitas) & ((g.amount < 0) | premio)
    d["soma"] = d.regras | d.contraparte
    reais = d.is_bet_verdadeiro

    def medir(coluna: str) -> dict:
        marcadas = d[coluna]
        return {
            "recall": round(float((marcadas & reais).sum() / reais.sum()), 3),
            "precisao": round(float((marcadas & reais).sum() / marcadas.sum()), 3),
            "falsos_positivos": int((marcadas & ~reais).sum()),
        }

    resultado = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "apostas_verdadeiras": int(reais.sum()),
        "regras_por_transacao": medir("regras"),
        "regras_e_contrapartes": medir("soma"),
    }
    (AQUI / "resultado_apostas.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(resultado)


if __name__ == "__main__":
    main()
