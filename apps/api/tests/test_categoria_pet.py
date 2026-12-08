"""Categoria Pet: ração, pet shop e veterinário.

Caso real: Cobasi, veterinário e pet shop no cartão saíam como "Água, luz, gás e telefone", essenciais, e somavam
uns R$ 3.500 no Mínimo Existencial. O modelo não conhece Pet: a categoria vem do nome e do MCC.
"""

from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

import pytest
from falsos import ClassificadorFalso, lancamento

from pandora_api.adaptadores.persistencia.memoria import TransacoesEmMemoria
from pandora_api.aplicacao.importacao import Importador
from pandora_api.dominio.transacao import CATEGORIAS_CONSUMO, NOMES_DAS_CATEGORIAS, Categoria, FormaPagamento


def _importar(
    descricao: str,
    valor: int = -30_000,
    mcc: str | None = None,
    forma=FormaPagamento.CARTAO_CREDITO,
    classificador: ClassificadorFalso | None = None,
    palpite: Categoria = Categoria.UTILIDADES,
):
    """O modelo dava "contas da casa" a essas compras."""
    repositorio = TransacoesEmMemoria()
    usuario = uuid4()
    Importador(repositorio, classificador or ClassificadorFalso()).de_arquivo(
        usuario, [lancamento("1", valor, descricao=descricao, mcc=mcc, forma=forma, categoria=palpite)]
    )
    (transacao,) = repositorio.do_mes(usuario, "2026-11")
    return transacao


@pytest.mark.parametrize(
    "descricao",
    ["Cobasi", "PETZ ASA NORTE", "Pet Life", "Mp *Vetrk", "Centro Vet Rk 1/2", "Clinica Veterinaria Amigo", "Pet Rk"],
)
def test_compra_de_pet_vira_pet_e_nao_e_essencial(descricao):
    t = _importar(descricao)
    assert (t.categoria, t.essencial) == (Categoria.PET, False)


def test_o_mcc_de_veterinario_basta():
    t = _importar("CLINICA AMIGO BICHO", mcc="0742")
    assert t.categoria == Categoria.PET


@pytest.mark.parametrize("descricao", ["Conta Vivo", "SUPERMERCADO BOM PRECO", "VETRO VIDRACARIA"])
def test_o_resto_nao_vira_pet(descricao):
    assert _importar(descricao).categoria != Categoria.PET


class _ChutaDivida(ClassificadorFalso):
    def __init__(self, confianca: float) -> None:
        self.confianca = confianca

    def classificar(self, transacoes):
        return [replace(c, confianca=self.confianca) for c in super().classificar(transacoes)]


@pytest.mark.parametrize(
    ("descricao", "confianca", "esperada"),
    [
        ("Cobasi", 0.22, Categoria.PET),
        ("Cobasi", 0.95, Categoria.DIVIDA_JUROS),
        ("PARCELAMENTO DE FATURA PETZ", 0.22, Categoria.DIVIDA_JUROS),
    ],
)
def test_palpite_fraco_de_divida_cede_a_compra_de_pet(descricao, confianca, esperada):
    t = _importar(descricao, classificador=_ChutaDivida(confianca), palpite=Categoria.DIVIDA_JUROS)
    assert t.categoria == esperada


def test_entrada_nao_vira_pet():
    assert _importar("Estorno Cobasi", valor=5_000).categoria != Categoria.PET


def test_pet_e_consumo_com_nome_na_tela():
    assert Categoria.PET in CATEGORIAS_CONSUMO
    assert NOMES_DAS_CATEGORIAS[Categoria.PET] == "Pet"


def test_corrigir_para_pet_pela_api_nunca_marca_essencial(autenticado, repos):
    dono = next(iter(repos[0].dados))
    (t,) = [*_importar_para(repos, dono)]
    resposta = autenticado.patch(f"/transacoes/{t.id}/categoria", json={"categoria": "PET"})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["categoria"] == "PET" and resposta.json()["essencial"] is False


def _importar_para(repos, dono):
    from datetime import datetime

    from pandora_api.dominio.transacao import FUSO_DA_PESSOA, OrigemCategoria, Transacao

    t = Transacao(
        id=uuid4(),
        conta_id="conta",
        data_hora=datetime(2026, 11, 5, 12, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=-30_000,
        forma_pagamento=FormaPagamento.CARTAO_CREDITO,
        descricao_mascarada="Cobasi",
        mcc=None,
        categoria=Categoria.UTILIDADES,
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=0.9,
        versao_modelo="teste",
        essencial=True,
    )
    repos[4].adicionar(dono, [t])
    return [t]
