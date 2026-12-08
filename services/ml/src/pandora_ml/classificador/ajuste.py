"""Busca de hiperparâmetros com o Optuna (gratuito e local), acompanhada no Optuna Dashboard.

O objetivo é o F1 macro de consumo nas personas de validação: o modelo treina só nas de treino. O holdout
fica de fora da busca, para continuar sendo uma medida honesta. As frases fora do gerador e, quando houver,
o conjunto de ouro real aparecem em cada tentativa só para acompanhar: otimizar neles seria decorar.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score

from pandora_ml.classificador.avaliacao import frases_fora_do_gerador
from pandora_ml.classificador.config import CATEGORIAS_CONSUMO
from pandora_ml.classificador.modelo import Classificador
from pandora_ml.classificador.treino import PARAMETROS_PADRAO, carregar, treinar


def _personas(caminho_dados: Path) -> tuple[list[str], list[str]]:
    grupos = json.loads(caminho_dados.with_name("split.json").read_text(encoding="utf-8"))["personas"]
    return grupos["treino"], grupos["validacao"]


def _sugerir(tentativa) -> dict:
    return {
        "n_estimators": tentativa.suggest_int("n_estimators", 100, 600, step=50),
        "learning_rate": tentativa.suggest_float("learning_rate", 0.02, 0.2, log=True),
        "num_leaves": tentativa.suggest_int("num_leaves", 15, 127, log=True),
        "min_child_samples": tentativa.suggest_int("min_child_samples", 5, 50, log=True),
        "colsample_bytree": tentativa.suggest_float("colsample_bytree", 0.3, 1.0),
        "palavras_max": tentativa.suggest_int("palavras_max", 1000, 8000, step=500),
        "letras_max": tentativa.suggest_int("letras_max", 2000, 15000, step=1000),
    }


def ajustar(caminho_dados: Path, tentativas: int, armazenamento: str, estudo: str, ouro: Path | None = None):
    import optuna

    dados = carregar(caminho_dados)
    treino, validacao = _personas(caminho_dados)
    de_treino, de_validacao = dados.das_personas(treino), dados.das_personas(validacao)
    consumo = [c for c in CATEGORIAS_CONSUMO if c in set(de_validacao.categoria)]

    def objetivo(tentativa) -> float:
        hiper = _sugerir(tentativa)
        modelo = Classificador(treinar(de_treino, hiper))
        previsto = [p.categoria for p in modelo.classificar_quadro(de_validacao.X)]
        f1 = float(np.mean(f1_score(de_validacao.categoria, previsto, labels=consumo, average=None, zero_division=0)))
        tentativa.set_user_attr("frases_fora_do_gerador", frases_fora_do_gerador(modelo)["acuracia"])
        if ouro is not None:
            from pandora_ml.classificador.ouro import avaliar_ouro

            tentativa.set_user_attr("ouro_acuracia", avaliar_ouro(modelo, ouro)["todos"]["acuracia"])
        return f1

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    busca = optuna.create_study(
        study_name=estudo,
        storage=armazenamento,
        direction="maximize",
        load_if_exists=True,
        sampler=optuna.samplers.TPESampler(seed=42),
    )
    if not busca.trials:
        busca.enqueue_trial(PARAMETROS_PADRAO)  # a primeira tentativa é o modelo de hoje, para comparar
    busca.optimize(objetivo, n_trials=tentativas)
    return busca
