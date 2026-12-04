"""Pix enviado a empresa com CNPJ na descrição: o ramo sai do nome, sem consulta externa."""

from dataclasses import replace
from uuid import uuid4

import pytest
from falsos import ClassificadorFalso, lancamento

from pandora_api.adaptadores.persistencia.memoria import TransacoesEmMemoria
from pandora_api.aplicacao.importacao import Importador
from pandora_api.dominio.transacao import Categoria, FormaPagamento

PIX = "Transferência enviada pelo Pix - {nome} - {doc} - ITAÚ UNIBANCO S.A. (0341) Agência: 1011 Conta: 54-2"
CNPJ = "53.153.938/0001-08"


def _importar(
    descricao: str, valor: int = -29850, forma: FormaPagamento = FormaPagamento.PIX, mascarada: str | None = None
):
    """O classificador falso devolve TRANSFERENCIA para o que não tem MCC: o mesmo que o modelo 0.3.0 faz."""
    repositorio = TransacoesEmMemoria()
    usuario = uuid4()
    lida = lancamento("1", valor, descricao=descricao, mcc=None, forma=forma)
    if mascarada is not None:
        lida = replace(lida, descricao_mascarada=mascarada, descricao_original=descricao)
    Importador(repositorio, ClassificadorFalso()).de_arquivo(usuario, [lida])
    (transacao,) = repositorio.do_mes(usuario, "2026-11")
    return transacao


@pytest.mark.parametrize(
    ("nome", "categoria", "essencial"),
    [
        ("UNIAO PET PARTICIPACOES S A", Categoria.COMPRAS_IMPULSO, False),
        ("DROGARIA SAO PAULO S.A.", Categoria.SAUDE, True),
        ("FARMÁCIA POPULAR LTDA", Categoria.SAUDE, True),
        ("SUPERMERCADO BOM DIA LTDA", Categoria.ALIMENTACAO, True),
        ("AUTO POSTO ESTRELA LTDA", Categoria.TRANSPORTE, False),
    ],
)
def test_pix_a_empresa_com_ramo_no_nome_vira_gasto(nome, categoria, essencial):
    t = _importar(PIX.format(nome=nome, doc=CNPJ))
    assert (t.categoria, t.essencial) == (categoria, essencial)


def test_pix_a_empresa_sem_ramo_conhecido_continua_transferencia():
    t = _importar(PIX.format(nome="ALFA PARTICIPACOES S A", doc=CNPJ))
    assert t.categoria == Categoria.TRANSFERENCIA
    assert not t.essencial


def test_pix_a_pessoa_continua_transferencia_mesmo_com_palavra_de_ramo():
    t = _importar(PIX.format(nome="JOAO PET SILVA", doc="•••.315.902-••"))
    assert t.categoria == Categoria.TRANSFERENCIA


def test_nome_do_banco_nao_conta_como_ramo():
    t = _importar(PIX.format(nome="ALFA PARTICIPACOES S A", doc=CNPJ).replace("ITAÚ UNIBANCO", "BANCO LOJAS"))
    assert t.categoria == Categoria.TRANSFERENCIA


def test_pix_recebido_de_empresa_nao_vira_gasto():
    descricao = "Transferência Recebida - FARMACIA ALFA LTDA - 11.444.777/0001-61 - BCO DO BRASIL S.A. (0001)"
    assert _importar(descricao, valor=138000).categoria == Categoria.TRANSFERENCIA


def test_so_vale_para_pix():
    t = _importar(PIX.format(nome="DROGARIA ALFA", doc=CNPJ), forma=FormaPagamento.OUTRA)
    assert t.categoria == Categoria.TRANSFERENCIA


def test_cnpj_vem_do_texto_original_quando_a_mascara_o_escondeu():
    descricao = PIX.format(nome="UNIAO PET PARTICIPACOES S A", doc=CNPJ)
    t = _importar(descricao, mascarada="Transferência enviada pelo Pix - UNIAO PET PARTICIPACOES S A - *** - ITAÚ")
    assert t.categoria == Categoria.COMPRAS_IMPULSO
    assert CNPJ not in t.descricao_mascarada
