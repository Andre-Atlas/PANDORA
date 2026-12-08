"""CNAE do comerciante e pseudônimo da contraparte do Pix (AND-33)."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest
from falsos import ClassificadorFalso

from pandora_api.adaptadores.persistencia.memoria import TransacoesEmMemoria
from pandora_api.adaptadores.seguranca.pseudonimo import PseudonimoHmac
from pandora_api.aplicacao.importacao import Importador
from pandora_api.aplicacao.raio_x import Transacoes
from pandora_api.dominio.cnae import mcc_do_cnae
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, OrigemCategoria, TransacaoLida

ANA, BIA = "11111111111", "22222222222"


def _pix(id_: str, documento: str, dia: int = 3) -> TransacaoLida:
    return TransacaoLida(
        conta_id="openfinance:item:conta",
        data_hora=datetime(2026, 10, dia, 12, 0, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=-5_000,
        forma_pagamento=FormaPagamento.PIX,
        descricao_mascarada="Transferência enviada pelo Pix|***",
        id_externo=id_,
        documento_da_contraparte=documento,
    )


COM_CHAVE = PseudonimoHmac("chave-de-teste")


def _cenario(pseudonimo=COM_CHAVE):
    repo = TransacoesEmMemoria()
    classificador = ClassificadorFalso()
    importador = Importador(repo, classificador, pseudonimo=pseudonimo)
    return repo, importador, Transacoes(repo, classificador), uuid4()


def _salvas(repo, eu):
    return sorted(repo.listar(eu, None, None, 0, 50)[0], key=lambda t: t.data_hora)


def test_o_documento_nunca_e_guardado_e_o_pseudonimo_muda_de_conta_para_conta():
    repo, importador, _, eu = _cenario()
    importador.do_open_finance(eu, [_pix("1", ANA)])

    [salva] = _salvas(repo, eu)
    assert salva.contraparte and ANA not in salva.contraparte
    assert salva.contraparte != PseudonimoHmac("chave-de-teste")(uuid4(), ANA)
    assert salva.contraparte != PseudonimoHmac("outra-chave")(eu, ANA)


@pytest.mark.parametrize("documento", ["", "***.111.111-**", "123"])
def test_documento_ausente_ou_incompleto_nao_gera_pseudonimo(documento):
    assert PseudonimoHmac("chave")(uuid4(), documento) is None


def test_correcao_de_um_pix_mascarado_nao_vale_para_outra_pessoa():
    repo, importador, transacoes, eu = _cenario()
    importador.do_open_finance(eu, [_pix("1", ANA, dia=1), _pix("2", ANA, dia=2), _pix("3", BIA, dia=3)])
    primeira = _salvas(repo, eu)[0]

    transacoes.corrigir_categoria(eu, primeira.id, Categoria.MORADIA)

    assert [t.categoria == Categoria.MORADIA for t in _salvas(repo, eu)] == [True, True, False]

    importador.do_open_finance(eu, [_pix("4", ANA, dia=4), _pix("5", BIA, dia=5)])
    novas = _salvas(repo, eu)[3:]
    assert [t.categoria == Categoria.MORADIA for t in novas] == [True, False]


def test_sem_chave_no_servidor_nada_muda():
    repo, importador, transacoes, eu = _cenario(pseudonimo=None)
    importador.do_open_finance(eu, [_pix("1", ANA, dia=1), _pix("2", BIA, dia=2)])
    primeira = _salvas(repo, eu)[0]

    transacoes.corrigir_categoria(eu, primeira.id, Categoria.MORADIA)

    salvas = _salvas(repo, eu)
    assert all(t.contraparte is None for t in salvas)
    assert salvas[1].origem_categoria == OrigemCategoria.MODELO  # mascarado sem contraparte não propaga


def test_o_que_ja_estava_salvo_ganha_a_contraparte_sem_mudar_a_categoria():
    repo, importador, _, eu = _cenario(pseudonimo=None)
    importador.do_open_finance(eu, [_pix("1", ANA)])
    [antes] = _salvas(repo, eu)

    Importador(repo, ClassificadorFalso(), pseudonimo=PseudonimoHmac("k")).do_open_finance(eu, [_pix("1", ANA)])

    [depois] = _salvas(repo, eu)
    assert depois.contraparte is not None
    assert (depois.categoria, depois.confianca_categoria) == (antes.categoria, antes.confianca_categoria)


@pytest.mark.parametrize(
    ("cnae", "mcc"),
    [("4711302", "5411"), ("47.71-7/01", "5912"), ("4789004", "5995"), ("6110801", "4814"), ("5611201", "5812")],
)
def test_cnae_de_leitura_unica_vira_mcc(cnae, mcc):
    assert mcc_do_cnae(cnae) == mcc


@pytest.mark.parametrize("cnae", [None, "", "4761003", "9200399", "123"])
def test_cnae_ambiguo_ou_invalido_fica_sem_mcc(cnae):
    assert mcc_do_cnae(cnae) is None
