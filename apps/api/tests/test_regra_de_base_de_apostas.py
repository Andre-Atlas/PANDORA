"""Aposta marcada só pela regra de base do classificador (que casava pedaço de nome) precisa do detector."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from pandora_api.dominio.apostas import e_aposta
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, OrigemCategoria, Transacao


def _marcada(descricao: str, versao: str, mcc: str | None = None, origem=OrigemCategoria.MODELO) -> Transacao:
    return Transacao(
        uuid4(), "conta", datetime(2026, 5, 29, 20, 53, tzinfo=FUSO_DA_PESSOA), -8490, FormaPagamento.CARTAO_CREDITO,
        descricao, mcc, Categoria.APOSTAS_BETS, origem, 0.9, versao, False,
    )


def test_marca_antiga_da_regra_de_base_sem_indicio_do_detector_nao_e_aposta(detector_apostas):
    assert e_aposta(_marcada("Sessenta Minutos Beta", "regras-baseline-0.1.0", "7991"), detector_apostas) is None


def test_marca_da_regra_de_base_com_indicio_do_detector_continua_aposta(detector_apostas):
    assert e_aposta(_marcada("PIX ENVIADO BETANO", "regras-baseline-0.1.0"), detector_apostas) is not None


def test_marca_do_modelo_treinado_e_a_da_pessoa_continuam_valendo(detector_apostas):
    assert e_aposta(_marcada("LOJA SEM NOME CONHECIDO", "lightgbm-1"), detector_apostas) is not None
    pessoa = _marcada("Sessenta Minutos Beta", "regras-baseline-0.1.0", origem=OrigemCategoria.PESSOA)
    assert e_aposta(pessoa, detector_apostas) is not None
