"""Conjunto de ouro: lançamentos reais com a categoria certa, para medir o modelo fora do sintético.

O arquivo fica só na máquina de quem mede e nunca entra no repositório (é extrato de gente de verdade).
Formato: as colunas de entrada do dataset sintético (`description_masked`, `mcc`, `payment_method`,
`amount`, `posted_at`) mais `category`, `is_essential` e, opcional, `origem`: `pessoa` quando a pessoa
corrigiu ou confirmou a categoria. Esse recorte é o mais duro: são os lançamentos que o modelo já errou.

Categorias que o modelo não aprendeu (Pet, que vem das regras da API) ficam de fora da conta e aparecem
em `fora_do_modelo`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, recall_score

from pandora_ml.classificador.config import CATEGORIAS
from pandora_ml.classificador.modelo import Classificador

_ENTRADA = ("description_masked", "mcc", "payment_method", "amount", "posted_at")


def carregar_ouro(caminho: Path) -> pd.DataFrame:
    bruto = pd.read_csv(caminho, dtype={"mcc": str}, keep_default_na=False)
    faltam = {*_ENTRADA, "category", "is_essential"} - set(bruto.columns)
    if faltam:
        raise ValueError(f"colunas ausentes no conjunto de ouro: {sorted(faltam)}")
    if "origem" not in bruto.columns:
        bruto["origem"] = ""
    bruto["is_essential"] = bruto["is_essential"].astype(str).str.lower().isin({"true", "t", "1"})
    return bruto


def _medir(real: pd.DataFrame, categorias: np.ndarray, essenciais: np.ndarray) -> dict:
    if real.empty:
        return {"linhas": 0}
    rotulos = sorted(set(real["category"]))
    return {
        "linhas": len(real),
        "acuracia": round(float(accuracy_score(real["category"], categorias)), 4),
        "f1_macro": round(
            float(f1_score(real["category"], categorias, labels=rotulos, average="macro", zero_division=0)), 4
        ),
        "essencial_certo": round(float(np.mean(real["is_essential"].to_numpy() == essenciais)), 4),
        "recall_essencial": round(float(recall_score(real["is_essential"], essenciais, zero_division=0)), 4),
    }


def avaliar_ouro(modelo: Classificador, caminho: Path) -> dict:
    """Acerto e F1 no conjunto todo e só no que a pessoa corrigiu. Sem nenhuma descrição no relatório."""
    ouro = carregar_ouro(caminho)
    fora = ~ouro["category"].isin(CATEGORIAS)
    dentro = ouro[~fora].reset_index(drop=True)
    previsoes = modelo.classificar(dentro[list(_ENTRADA)].to_dict("records"))
    categorias = np.array([p.categoria for p in previsoes], dtype=object)
    essenciais = np.array([p.essencial for p in previsoes], dtype=bool)
    da_pessoa = (dentro["origem"] == "pessoa").to_numpy()
    pares = pd.Series(list(zip(dentro["category"], categorias, strict=True)))
    erros = pares[dentro["category"].to_numpy() != categorias]
    return {
        "todos": _medir(dentro, categorias, essenciais),
        "corrigidos_pela_pessoa": _medir(dentro[da_pessoa], categorias[da_pessoa], essenciais[da_pessoa]),
        "fora_do_modelo": int(fora.sum()),
        "confusoes_mais_comuns": [
            {"certa": c, "prevista": p, "vezes": int(n)} for (c, p), n in erros.value_counts().head(10).items()
        ],
    }
