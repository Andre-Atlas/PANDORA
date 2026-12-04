"""Regras aplicadas depois do classificador, com descrições do extrato do Nubank (bateria com extrato real)."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from pandora_api.aplicacao.importacao import _transacao
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, TransacaoLida
from pandora_api.portas.ingestao import Classificacao


def _lida(descricao: str, valor_centavos: int, forma: FormaPagamento = FormaPagamento.OUTRA) -> TransacaoLida:
    return TransacaoLida(
        conta_id="principal",
        data_hora=datetime(2026, 10, 6, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=valor_centavos,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
    )


@pytest.mark.parametrize(
    "descricao",
    [
        "Pagamento de boleto efetuado - PLANO VIVA F D CONT DEFINIDA",
        "Pagamento de boleto efetuado - Previdência Privada PGBL",
        "DEB AUT VGBL SEGURADORA",
    ],
)
def test_previdencia_privada_e_aplicacao_e_nao_conta_no_essencial(descricao):
    modelo = Classificacao(Categoria.UTILIDADES, 0.95, "lightgbm-teste", essencial=True)
    t = _transacao(uuid4(), _lida(descricao, -11289, FormaPagamento.BOLETO), modelo)
    assert (t.categoria, t.essencial) == (Categoria.INVESTIMENTO, False)


def test_resgate_de_previdencia_continua_fora_da_renda():
    modelo = Classificacao(Categoria.RENDA, 0.9, "lightgbm-teste", essencial=False)
    t = _transacao(uuid4(), _lida("RESGATE PREVIDENCIA PGBL", 50000), modelo)
    assert t.categoria == Categoria.TRANSFERENCIA


def test_conta_de_luz_continua_utilidade_essencial():
    modelo = Classificacao(Categoria.UTILIDADES, 0.95, "lightgbm-teste", essencial=True)
    t = _transacao(uuid4(), _lida("Pagamento de boleto efetuado - NEOENERGIA", -18000, FormaPagamento.BOLETO), modelo)
    assert (t.categoria, t.essencial) == (Categoria.UTILIDADES, True)


def test_valor_adicionado_do_pix_no_credito_e_transferencia_sem_essencial():
    modelo = Classificacao(Categoria.SAUDE, 0.9, "lightgbm-teste", essencial=True)
    descricao = "Valor adicionado na conta por cartão de crédito - Valor adicionado para Pix no Crédito"
    t = _transacao(uuid4(), _lida(descricao, 3000, FormaPagamento.PIX), modelo)
    assert (t.categoria, t.essencial) == (Categoria.TRANSFERENCIA, False)
