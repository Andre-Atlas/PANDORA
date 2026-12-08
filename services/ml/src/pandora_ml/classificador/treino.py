"""Treino reprodutível do classificador e do modelo de essencialidade (LightGBM).

Dados: `services/ml/sintetico` (#51). O modelo servido treina nas personas de treino, validação e teste;
as de holdout ficam fora, para medir generalização (`avaliacao.py`).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from pandora_ml.classificador.config import CATEGORIAS, SEMENTE, VERSAO_LIGHTGBM
from pandora_ml.classificador.features import CATEGORICAS, NUMERICAS, aumentar, quadro

ENTRADA = ("description_masked", "mcc", "payment_method", "amount", "posted_at")
ROTULOS = ("category", "is_essential", "persona_id")


@dataclass(frozen=True)
class Dados:
    X: pd.DataFrame
    categoria: np.ndarray
    essencial: np.ndarray
    persona: np.ndarray

    def __len__(self) -> int:
        return len(self.X)

    def fatia(self, indices: np.ndarray) -> Dados:
        return Dados(
            self.X.iloc[indices].reset_index(drop=True),
            self.categoria[indices],
            self.essencial[indices],
            self.persona[indices],
        )

    def das_personas(self, personas: list[str]) -> Dados:
        return self.fatia(np.flatnonzero(np.isin(self.persona, personas)))


def carregar(caminho: Path) -> Dados:
    bruto = pd.read_csv(caminho, dtype={"mcc": str}, keep_default_na=False)
    faltam = set(ENTRADA + ROTULOS) - set(bruto.columns)
    if faltam:
        raise ValueError(f"colunas ausentes no dataset: {sorted(faltam)}")
    desconhecidas = set(bruto["category"]) - set(CATEGORIAS)
    if desconhecidas:
        raise ValueError(f"categorias não reconhecidas: {sorted(desconhecidas)}")
    return Dados(
        quadro(bruto[list(ENTRADA)].to_dict("records")),
        bruto["category"].to_numpy(str),
        bruto["is_essential"].astype(str).str.lower().eq("true").to_numpy(),
        bruto["persona_id"].to_numpy(str),
    )


PARAMETROS_PADRAO = {
    "n_estimators": 250,
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_child_samples": 10,
    "colsample_bytree": 0.5,
    "palavras_max": 3000,
    "letras_max": 5000,
}
"""Os do modelo servido. `pandora-ml ajustar` procura outros com o Optuna."""


def _preprocessamento(extras: list[str], palavras_max: int = 3000, letras_max: int = 5000) -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("palavras", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=palavras_max), "descricao"),
            # Pedaços de palavra reconhecem grafias novas e abreviadas ("SUPERMERC", "FARMA").
            (
                "letras",
                TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=letras_max),
                "descricao",
            ),
            ("categoricas", OneHotEncoder(handle_unknown="ignore"), [*CATEGORICAS, *extras]),
            ("numericas", "passthrough", NUMERICAS),
        ]
    )


def _pipeline(extras: list[str], hiper: dict | None = None, **parametros) -> Pipeline:
    h = {**PARAMETROS_PADRAO, **(hiper or {})}
    modelo = LGBMClassifier(
        n_estimators=h["n_estimators"],
        learning_rate=h["learning_rate"],
        num_leaves=h["num_leaves"],
        min_child_samples=h["min_child_samples"],
        colsample_bytree=h["colsample_bytree"],
        random_state=SEMENTE,
        deterministic=True,
        force_row_wise=True,
        verbosity=-1,
        **parametros,
    )
    preprocessamento = _preprocessamento(extras, h["palavras_max"], h["letras_max"])
    return Pipeline([("preprocessamento", preprocessamento), ("modelo", modelo)])


def treinar(dados: Dados, hiper: dict | None = None) -> dict:
    """Devolve o artefato servido pela API: categoria e essencialidade."""
    X, origem = aumentar(dados.X, SEMENTE)
    categoria = dados.categoria[origem]
    categorias = _pipeline([], hiper, class_weight="balanced").fit(X, categoria)
    # A essencialidade também olha a categoria: é a que a pessoa pode corrigir (RF10).
    essencial = _pipeline(["categoria"], hiper).fit(X.assign(categoria=categoria), dados.essencial[origem])
    return {
        "versao": VERSAO_LIGHTGBM,
        "categorias": categorias,
        "essencial": essencial,
        "linhas_de_treino": len(dados),
    }


def personas_de_treino(caminho_split: Path) -> tuple[list[str], list[str]]:
    """(personas do modelo servido, personas de holdout) segundo `split.json`."""
    grupos = json.loads(caminho_split.read_text(encoding="utf-8"))["personas"]
    return grupos["treino"] + grupos["validacao"] + grupos["teste"], grupos["holdout_generalizacao"]


def treinar_arquivo(caminho_dados: Path, destino: Path) -> dict:
    treino, _ = personas_de_treino(caminho_dados.with_name("split.json"))
    artefato = treinar(carregar(caminho_dados).das_personas(treino))
    artefato["dataset_sha256"] = hashlib.sha256(caminho_dados.read_bytes()).hexdigest()
    destino.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artefato, destino)
    return artefato
