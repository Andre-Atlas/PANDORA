"""Rastreio local da Elpis no MLflow: cada resposta vira um trace com recuperação, rerank, LLM e seções fixas.

Desligado por padrão e na CI. Liga com `PANDORA_RASTREAR=1` e precisa do extra `train` (MLflow) e de um
servidor local (`mlflow-rag` no `.claude/launch.json`, porta 5001). Nada sai da máquina: o servidor grava em
`services/rag/data/mlflow`, fora do git. CPF, CNPJ, e-mail, telefone, cartão e chave Pix são mascarados antes de
gravar, mas os traces ainda guardam a pergunta e os trechos, então nunca os publique.

Desligado, `trecho()` devolve um objeto que ignora tudo, sem importar o MLflow.
"""
from __future__ import annotations

import logging
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from pandora_rag.generate.pii import mascarar

logger = logging.getLogger("pandora.rastreio")

URI_PADRAO = "http://127.0.0.1:5001"
EXPERIMENTO_PADRAO = "elpis"

_trava = threading.Lock()
_estado: dict[str, bool] = {"iniciado": False}


def pedido() -> bool:
    return os.environ.get("PANDORA_RASTREAR") == "1"


def ativo() -> bool:
    return _estado["iniciado"]


_OMITIDO = "[omitido: não deu para mascarar]"


def _sem_dados_pessoais(valor: Any) -> Any:
    if isinstance(valor, str):
        return mascarar(valor)[0]
    if isinstance(valor, dict):
        return {_sem_dados_pessoais(k): _sem_dados_pessoais(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sem_dados_pessoais(v) for v in valor]
    return valor


def _mascarar_span(span: Any) -> None:
    """Roda em todo span, inclusive os do autolog, antes de ele ir para o MLflow. O estado do grafo leva a
    mensagem como a pessoa digitou. Se a máscara falhar, o conteúdo é omitido, nunca gravado como veio."""
    for ler, gravar in (("inputs", span.set_inputs), ("outputs", span.set_outputs)):
        try:
            if (valor := getattr(span, ler)) is not None:
                gravar(_sem_dados_pessoais(valor))
        except Exception:  # noqa: BLE001
            gravar(_OMITIDO)
    for chave, valor in list(span.attributes.items()):
        if chave.startswith("mlflow."):  # ids, tipo e as entradas e saídas já tratadas acima
            continue
        try:
            span.set_attribute(chave, _sem_dados_pessoais(valor))
        except Exception:  # noqa: BLE001
            span.set_attribute(chave, _OMITIDO)


def iniciar() -> bool:
    """Liga o autolog do LangChain/LangGraph e o destino dos traces. Sem `PANDORA_RASTREAR=1`, não faz nada."""
    if not pedido():
        return False
    with _trava:
        if _estado["iniciado"]:
            return True
        try:
            import mlflow
        except ImportError:
            logger.warning("PANDORA_RASTREAR=1, mas o MLflow não está instalado: rode `uv sync --extra train`")
            return False
        try:
            mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", URI_PADRAO))
            mlflow.set_experiment(os.environ.get("PANDORA_RASTREIO_EXPERIMENTO", EXPERIMENTO_PADRAO))
            mlflow.tracing.configure(span_processors=[_mascarar_span])
            mlflow.langchain.autolog(log_traces=True, silent=True)
        except Exception as exc:  # noqa: BLE001 - sem servidor o serviço segue respondendo, só sem traces
            logger.warning("rastreio não ligou: %s: %s", type(exc).__name__, exc)
            return False
        _estado["iniciado"] = True
        return True


class _Nulo:
    """Trecho que não grava nada: o código instrumentado não precisa saber se o rastreio está ligado."""

    def set_inputs(self, _: Any) -> None:
        pass

    def set_outputs(self, _: Any) -> None:
        pass

    def set_attribute(self, _: str, __: Any) -> None:
        pass

    def set_attributes(self, _: dict) -> None:
        pass


_NULO = _Nulo()


@contextmanager
def trecho(nome: str, tipo: str = "UNKNOWN", **entradas: Any) -> Iterator[Any]:
    """Um span do MLflow com `nome` e tipo (RETRIEVER, RERANKER, LLM, CHAIN...). Dentro de outro, vira filho dele;
    fora de qualquer um, abre um trace novo. Falha no MLflow nunca chega a quem responde."""
    if not _estado["iniciado"]:
        yield _NULO
        return
    import mlflow

    try:
        gerenciador = mlflow.start_span(name=nome, span_type=tipo)
        span = gerenciador.__enter__()
    except Exception as exc:  # noqa: BLE001 - o rastreio nunca derruba a resposta
        logger.debug("span %s não abriu: %s", nome, exc)
        yield _NULO
        return
    try:
        if entradas:
            span.set_inputs(entradas)
        yield span
    except BaseException as exc:
        gerenciador.__exit__(type(exc), exc, exc.__traceback__)
        raise
    else:
        gerenciador.__exit__(None, None, None)
