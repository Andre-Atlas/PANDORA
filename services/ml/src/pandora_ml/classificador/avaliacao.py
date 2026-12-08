"""Avaliação do classificador contra as metas do escopo (F1 macro ≥ 0,85 e recall essencial ≥ 0,90).

Três recortes, do mais otimista ao mais duro:
1. validação cruzada estratificada de 5 partes (o método de `docs/escopo/06`);
2. personas de holdout, nunca vistas no treino, com e sem MCC;
3. frases escritas à mão, fora do vocabulário do gerador, sem MCC.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold

from pandora_ml.classificador.config import CATEGORIAS_CONSUMO, SEMENTE
from pandora_ml.classificador.features import SEM_MCC
from pandora_ml.classificador.frases import FRASES
from pandora_ml.classificador.modelo import SENSIVEIS, Classificador
from pandora_ml.classificador.treino import Dados, carregar, personas_de_treino, treinar

META_F1_CONSUMO = 0.85
META_RECALL_ESSENCIAL = 0.90


def _prever(modelo: Classificador, X) -> tuple[np.ndarray, np.ndarray]:
    previsoes = modelo.classificar_quadro(X)
    return np.array([p.categoria for p in previsoes]), np.array([p.essencial for p in previsoes])


def _medir(real: Dados, categorias: np.ndarray, essenciais: np.ndarray) -> dict:
    consumo = [c for c in CATEGORIAS_CONSUMO if c in set(real.categoria)]
    por_classe = f1_score(real.categoria, categorias, labels=consumo, average=None, zero_division=0)
    return {
        "linhas": len(real),
        "f1_macro_consumo": round(float(np.mean(por_classe)), 4),
        "f1_por_categoria": {c: round(float(v), 4) for c, v in zip(consumo, por_classe, strict=True)},
        "f1_macro_todas": round(float(f1_score(real.categoria, categorias, average="macro", zero_division=0)), 4),
        "recall_essencial": round(float(recall_score(real.essencial, essenciais, zero_division=0)), 4),
        "sensiveis": {c: _precisao_e_recall(real.categoria == c, categorias == c) for c in sorted(SENSIVEIS)},
    }


def _precisao_e_recall(real: np.ndarray, previsto: np.ndarray) -> dict:
    return {
        "linhas": int(real.sum()),
        "precisao": round(float(precision_score(real, previsto, zero_division=0)), 4),
        "recall": round(float(recall_score(real, previsto, zero_division=0)), 4),
    }


def validacao_cruzada(dados: Dados) -> dict:
    categorias = np.empty(len(dados), dtype=object)
    essenciais = np.zeros(len(dados), dtype=bool)
    partes = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEMENTE)
    for treino, teste in partes.split(dados.X, dados.categoria):
        modelo = Classificador(treinar(dados.fatia(treino)))
        categorias[teste], essenciais[teste] = _prever(modelo, dados.fatia(teste).X)
    return _medir(dados, categorias.astype(str), essenciais)


def holdout(dados: Dados, treino: list[str], fora: list[str]) -> dict:
    modelo = Classificador(treinar(dados.das_personas(treino)))
    real = dados.das_personas(fora)
    sem_mcc = real.X.assign(mcc=SEM_MCC)
    return {
        "personas": fora,
        "com_mcc": _medir(real, *_prever(modelo, real.X)),
        "sem_mcc": _medir(real, *_prever(modelo, sem_mcc)),
    }


def frases_fora_do_gerador(modelo: Classificador) -> dict:
    transacoes = [
        {"description_masked": d, "mcc": None, "amount": v, "payment_method": p, "posted_at": "2026-10-15T14:00:00"}
        for d, v, p, _ in FRASES
    ]
    real = [categoria for *_, categoria in FRASES]
    previsto = [p.categoria for p in modelo.classificar(transacoes)]
    return {
        "linhas": len(FRASES),
        "acuracia": round(float(np.mean([r == p for r, p in zip(real, previsto, strict=True)])), 4),
        "erros": [
            {"descricao": f[0], "esperada": r, "prevista": p}
            for f, r, p in zip(FRASES, real, previsto, strict=True)
            if r != p
        ],
    }


def avaliar(caminho_dados: Path, ouro: Path | None = None, rapido: bool = False) -> dict:
    """`ouro`: conjunto real, local (`ouro.py`). `rapido`: pula a validação cruzada, a parte lenta."""
    dados = carregar(caminho_dados)
    treino, fora = personas_de_treino(caminho_dados.with_name("split.json"))
    cruzada = None if rapido else validacao_cruzada(dados)
    generalizacao = holdout(dados, treino, fora)
    servido = Classificador(treinar(dados.das_personas(treino)))
    frases = frases_fora_do_gerador(servido)
    relatorio = {
        "metas": {"f1_macro_consumo": META_F1_CONSUMO, "recall_essencial": META_RECALL_ESSENCIAL},
        "validacao_cruzada_5": cruzada,
        "holdout_personas": generalizacao,
        "frases_fora_do_gerador": frases,
        "atinge_metas_na_validacao_cruzada": cruzada is not None
        and cruzada["f1_macro_consumo"] >= META_F1_CONSUMO
        and cruzada["recall_essencial"] >= META_RECALL_ESSENCIAL,
    }
    if cruzada is None:
        del relatorio["validacao_cruzada_5"]
    if ouro is not None:
        from pandora_ml.classificador.ouro import avaliar_ouro

        relatorio["ouro"] = avaliar_ouro(servido, ouro)
    return relatorio
