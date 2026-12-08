"""Registro opcional de treinos e avaliações no MLflow, local e gratuito.

Sem `--mlflow` na linha de comando nada é registrado, e o MLflow nem precisa estar instalado
(extra `rastreio`). Os runs guardam parâmetros, métricas e o relatório em JSON. Dados de pessoas reais
nunca viram artefato: do conjunto de ouro entram só as métricas.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

EXPERIMENTO_CLASSIFICADOR = "classificador"


def achatar(relatorio: Mapping, prefixo: str = "") -> dict[str, float]:
    """Os números de um relatório aninhado, com a chave no caminho: `holdout.com_mcc.f1_macro_consumo`."""
    metricas: dict[str, float] = {}
    for chave, valor in relatorio.items():
        nome = f"{prefixo}.{chave}" if prefixo else str(chave)
        if isinstance(valor, bool):
            metricas[nome] = float(valor)
        elif isinstance(valor, int | float):
            metricas[nome] = float(valor)
        elif isinstance(valor, Mapping):
            metricas.update(achatar(valor, nome))
    return metricas


class _Run:
    def __init__(self, mlflow) -> None:
        self._mlflow = mlflow

    def parametros(self, valores: Mapping[str, object]) -> None:
        self._mlflow.log_params({k: str(v)[:500] for k, v in valores.items()})

    def metricas(self, relatorio: Mapping, prefixo: str = "") -> None:
        self._mlflow.log_metrics(achatar(relatorio, prefixo))

    def relatorio(self, relatorio: Mapping, nome: str = "relatorio.json") -> None:
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / nome
            caminho.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
            self._mlflow.log_artifact(str(caminho))

    def arquivo(self, caminho: Path) -> None:
        self._mlflow.log_artifact(str(caminho))


@contextmanager
def run(uri: str | None, nome: str, experimento: str = EXPERIMENTO_CLASSIFICADOR) -> Iterator[_Run | None]:
    """Abre um run no MLflow em `uri` (ex.: http://127.0.0.1:5050). Com `uri` vazio, devolve None."""
    if not uri:
        yield None
        return
    try:
        import mlflow
    except ImportError as exc:  # pragma: no cover - depende do extra
        raise SystemExit("--mlflow precisa do extra: uv sync --extra rastreio") from exc
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(experimento)
    with mlflow.start_run(run_name=nome):
        yield _Run(mlflow)
