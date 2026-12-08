"""Rastreio no MLflow: desligado por padrão, sem importar o MLflow e sem mudar nenhuma resposta."""
from __future__ import annotations

import sys

import pytest

from pandora_rag import rastreio


@pytest.fixture(autouse=True)
def _desligado(monkeypatch):
    monkeypatch.delenv("PANDORA_RASTREAR", raising=False)
    monkeypatch.setitem(rastreio._estado, "iniciado", False)


def test_desligado_por_padrao_nao_importa_mlflow(monkeypatch):
    monkeypatch.delitem(sys.modules, "mlflow", raising=False)
    assert rastreio.iniciar() is False
    assert not rastreio.ativo()
    with rastreio.trecho("recuperacao", "RETRIEVER", pergunta="x") as span:
        span.set_outputs([1])
        span.set_attributes({"a": 1})
    assert "mlflow" not in sys.modules


def test_erro_dentro_do_trecho_chega_a_quem_chamou():
    with pytest.raises(ValueError), rastreio.trecho("llm", "LLM"):
        raise ValueError("falhou")


def test_sem_mlflow_instalado_o_servico_segue(monkeypatch):
    monkeypatch.setenv("PANDORA_RASTREAR", "1")
    monkeypatch.setitem(sys.modules, "mlflow", None)  # import mlflow levanta ImportError
    assert rastreio.iniciar() is False
    assert not rastreio.ativo()


def test_ligado_grava_os_trechos_aninhados(monkeypatch, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    monkeypatch.setenv("PANDORA_RASTREAR", "1")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/mlflow.db")
    assert rastreio.iniciar() is True
    with rastreio.trecho("elpis.responder", "CHAIN", pergunta="O que é mínimo existencial?"):
        with rastreio.trecho("recuperacao", "RETRIEVER") as span:
            span.set_outputs(["decreto-11567#c3"])
        with rastreio.trecho("llm", "LLM"):
            pass
    mlflow.flush_trace_async_logging()
    trace = mlflow.get_trace(mlflow.get_last_active_trace_id())
    nomes = {s.name for s in trace.data.spans}
    assert {"elpis.responder", "recuperacao", "llm"} <= nomes


def test_dados_pessoais_nao_chegam_ao_mlflow(monkeypatch, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    monkeypatch.setenv("PANDORA_RASTREAR", "1")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/mlflow.db")
    assert rastreio.iniciar() is True
    pergunta = "Meu CPF é 111.444.777-35 e meu e-mail é pessoa.inventada@example.com"
    with rastreio.trecho("elpis.grafo", "AGENT", estado={"mensagens": [pergunta]}) as span:
        span.set_outputs({"texto": pergunta})
        span.set_attribute("recebido", pergunta)
    mlflow.flush_trace_async_logging()
    trace = mlflow.get_trace(mlflow.get_last_active_trace_id())
    gravado = trace.to_json()
    assert "111.444.777-35" not in gravado and "pessoa.inventada" not in gravado
    assert "[CPF]" in gravado and "[EMAIL]" in gravado
