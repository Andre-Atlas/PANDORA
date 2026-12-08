"""Para onde vai o dinheiro: os maiores gastos na conversa com a Elpis.

Caso real: "qual o meu pricinpal gasto?" voltava "Sem fonte suficiente", porque a Elpis só procurava uma lei.
"""

from __future__ import annotations

from datetime import date

import pytest
from test_diagnostico import consentido, lancar, mes_a_mes, mov  # noqa: F401

from pandora_api.adaptadores.rag.contexto import contexto_para_o_rag
from pandora_api.dominio.conversa import ContextoDaPessoa
from pandora_api.dominio.maiores_gastos import (
    FATURA_SEM_DETALHE,
    maiores_gastos,
    pergunta_de_maiores_gastos,
)
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.transacao import Categoria


@pytest.mark.parametrize(
    "mensagem, pede",
    [
        ("qual o meu pricinpal gasto?", True),
        ("Qual é o meu principal gasto?", True),
        ("quais são meus maiores gastos", True),
        ("Onde eu mais gasto dinheiro?", True),
        ("com o que eu gasto mais?", True),
        ("Para onde vai o meu dinheiro?", True),
        ("Qual a maior despesa do mês?", True),
        ("O que é o mínimo existencial?", False),
        ("Quanto sobra no meu mês?", False),
        ("Existe limite para os juros do rotativo?", False),
    ],
)
def test_reconhece_a_pergunta_dos_maiores_gastos(mensagem, pede):
    assert pergunta_de_maiores_gastos(mensagem) is pede


def test_a_media_por_categoria_do_maior_para_o_menor():
    transacoes = mes_a_mes(meses=(8, 9), aluguel=120_000, mercado=20_000)
    transacoes.append(mov(date(2026, 9, 12), -30_000, "UBER", Categoria.TRANSPORTE))

    g = maiores_gastos(montar_raio_x(m, transacoes) for m in ("2026-08", "2026-09"))

    assert g is not None and g.meses == ("2026-08", "2026-09")
    assert [(c.nome, c.media_mensal_centavos) for c in g.gastos] == [
        ("Moradia", 120_000),
        ("Alimentação", 80_000),
        ("Transporte", 15_000),
    ]
    assert g.gastos[0].essencial_centavos == 120_000
    assert g.total_medio_centavos == 215_000


def test_a_fatura_paga_sem_as_compras_entra_como_linha_propria():
    transacoes = mes_a_mes(meses=(9,), aluguel=50_000, mercado=10_000)
    transacoes.append(mov(date(2026, 9, 2), -140_000, "Pagamento de fatura", Categoria.TRANSFERENCIA))

    g = maiores_gastos([montar_raio_x("2026-09", transacoes)])

    assert g is not None and g.gastos[0].nome == FATURA_SEM_DETALHE
    assert g.gastos[0].media_mensal_centavos == 140_000


def test_sem_gasto_nao_ha_o_que_mostrar():
    renda = [mov(date(2026, 9, 5), 300_000, "SALARIO EMPRESA", Categoria.RENDA)]
    assert maiores_gastos([montar_raio_x("2026-09", renda)]) is None
    assert maiores_gastos([]) is None


def test_os_gastos_vao_ao_rag_em_reais():
    g = maiores_gastos([montar_raio_x("2026-09", mes_a_mes(meses=(9,)))])

    d = contexto_para_o_rag(ContextoDaPessoa(gastos=g))

    assert d["gastos"] == {
        "meses": ["2026-09"],
        "total_medio": 2_000.0,
        "categorias": [
            {"nome": "Moradia", "media_mensal": 1_200.0, "essencial": 1_200.0},
            {"nome": "Alimentação", "media_mensal": 800.0, "essencial": 800.0},
        ],
    }
    assert "gastos_sem_dados" not in d


def test_a_conversa_leva_os_maiores_gastos_quando_ha_extrato(consentido, lancar, assistente):  # noqa: F811
    consentido.post("/chat", json={"pergunta": "qual o meu pricinpal gasto?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.gastos is None and contexto.gastos_sem_dados

    lancar(mes_a_mes(meses=(8, 9, 10)))
    consentido.post("/chat", json={"pergunta": "qual o meu pricinpal gasto?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.gastos.gastos[0].nome == "Moradia" and not contexto.gastos_sem_dados

    consentido.post("/chat", json={"pergunta": "O que é o rotativo?"})
    contexto = assistente.pedidos[-1].contexto
    assert contexto.gastos is None and not contexto.gastos_sem_dados


def test_sem_consentimento_a_conversa_nao_calcula_os_gastos(autenticado, assistente):
    autenticado.post("/chat", json={"pergunta": "Onde eu mais gasto?"})

    assert assistente.pedidos[0].contexto.gastos_sem_dados
