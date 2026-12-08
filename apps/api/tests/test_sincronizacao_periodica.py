"""Sincronização periódica do Open Finance (AND-34)."""

from __future__ import annotations

from datetime import timedelta
from threading import Event

import pytest
from falsos import ITEM, lancamento

from pandora_api.adaptadores.agendador import Periodico
from pandora_api.config import Config
from pandora_api.dominio.open_finance import StatusConexao
from pandora_api.portas.open_finance import SituacaoNoBanco

SEIS_HORAS = timedelta(hours=6)


@pytest.fixture
def conectada(autenticado, banco, agendador, repos):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    banco.lancamentos = [lancamento("mercado", -12345, dia=6)]
    banco.criar_item(str(next(iter(repos[0].dados))))
    autenticado.post("/open-finance/conexoes", json={"item_id": str(ITEM)}).raise_for_status()
    agendador.rodar()
    return autenticado


def _conexao(cliente) -> dict:
    (unica,) = cliente.get("/open-finance/conexoes").json()
    return unica


def _quantas(cliente) -> int:
    return len(cliente.get("/transacoes", params={"por_pagina": 200}).json()["itens"])


def _rodada(conteiner, agendador) -> int:
    enfileiradas = conteiner.open_finance.sincronizar_vencidas(SEIS_HORAS)
    agendador.rodar()
    return enfileiradas


def test_nada_antes_do_intervalo(conectada, conteiner, agendador, banco, relogio):
    relogio.avancar(hours=5, minutes=59)
    assert _rodada(conteiner, agendador) == 0
    assert banco.atualizados == []


def test_lancamento_novo_entra_sozinho_e_repetir_nao_duplica(conectada, conteiner, agendador, banco, relogio):
    banco.lancamentos = [*banco.lancamentos, lancamento("farmacia", -4500, "DROGASIL", dia=7)]
    relogio.avancar(hours=6)
    assert _rodada(conteiner, agendador) == 1
    assert (_quantas(conectada), _conexao(conectada)["transacoes_importadas"]) == (2, 1)
    assert banco.atualizados == [ITEM]

    relogio.avancar(hours=6)
    assert _rodada(conteiner, agendador) == 1
    assert (_quantas(conectada), _conexao(conectada)["transacoes_importadas"]) == (2, 0)


def test_nao_enfileira_duas_vezes_enquanto_a_fila_anda(conectada, conteiner, agendador, relogio):
    relogio.avancar(hours=6)
    assert conteiner.open_finance.sincronizar_vencidas(SEIS_HORAS) == 1
    assert conteiner.open_finance.sincronizar_vencidas(SEIS_HORAS) == 0
    assert len(agendador.tarefas) == 1


def test_banco_que_pede_a_pessoa_para_de_ser_insistido(conectada, conteiner, agendador, banco, relogio):
    banco.precisa_da_pessoa = True
    relogio.avancar(hours=6)
    _rodada(conteiner, agendador)
    assert _conexao(conectada)["status"] == StatusConexao.AGUARDANDO_PESSOA
    relogio.avancar(hours=6)
    assert _rodada(conteiner, agendador) == 0


def test_acesso_recusado_nao_pede_busca_nova(conectada, conteiner, agendador, banco, relogio, repos):
    banco.criar_item(str(next(iter(repos[0].dados))), situacao=SituacaoNoBanco.RECUSADA)
    for _ in range(2):
        relogio.avancar(hours=6)
        _rodada(conteiner, agendador)
    assert banco.atualizados == []
    assert _conexao(conectada)["status"] == StatusConexao.FALHOU


def test_agregador_fora_do_ar_nao_mexe_na_conexao_e_tenta_na_proxima(
    conectada, conteiner, agendador, banco, relogio
):
    antes = _conexao(conectada)
    banco.fora_do_ar = True
    relogio.avancar(hours=6)
    assert _rodada(conteiner, agendador) == 1
    assert _conexao(conectada) == antes
    assert _rodada(conteiner, agendador) == 0, "espera o intervalo antes de tentar de novo"
    banco.fora_do_ar = False
    relogio.avancar(hours=6)
    _rodada(conteiner, agendador)
    assert banco.atualizados == [ITEM]


def test_sem_consentimento_nada_e_buscado(conectada, conteiner, agendador, banco, relogio):
    (consentimento,) = conectada.get("/consentimentos").json()
    conectada.post(f"/consentimentos/{consentimento['id']}/revogacao").raise_for_status()
    antes = _conexao(conectada)
    banco.desde = None
    relogio.avancar(hours=6)
    _rodada(conteiner, agendador)
    assert (banco.atualizados, banco.desde) == ([], None)
    assert _conexao(conectada) == antes


def test_periodico_repete_e_sobrevive_a_falha():
    vezes, terceira = [], Event()

    def tarefa():
        vezes.append(1)
        if len(vezes) == 3:
            terceira.set()
        raise RuntimeError("falha")

    periodico = Periodico(tarefa, a_cada_s=0.01, primeira_em_s=0)
    periodico.iniciar()
    assert terceira.wait(2)
    periodico.encerrar()


@pytest.mark.parametrize(("valor", "esperado"), [("", SEIS_HORAS), ("12", timedelta(hours=12)), ("0", None)])
def test_intervalo_pelo_ambiente(monkeypatch, valor, esperado):
    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://x")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "modelo.pkl")
    monkeypatch.setenv("PANDORA_SINCRONIZACAO_HORAS", valor)
    assert Config.do_ambiente().intervalo_sincronizacao == esperado


@pytest.mark.parametrize("valor", ["-1", "meio"])
def test_intervalo_invalido_impede_a_subida(monkeypatch, valor):
    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://x")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "modelo.pkl")
    monkeypatch.setenv("PANDORA_SINCRONIZACAO_HORAS", valor)
    with pytest.raises(RuntimeError):
        Config.do_ambiente()
