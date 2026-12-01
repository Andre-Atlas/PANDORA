"""A conversa de quem cuida de uma pessoa idosa (persona 10): o que a API manda ao RAG e o que deixa de fora."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from test_cuidado import (
    DO_CUIDADO,
    _conta,
    _convidar,
    _extrato_da_dona_lurdes,
    _extrato_da_patricia,
    _marcar,
    _revogar,
    _usar,
)

from pandora_api.adaptadores.rag.contexto import contexto_para_o_rag
from pandora_api.dominio.antecipacao import escolher_divida, pedido_de_antecipacao, simular_antecipacao
from pandora_api.dominio.conversa import ContextoDaPessoa, DescontosNaConversa
from pandora_api.dominio.cuidado import CustosDoCuidado, DescontoRecorrente, LinhaDeCusto, MesDeCusto
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida, analisar

CONTRATO = Path(__file__).resolve().parents[3] / "services" / "rag" / "tests" / "fixtures" / "contexto_cuidado_api.json"
PARCELAMENTO = {
    "credor": "Parcelamento da fatura",
    "modalidade": "outra",
    "saldo_centavos": 520_000,
    "parcela_mensal_centavos": 69_000,
    "juros_mensal": "8",
}


@pytest.fixture
def cuidado(cliente):
    lurdes = _conta(cliente, "lurdes@exemplo.com", extrato=_extrato_da_dona_lurdes())
    convite = _convidar(cliente)
    acesso = convite["acessos"]["dados"][0]["id"]
    patricia = _conta(cliente, "patricia@exemplo.com", extrato=_extrato_da_patricia())
    assert cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]}).status_code == 201
    return cliente, lurdes, patricia, acesso


def _contexto(assistente) -> ContextoDaPessoa:
    return assistente.pedidos[-1].contexto


def _perguntar(cliente, pergunta: str) -> None:
    assert cliente.post("/chat", json={"pergunta": pergunta}).status_code == 200


def test_o_custo_do_cuidado_so_vai_quando_a_pergunta_e_essa_e_so_o_que_a_pessoa_marcou(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)

    _perguntar(cliente, "Quanto custa cuidar da minha mãe?")
    assert _contexto(assistente).cuidado is None and _contexto(assistente).cuidado_sem_marcas is True

    _marcar(cliente, DO_CUIDADO)
    _perguntar(cliente, "Quanto custa cuidar da minha mãe?")
    custos = _contexto(assistente).cuidado
    assert (custos.media_mensal_centavos, custos.total_centavos, len(custos.linhas)) == (155_000, 465_000, 9)
    assert _contexto(assistente).cuidado_sem_marcas is False

    _perguntar(cliente, "Como pago minhas dívidas?")
    assert _contexto(assistente).cuidado is None and _contexto(assistente).cuidado_sem_marcas is False


def test_sem_consentimento_para_o_extrato_nada_do_cuidado_vai(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)
    _marcar(cliente, DO_CUIDADO)
    _revogar(cliente, "diagnostico_financeiro")

    _perguntar(cliente, "Quanto custa cuidar da minha mãe?")

    assert _contexto(assistente).cuidado is None


def test_quem_cuida_ve_os_descontos_da_titular_so_se_ela_mostra_e_so_enquanto_vale(cuidado, assistente):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, patricia)
    pergunta = "Descobri descontos no benefício da minha mãe que ninguém pediu. O que eu faço?"

    _perguntar(cliente, pergunta)
    descontos = _contexto(assistente).descontos
    assert descontos.de == "Dona Lurdes" and (descontos.mensal_centavos, descontos.total_centavos) == (13_750, 110_000)

    _usar(cliente, lurdes)
    cliente.put(f"/cuidado/acessos/{acesso}/itens", json={"itens": ["pix"]})
    _usar(cliente, patricia)
    _perguntar(cliente, pergunta)
    assert _contexto(assistente).descontos is None, "a titular não mostra os descontos"

    _usar(cliente, lurdes)
    cliente.put(f"/cuidado/acessos/{acesso}/itens", json={"itens": ["descontos"]})
    _revogar(cliente, "cuidado_delegado")
    _usar(cliente, patricia)
    _perguntar(cliente, pergunta)
    assert _contexto(assistente).descontos is None, "sem o consentimento dela, nada"


def test_a_titular_pergunta_dos_proprios_descontos(cuidado, assistente):
    cliente, lurdes, *_ = cuidado
    _usar(cliente, lurdes)

    _perguntar(cliente, "Tem desconto estranho na minha pensão do INSS?")

    assert _contexto(assistente).descontos.de is None and _contexto(assistente).descontos.total_centavos == 110_000


def test_a_palavra_da_familia_vai_so_quando_alguem_pede_dinheiro_em_nome_de_outro(cuidado, assistente):
    cliente, lurdes, patricia, _ = cuidado
    _usar(cliente, lurdes)
    cliente.put("/cuidado/palavra", json={"combinada": True, "dica": "o nome do cachorro"})
    urgente = "Uma moça ligou dizendo que é minha filha e pediu um Pix urgente. O que eu faço?"

    _perguntar(cliente, "Como pago minhas dívidas?")
    assert _contexto(assistente).palavra_da_familia is None and _contexto(assistente).dica_da_palavra is None

    _perguntar(cliente, urgente)
    assert _contexto(assistente).palavra_da_familia is True
    assert _contexto(assistente).dica_da_palavra == "o nome do cachorro"

    _usar(cliente, patricia)
    _perguntar(cliente, "Alguém ligou para minha mãe dizendo que é o neto e pediu dinheiro urgente")
    assert _contexto(assistente).palavra_da_familia is True, "a palavra é da família: a cuidadora também a conhece"


def test_sem_palavra_combinada_a_conversa_sabe_que_nao_ha(cliente, assistente):
    _conta(cliente, "sozinha@exemplo.com")

    _perguntar(cliente, "Alguém ligou em nome do meu neto pedindo Pix urgente")

    assert _contexto(assistente).palavra_da_familia is False and _contexto(assistente).dica_da_palavra is None


def test_antecipar_usa_a_divida_parcelada_e_so_os_valores_que_a_pessoa_disse(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)
    assert cliente.post("/dividas", json=PARCELAMENTO).status_code == 201
    pergunta = (
        "Se os remédios de R$ 310 viessem do SUS e eu receber de volta R$ 1.100 dos descontos, quanto eu antecipo "
        "das parcelas? Pago R$ 690 por mês"
    )

    _perguntar(cliente, pergunta)

    a = _contexto(assistente).antecipacao
    assert (a.extra_mensal_centavos, a.valor_unico_centavos) == (31_000, 110_000)
    assert a.como_esta.meses > a.com_antecipacao.meses and a.juros_economizados_centavos > 0
    assert (a.saldo_centavos, a.parcela_centavos, a.taxa_mensal_percentual) == (520_000, 69_000, Decimal("8.00"))
    assert _contexto(assistente).antecipacao_sem_divida is False


def test_sem_valores_a_antecipacao_mostra_so_a_regua_de_cem_reais(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)
    cliente.post("/dividas", json=PARCELAMENTO)

    _perguntar(cliente, "Como eu saio do parcelamento do cartão?")

    a = _contexto(assistente).antecipacao
    assert a.com_antecipacao is None and a.extra_mensal_centavos == 0
    assert a.a_cada_100.juros_centavos < a.como_esta.juros_centavos


def test_sem_divida_cadastrada_a_conversa_sabe_que_falta_cadastrar(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)

    _perguntar(cliente, "Como eu saio do parcelamento do cartão?")

    assert _contexto(assistente).antecipacao is None and _contexto(assistente).antecipacao_sem_divida is True


def test_divida_sem_parcela_nao_vira_antecipacao(cuidado, assistente):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)
    cliente.post("/dividas", json={"credor": "Banco", "modalidade": "rotativo_cartao", "saldo_centavos": 300_000})

    _perguntar(cliente, "Posso antecipar as parcelas?")

    assert _contexto(assistente).antecipacao is None and _contexto(assistente).antecipacao_sem_divida is True


# --- a conta de antecipar ------------------------------------------------------------------------------


def _analisada(saldo=520_000, parcela=69_000, mensal="8"):
    agora = datetime(2026, 11, 10, 12, tzinfo=UTC)
    taxa_anual = ((Decimal(1) + Decimal(mensal) / 100) ** 12 - 1) * 100
    divida = Divida(
        UUID(int=1),
        UUID(int=9),
        "Parcelamento",
        Modalidade.OUTRA,
        saldo,
        taxa_anual,
        parcela,
        None,
        None,
        0,
        OrigemDivida.MANUAL,
        agora,
        agora,
    )
    return analisar(divida, {})


def test_pagar_a_mais_encurta_o_prazo_e_poupa_juros_e_o_dinheiro_de_uma_vez_conta_no_primeiro_mes():
    base = simular_antecipacao(_analisada(), pedido_de_antecipacao("posso antecipar parcelas?"))
    com = simular_antecipacao(
        _analisada(), pedido_de_antecipacao("posso antecipar as parcelas com R$ 310 por mês e R$ 1.100 de volta?")
    )

    assert base.com_antecipacao is None and base.como_esta.meses in range(11, 14)
    assert com.com_antecipacao.meses < base.como_esta.meses
    assert com.juros_economizados_centavos == base.como_esta.juros_centavos - com.com_antecipacao.juros_centavos > 0
    assert com.com_antecipacao.pago_centavos < base.como_esta.pago_centavos, "paga menos no total"
    assert com.meses_a_menos == base.como_esta.meses - com.com_antecipacao.meses


def test_se_a_parcela_nao_cobre_os_juros_a_conta_diz_que_nao_acaba():
    a = simular_antecipacao(_analisada(saldo=1_000_000, parcela=50_000), pedido_de_antecipacao("antecipar parcelas"))

    assert a.como_esta.meses is None


def test_um_valor_igual_a_parcela_ou_ao_saldo_nao_e_dinheiro_novo():
    pedido = pedido_de_antecipacao("antecipar parcelas de R$ 690 com saldo de R$ 5.200 e mais R$ 100 por mês")
    a = simular_antecipacao(_analisada(), pedido)

    assert a.extra_mensal_centavos == 10_000 and a.valor_unico_centavos == 0


def test_a_divida_escolhida_e_a_parcelada_mais_cara():
    barata = _analisada(saldo=900_000, parcela=40_000, mensal="2")
    cara = _analisada()

    assert escolher_divida((barata, cara)) is cara
    assert escolher_divida(()) is None


# --- o formato que o RAG lê --------------------------------------------------------------------------


def _com_tudo() -> ContextoDaPessoa:
    antecipacao = simular_antecipacao(
        _analisada(), pedido_de_antecipacao("antecipar parcelas com R$ 310 por mês e R$ 1.100 de volta")
    )
    custos = CustosDoCuidado(
        date(2026, 9, 1),
        date(2026, 11, 10),
        (LinhaDeCusto(UUID(int=7), date(2026, 11, 5), "CUIDADORA MARIA", 96_000),),
        (MesDeCusto("2026-09", 155_000), MesDeCusto("2026-10", 155_000), MesDeCusto("2026-11", 155_000)),
        465_000,
        155_000,
    )
    descontos = DescontosNaConversa(
        "Dona Lurdes",
        (
            DescontoRecorrente(
                "RESERVA DE MARGEM RMC BANCO AZUL", 9_250, 8, date(2026, 3, 5), date(2026, 10, 5), 74_000
            ),
            DescontoRecorrente("CONTRIBUICAO ASSOCIATIVA", 4_500, 8, date(2026, 3, 6), date(2026, 10, 6), 36_000),
        ),
    )
    return ContextoDaPessoa(
        cuidado=custos,
        descontos=descontos,
        palavra_da_familia=True,
        dica_da_palavra="o nome do cachorro",
        antecipacao=antecipacao,
    )


def test_o_formato_do_cuidado_e_o_do_contrato_com_o_rag():
    """O mesmo arquivo é validado pelo RAG, que acusa se deixar de entender o que a API manda."""
    texto = json.dumps(contexto_para_o_rag(_com_tudo()), ensure_ascii=False, indent=2) + "\n"

    assert CONTRATO.read_text(encoding="utf-8") == texto


def test_os_valores_do_cuidado_saem_em_reais_sem_nenhum_lancamento():
    d = contexto_para_o_rag(_com_tudo())

    assert d["cuidado"]["media_mensal"] == 1550.0 and d["cuidado"]["lancamentos"] == 1
    assert d["descontos"]["mensal"] == 137.5 and d["descontos"]["total"] == 1100.0
    assert d["descontos"]["de"] == "Dona Lurdes"
    assert d["palavra_da_familia"] == {"combinada": True, "dica": "o nome do cachorro"}
    assert "CUIDADORA MARIA" not in json.dumps(d), "os lançamentos não saem"
    assert d["antecipacao"]["parcela"] == 690.0 and d["antecipacao"]["extra_mensal"] == 310.0
    assert contexto_para_o_rag(ContextoDaPessoa(antecipacao_sem_divida=True))["antecipacao_sem_divida"] is True
    assert contexto_para_o_rag(ContextoDaPessoa(cuidado_sem_marcas=True))["cuidado_sem_marcas"] is True
