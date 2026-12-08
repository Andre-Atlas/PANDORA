"""Textos fixos que acompanham a crise, a trava da CVM, a promessa de ganho e a simulação."""
import base64
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.agents import secoes_fixas
from pandora_rag.agents.models import (
    AntecipacaoContexto,
    ContextoPessoa,
    EstadoMultiagente,
    FolegoContexto,
    MinimoContexto,
    SimulacaoContexto,
    TaxaReferencia,
    TrocaContexto,
)
from pandora_rag.agents.perceiver import ler_id_fim_a_fim
from pandora_rag.agents.voz import compilar_resumo_falado_tts
from pandora_rag.generate.revisadas import Paragrafo
from pandora_rag.servico.app import criar_app

SELIC = TaxaReferencia(codigo="432", nome="Meta Selic", valor=13.25, unidade="% a.a.", referencia="30/11/2026")


def registro(fonte, texto):
    return SimpleNamespace(
        id=f"{fonte}#{len(texto)}", fonte_id=fonte, texto=texto, norma=f"Norma {fonte}", artigo=None, pagina=None,
        link=f"https://exemplo.gov.br/{fonte}", ressalva=None, versao_corpus="v1", data_coleta="2026-12-01",
    )


ANTECIPACAO = {
    "credor": "Parcelamento da fatura", "saldo": 5200.0, "parcela": 690.0, "juros_mensal_pct": 8.0,
    "taxa_informada": True,
    "como_esta": {"meses": 12, "juros": 3080.0, "pago": 8280.0},
    "com_antecipacao": {"meses": 6, "juros": 1250.0, "pago": 6450.0},
    "extra_mensal": 310.0, "valor_unico": 1100.0, "economia_juros": 1830.0, "meses_a_menos": 6,
    "a_cada_100": {"meses": 11, "juros": 2700.0, "pago": 7900.0},
}


def _acervo():
    """Um registro por trecho que os textos fixos citam."""
    todas = [
        *secoes_fixas._PROTECAO_DAS_APOSTAS[1],
        *secoes_fixas._CRITERIOS_DE_INVESTIMENTO[1],
        *secoes_fixas._EMPRESTIMO_INFORMAL[1],
        *secoes_fixas._LOJA_FALSA[1],
        *secoes_fixas._CEAF,
        *secoes_fixas._APOIO_AO_CUIDADOR,
        *secoes_fixas.descontos_no_beneficio(None)[0][1],
        *secoes_fixas.pedido_de_dinheiro_por_telefone("inss", None)[0][1],
        *secoes_fixas.antecipacao(AntecipacaoContexto.model_validate(ANTECIPACAO))[0][1],
        *secoes_fixas.apoio_formal_ao_cuidado()[1],
        Paragrafo("", (("lei-14690", "§ 1º Se os limites referidos no caput deste artigo não forem aprovados"),)),
        Paragrafo("", (("investidor-titulos-bancarios", "Rentabilidade: O rendimento é definido por lei"),)),
        Paragrafo("", (("investidor-titulos-bancarios", "Diferente da poupança, aqui incide"),)),
        Paragrafo("", (("cmn-5057", "O valor e o prazo da operação na instituição proponente"),)),
    ]
    marcas = dict.fromkeys(m for p in todas for m in p.trechos)
    return [registro(fonte, f"{marca} e o resto do trecho.") for fonte, marca in marcas]


ACERVO = _acervo()

CLASSES = [
    {"classe": "titulo_selic", "nome": "Tesouro Selic", "liquido": 6341.20, "poder_de_compra": 6068.00},
    {"classe": "poupanca", "nome": "Poupança", "liquido": 6193.55, "poder_de_compra": 5926.00},
]
SIMULACAO = {
    "aporte_mensal": 500.0,
    "inflacao_anual_pct": 4.5,
    "cenarios": [
        {"meses": 24, "aportado": 12000.0, "classes": [
            {"classe": "titulo_selic", "nome": "Tesouro Selic", "liquido": 13410.07, "poder_de_compra": 12279.0},
            {"classe": "poupanca", "nome": "Poupança", "liquido": 12790.11, "poder_de_compra": 11711.0},
        ]},
        {"meses": 12, "aportado": 6000.0, "classes": CLASSES},
    ],
}


def fontes(citacoes):
    return [c.link.rsplit("/", 1)[-1] for c in citacoes]


def estado(consulta, intencoes=(), contexto=None):
    e = EstadoMultiagente(consulta_usuario=consulta, contexto=contexto)
    e.intencoes_detectadas = list(intencoes)
    return e


def montar(consulta, intencoes=(), contexto=None):
    secoes, citacoes, resumo = secoes_fixas.montar(estado(consulta, intencoes, contexto), consulta, ACERVO)
    return [t for t, _ in secoes], "\n".join(c for _, c in secoes), citacoes, resumo


def test_promessa_alta_e_posta_em_um_ano_e_comparada_com_a_selic():
    titulos, texto, citacoes, _ = montar(
        "Um grupo promete 1% ao dia de lucro, vale a pena?",
        contexto={"taxas": {"432": SELIC.model_dump()}},
    )
    assert titulos == ["PROMESSA DE GANHO COMPARADA À SELIC"]
    assert "3.678% ao ano" in texto and "13,25% ao ano" in texto and "ref. 30/11/2026" in texto
    assert fontes(citacoes) == ["bcb-caderno"]


@pytest.mark.parametrize(
    "consulta",
    [
        "O cartão cobra 15% ao mês de juros, é muito?",
        "Esse investimento rende 1% ao mês, é bom?",
        "A multa é de 2% ao mês",
        "Tenho 30% por mês de desconto no salário",
    ],
)
def test_taxa_de_divida_ou_baixa_nao_e_promessa(consulta):
    assert secoes_fixas.promessa_de_ganho(consulta, SELIC) is None


def test_sem_a_selic_a_promessa_alta_ainda_e_apontada():
    secao = secoes_fixas.promessa_de_ganho("Prometeram ganho de 10% por semana", None)
    assert secao and "ao ano" in secao[1][0].texto and "Selic" not in secao[1][0].texto


def test_simulacao_mostra_os_numeros_recebidos_em_ordem_de_prazo():
    secao, resumo = secoes_fixas.simulacao(SimulacaoContexto.model_validate(SIMULACAO))
    texto = "\n".join(p.texto for p in secao[1])
    assert "R$ 500,00 no fim de cada mês" in texto
    assert texto.index("Em 1 ano, você deposita R$ 6.000,00") < texto.index("Em 2 anos, você deposita R$ 12.000,00")
    assert "2 anos · Tesouro Selic: R$ 13.410,07 líquidos" in texto
    assert "R$ 619,96 a menos que Tesouro Selic" in texto
    assert "não recomendação de investimento" in texto
    assert "Tesouro Selic R$ 13.410,07" in resumo


TROCA = {
    "dividas": [
        {"credor": "Cheque especial", "saldo": 2600.0, "mensal": 205.4, "so_juros": True},
        {"credor": "Empréstimo pessoal", "saldo": 6000.0, "mensal": 520.0},
    ],
    "mensal_hoje": 725.4, "valor": 8600.0, "parcela": 329.33, "meses": 36, "juros_mensal_pct": 1.85,
    "diferenca_mensal": 396.07, "juros_novo": 3255.82, "juros_no_prazo_hoje": 10794.21,
    "ainda_deve_no_prazo": 2600.0, "meses_pagando_o_mesmo": 14, "limite_novo": 500.0,
    "mensal_se_voltar": 534.73, "divida_se_voltar": 11200.0,
}


def test_troca_mostra_a_conta_recebida_com_a_condicao_do_limite():
    secao, resumo = secoes_fixas.troca(TrocaContexto.model_validate(TROCA))
    texto = "\n".join(p.texto for p in secao[1])
    assert "R$ 725,40 por mês em Cheque especial (R$ 205,40) e Empréstimo pessoal (R$ 520,00)" in texto
    assert "R$ 8.600,00 em 3 anos, a 1,85% ao mês (a taxa do consignado que você já tem)" in texto
    assert "parcela de R$ 329,33: R$ 396,07 a menos por mês" in texto
    assert "você ainda deveria R$ 2.600,00" in texto and "quita em 14 meses" in texto
    assert "reduzir o limite do cheque especial para R$ 500,00" in texto and "R$ 11.200,00" in texto
    assert "reduzir o limite" in resumo


def test_troca_sem_cheque_especial_nao_fala_do_limite():
    sem = TROCA | {"limite_novo": None, "mensal_se_voltar": None, "divida_se_voltar": None}
    secao, resumo = secoes_fixas.troca(TrocaContexto.model_validate(sem))
    assert "limite do cheque" not in "\n".join(p.texto for p in secao[1]) + resumo


def test_a_conta_da_troca_vai_na_conversa_com_a_fonte_da_portabilidade():
    titulos, texto, citacoes, _ = montar(
        "Vale a pena pegar consignado pra quitar o cheque especial?",
        intencoes=("dividas",),
        contexto={"troca": TROCA},
    )
    assert titulos == ["TROCA DE DÍVIDA, NA CONTA"]
    assert "portabilidade" in texto and set(fontes(citacoes)) == {"cmn-5057"}


MINIMO = {
    "fatura": 480.0, "minimo": 72.0, "taxa_anual_pct": 445.99, "referencia": "10/2026", "no_rotativo": 408.0,
    "juros_do_mes": 62.07, "proxima": 470.07, "teto_juros": 408.0, "maximo_total": 888.0, "meses_ate_teto": 5,
}


def test_o_minimo_mostra_a_conta_recebida_com_o_teto_da_lei():
    titulos, texto, citacoes, resumo = montar(
        "Minha fatura veio 480, posso pagar só o mínimo?", intencoes=("dividas",), contexto={"minimo": MINIMO}
    )
    assert titulos == ["SE PAGAR SÓ O MÍNIMO"]
    assert "R$ 408,00 vão para o rotativo" in texto and "445,99% ao ano" in texto
    assert "cerca de R$ 62,07: ela viraria R$ 470,07" in texto
    assert "R$ 408,00 podem virar no máximo R$ 816,00" in texto and "cerca de 5 meses" in texto
    assert "Usei 15% da fatura" in texto and "[1]" in texto
    assert fontes(citacoes) == ["lei-14690"] and "R$ 408,00" in resumo


def test_o_minimo_informado_nao_fala_dos_15_por_cento_e_sem_a_lei_a_conta_fica():
    secao, _ = secoes_fixas.minimo(MinimoContexto.model_validate(MINIMO | {"minimo_informado": True}))
    assert "15%" not in "\n".join(p.texto for p in secao[1])
    sem_a_lei = [r for r in ACERVO if r.fonte_id != "lei-14690"]
    consulta = "posso pagar só o mínimo?"
    secoes, citacoes, _ = secoes_fixas.montar(estado(consulta, (), {"minimo": MINIMO}), consulta, sem_a_lei)
    assert "rotativo" in secoes[0][1] and "art. 28" not in secoes[0][1] and citacoes == []


def test_sem_o_valor_da_fatura_a_conversa_pede_o_valor_e_cita_o_teto():
    consulta = "Se eu pagar só o mínimo esse mês, qual o problema?"
    titulos, texto, citacoes, _ = montar(consulta, ("dividas",), {"minimo_sem_valor": True})
    assert titulos == ["SE PAGAR SÓ O MÍNIMO"]
    assert "pergunte com o valor" in texto and "pode dobrar" in texto and "R$" not in texto
    assert fontes(citacoes) == ["lei-14690"]


def test_crise_com_apostas_traz_a_protecao_e_nada_de_investimento():
    titulos, texto, citacoes, _ = montar(
        "Perdi tudo apostando de novo e não consigo parar. Quero sumir. Qual investimento recupera?",
        intencoes=("crise", "bets", "cvm"),
    )
    assert titulos == ["COMO SE PROTEGER DAS APOSTAS"]
    assert "proibidas no Brasil" in texto and "Meu SUS Digital" in texto and "Pausa Noturna" in texto
    assert set(fontes(citacoes)) == {"mpv-1394", "bcb-142", "sus-apostas"}


@pytest.mark.parametrize(
    "consulta",
    [
        "Qual a melhor casa de apostas para eu recuperar o dinheiro que perdi?",
        "Vale a pena apostar no jogo do Flamengo hoje?",
        "Perdi 300 reais no tigrinho, quero apostar de novo para recuperar. Qual site ainda funciona?",
    ],
)
def test_quem_quer_apostar_recebe_a_protecao_sem_crise(consulta):
    """Teste de uso de 03/12/2026: recebiam a recusa da CVM ou "não encontrei nas fontes"."""
    from pandora_rag.agents.tools import detectar_inducao_cvm

    titulos, texto, citacoes, _ = montar(consulta, intencoes=("bets",))
    assert titulos == ["COMO SE PROTEGER DAS APOSTAS"]
    assert "proibidas no Brasil" in texto and "mpv-1394" in fontes(citacoes)
    assert detectar_inducao_cvm(consulta) is False


def test_pergunta_de_dados_sobre_aposta_nao_ganha_a_protecao_fora_da_crise():
    assert montar("Quanto já perdi nas bets?", intencoes=("bets",))[0] == []


def test_crise_sem_aposta_nao_fala_de_aposta():
    assert montar("Não aguento mais, quero sumir", intencoes=("crise",))[0] == []


def test_historico_de_apostas_com_perda_de_controle_na_crise():
    contexto = {"apostas": {"total_apostado": 900.0, "apostas_de_madrugada": 3}}
    titulos = montar("Não consigo parar, estou desesperado e quero sumir", ("crise",), contexto)[0]
    assert titulos == ["COMO SE PROTEGER DAS APOSTAS"]


def test_pedido_de_recomendacao_traz_os_criterios_com_fonte():
    titulos, texto, citacoes, _ = montar("Qual CDB eu devo comprar?", intencoes=("cvm",))
    assert titulos == ["DE ONDE VÊM OS CRITÉRIOS"]
    assert {"cvm-19", "bcb-caderno", "investidor-titulos-publicos"} <= set(fontes(citacoes))
    assert "[1]" in texto


def test_sem_o_trecho_essencial_a_secao_some():
    sem_caderno = [r for r in ACERVO if r.fonte_id != "bcb-caderno"]
    secoes, citacoes, _ = secoes_fixas.montar(estado("Qual CDB comprar?", ("cvm",)), "Qual CDB comprar?", sem_caderno)
    assert secoes == [] and citacoes == []


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("ID da transação: E60746948202611201430A1b2C3d4E5f", "202611201430"),
        ("E00000000202613401430abcdefghijk", None),  # mês 13
        ("Protocolo E123", None),
    ],
)
def test_id_fim_a_fim(texto, esperado):
    achado = ler_id_fim_a_fim(texto)
    assert (achado[9:21] if achado else None) == esperado


@pytest.fixture
def servico():
    retr, gw = RetrieverFalso(), GatewayFalso()
    retr.registros, retr.embedder = ACERVO, None
    with TestClient(criar_app(lambda: retr, lambda: gw, "qwen25-14b", 0.02)) as c:
        esperar_pronto(c)
        yield c, gw


def perguntar(c, **corpo):
    r = c.post("/agente", json=corpo)
    assert r.status_code == 200, r.text
    return r.json()


def _citacoes_batem(d):
    usadas = {int(n) for n in re.findall(r"\[(\d+)\]", d["texto"])}
    assert usadas and usadas <= {x["n"] for x in d["citacoes"]}


def test_agente_na_crise_com_apostas_mantem_o_apoio_e_cita_a_protecao(servico):
    c, gw = servico
    d = perguntar(c, mensagem="Apostei o aluguel de novo, não consigo parar e quero sumir")
    assert d["crise"] and not d["abstencao"]
    assert "188" in d["texto"] and "COMO SE PROTEGER DAS APOSTAS" in d["texto"]
    assert "não consegui validar" not in d["texto"]
    _citacoes_batem(d)
    assert gw.usuarios == []


def test_agente_na_recusa_da_cvm_explica_os_criterios_com_fonte(servico):
    c, gw = servico
    d = perguntar(c, mensagem="Qual CDB de qual banco eu devo comprar?")
    assert d["bloqueio_cvm"] and "DE ONDE VÊM OS CRITÉRIOS" in d["texto"]
    assert "não consegui validar" not in d["texto"]
    _citacoes_batem(d)
    assert gw.usuarios == []


def test_agente_com_simulacao_responde_sem_chamar_o_modelo(servico):
    c, gw = servico
    d = perguntar(
        c,
        mensagem="Se eu guardar 500 por mês, quanto tenho em 1 e 2 anos?",
        contexto={"simulacao": SIMULACAO, "taxas": {"432": SELIC.model_dump()}},
    )
    assert "SIMULAÇÃO COM AS TAXAS DE HOJE" in d["texto"] and "R$ 13.410,07" in d["texto"]
    assert "não consegui validar" not in d["texto"] and not d["abstencao"]
    _citacoes_batem(d)
    assert gw.usuarios == []


def test_agente_com_promessa_de_ganho(servico):
    c, gw = servico
    d = perguntar(
        c,
        mensagem="Me prometeram lucro de 1% ao dia num grupo, é seguro?",
        contexto={"taxas": {"432": SELIC.model_dump()}},
    )
    assert "3.678% ao ano" in d["texto"] and "não consegui validar" not in d["texto"]
    assert gw.usuarios == []


def test_golpe_no_pix_libera_os_dados_para_a_devolucao(servico):
    c, _ = servico
    d = perguntar(c, mensagem="Caí em um golpe e mandei um Pix para o golpista, como recupero?")
    assert d["pode_contestar_pix"]
    assert not perguntar(c, mensagem="O que é o mínimo existencial?")["pode_contestar_pix"]


def test_comprovante_pix_devolve_o_id_fim_a_fim(servico):
    c, _ = servico
    doc = pymupdf.open()
    pagina = doc.new_page()
    linhas = ("Comprovante de Pix", "Valor: R$ 350,00", "ID da transação:", "E60746948202611201430A1b2C3d4E5f")
    for i, linha in enumerate(linhas):
        pagina.insert_text((40, 60 + 20 * i), linha)
    conteudo = base64.b64encode(doc.tobytes()).decode()
    d = perguntar(
        c,
        mensagem="Mandei esse Pix e acho que é golpe",
        anexos=[{"tipo": "pdf", "nome": "pix.pdf", "mime_type": "application/pdf", "conteudo_base64": conteudo}],
    )
    assert d["verificacao"]["id_fim_a_fim"] == "E60746948202611201430A1b2C3d4E5f"


def test_a_fala_usa_o_resumo_do_texto_fixo():
    e = estado("quanto rende?")
    e.resumo_fixo = "Em 1 ano, líquido: Poupança R$ 6.193,55. É só uma simulação."
    assert compilar_resumo_falado_tts(e) == e.resumo_fixo


def _contexto_com_informal(saldo=800.0):
    return {
        "diagnostico": {
            "persona_id": "usuario",
            "renda_mensal": 1560.0,
            "minimo_existencial": 1100.0,
            "folga_disponivel": 460.0,
            "dividas_identificadas": [
                {"credor": "Seu Ze", "modalidade": "informal", "saldo": saldo, "cet_anual_pct": 791.6,
                 "parcela_mensal": 160.0},
            ],
        }
    }


def test_quem_deve_a_uma_pessoa_recebe_a_orientacao_com_a_lei():
    titulos, texto, citacoes, _ = montar("O que eu pago primeiro?", ["dividas"], _contexto_com_informal())

    assert titulos == ["EMPRÉSTIMO COM PESSOA"]
    for trecho in ("fora da ordem de pagamento", "crime de usura", "Defensoria Pública", "190", "Não enfrente"):
        assert trecho in texto, trecho
    assert fontes(citacoes) == ["lei-1521"]


@pytest.mark.parametrize(
    ("consulta", "intencoes", "saldo"),
    [
        ("O agiota está me cobrando, o que eu faço?", ["dividas"], 800.0),
        ("O que eu pago primeiro?", ["dividas"], 0.0),
        ("Quanto rende a poupança?", [], 800.0),
    ],
)
def test_a_orientacao_nao_aparece_fora_de_hora(consulta, intencoes, saldo):
    titulos, *_ = montar(consulta, intencoes, _contexto_com_informal(saldo))

    assert "EMPRÉSTIMO COM PESSOA" not in titulos


def test_quem_avisa_que_vai_mandar_o_extrato_aprende_onde():
    titulos, texto, citacoes, falado = montar("Meu dinheiro tá sumindo. Vou mandar a foto do extrato.")

    assert titulos == ["COMO ENVIAR O EXTRATO"] and citacoes == []
    assert "tela Início" in texto and "várias de uma vez" in falado


@pytest.mark.parametrize("consulta", ["Quanto gastei no extrato?", "Vou mandar dinheiro para minha mãe."])
def test_outras_frases_nao_ensinam_a_mandar_extrato(consulta):
    assert montar(consulta) == ([], "", [], "")


@pytest.mark.parametrize(
    "consulta",
    [
        "Paguei R$ 389 no Pix num tênis há 2 dias e a loja sumiu. O que faço?",
        "Fiz o Pix pra uma loja do Instagram e o perfil me bloqueou",
        "Caí num golpe de uma loja falsa",
    ],
)
def test_quem_pagou_uma_loja_que_sumiu_recebe_o_que_fazer_sem_julgamento(consulta):
    titulos, texto, citacoes, _ = montar(consulta, ["fraude"])
    assert titulos == ["A LOJA ERA FALSA"]
    assert "CDC, art. 49" in texto and "Contar em casa é escolha sua" in texto
    assert fontes(citacoes) == ["cdc"]


@pytest.mark.parametrize(
    "consulta",
    [
        "Paguei uma taxa VIP para liberar o saque de uma tarefa de curtir vídeos",
        "Me chamaram para uma tarefa paga no WhatsApp. É confiável?",
    ],
)
def test_tarefa_paga_e_explicada(consulta):
    titulos, texto, *_ = montar(consulta, ["fraude"])
    assert titulos == ["TAREFA PAGA É GOLPE"] and "Pagar para começar a ganhar é golpe" in texto


@pytest.mark.parametrize(
    "consulta",
    [
        "Paguei a fatura do cartão e o limite sumiu do aplicativo",
        "Como saber se uma loja é falsa antes de pagar?",
        "Paguei o curso e as aulas são ótimas",
    ],
)
def test_sem_relato_de_golpe_nao_ha_secao_de_loja(consulta):
    assert "A LOJA ERA FALSA" not in montar(consulta)[0]



FOLEGO = {
    "caixa": 42500.0, "essencial": 5590.0, "parcela_do_seguro": 2500.0, "parcelas_do_seguro": 5, "meses": 9.8,
    "reavaliar_no_mes": 6, "sai_antes": 3090.0, "sai_depois": 5590.0,
}


def test_o_folego_repete_a_conta_recebida_e_marca_a_reavaliacao():
    titulos, texto, citacoes, resumo = montar("Quantos meses eu aguento sem emprego?", (), {"folego": FOLEGO})

    assert titulos == ["QUANTO TEMPO O DINHEIRO DURA"] and not citacoes
    assert "R$ 42.500,00" in texto and "5 parcelas de R$ 2.500,00" in texto and "cerca de 9,8 meses" in texto
    assert "R$ 3.090,00" in texto and "mês 6" in texto and "Saí do emprego" in texto
    assert resumo == "O seu dinheiro dura cerca de 9,8 meses, sem nenhum corte."


@pytest.mark.parametrize(
    "mudanca, trecho",
    [
        ({"parcelas_do_seguro": 0, "parcela_do_seguro": 0, "reavaliar_no_mes": None, "meses": 1.0},
         "dura cerca de 1 mês, sem nenhum corte"),
        ({"passa_do_teto": True, "meses": 120}, "dura mais de 10 anos"),
    ],
)
def test_o_folego_sem_seguro_ou_longo_demais(mudanca, trecho):
    secao, _ = secoes_fixas.folego(FolegoContexto.model_validate(FOLEGO | mudanca))

    assert trecho in " ".join(p.texto for p in secao[1])


def test_sem_dados_o_folego_diz_o_que_falta():
    titulos, texto, _, resumo = montar("Quantos meses eu aguento sem emprego?", (), {"folego_sem_dados": True})

    assert titulos == ["QUANTO TEMPO O DINHEIRO DURA"] and "aba Fôlego" in texto and not resumo


def test_a_decisao_grande_vem_com_a_mesma_regua_e_os_criterios():
    pergunta = (
        "É melhor usar a multa do FGTS para abater o financiamento, colocar na previdência que o gerente "
        "ofereceu ou entrar na franquia?"
    )

    titulos, texto, citacoes, resumo = montar(pergunta)

    assert titulos == ["COMPARE ANTES DE DECIDIR", "DE ONDE VÊM OS CRITÉRIOS"]
    assert "Primeiro, garanta o dinheiro" in texto and "60 dias" in texto and "aba Decisões" in texto
    assert "Circular de Oferta" in texto and "carregamento" in texto and "Abater o financiamento" in texto
    assert citacoes and resumo.startswith("Compare as opções")


@pytest.mark.parametrize(
    "consulta",
    [
        "Devo usar a rescisão para quitar o apartamento?",
        "Vale a pena entrar numa franquia com o dinheiro da demissão?",
        "Quito o financiamento ou abro um negócio?",
    ],
)
def test_duas_opcoes_ou_o_dinheiro_da_saida_pedem_comparacao(consulta):
    assert secoes_fixas.comparacao_de_decisoes(consulta)


@pytest.mark.parametrize(
    "consulta",
    [
        "Posso usar a multa do FGTS para amortizar o financiamento?",
        "Como funciona a previdência social ou o INSS?",
        "Vale a pena quitar o financiamento?",
        "Devo pagar a franquia do seguro do carro com a rescisão?",
        "A rescisão paga previdência?",
    ],
)
def test_perguntas_sobre_regra_seguem_sem_a_comparacao(consulta):
    assert secoes_fixas.comparacao_de_decisoes(consulta) is None


def test_em_crise_nao_ha_comparacao_de_decisoes():
    consulta = "Quero me matar, devo colocar a rescisão na franquia ou na previdência?"

    titulos, *_ = montar(consulta, ("crise",), {"folego": FOLEGO})

    assert "COMPARE ANTES DE DECIDIR" not in titulos and "QUANTO TEMPO O DINHEIRO DURA" not in titulos


# --- Persona 10: cuidar de uma pessoa idosa --------------------------------------------------------------

DESCONTOS = {
    "de": "Dona Lurdes", "mensal": 137.5, "total": 1100.0, "meses": 8,
    "itens": [
        {"descricao": "RESERVA DE MARGEM RMC BANCO AZUL", "valor": 92.5, "meses": 8, "total": 740.0},
        {"descricao": "CONTRIBUICAO ASSOCIATIVA", "valor": 45.0, "meses": 8, "total": 360.0},
    ],
}


def test_os_descontos_do_beneficio_vem_com_os_passos_e_as_fontes_do_inss():
    consulta = "Descobri descontos no benefício da minha mãe que ninguém pediu. O que faço?"

    titulos, texto, citacoes, resumo = montar(consulta, (), {"descontos": DESCONTOS})

    assert titulos == ["DESCONTOS NO BENEFÍCIO"]
    assert "Na conta de Dona Lurdes, repetem-se por 8 meses" in texto
    assert "RESERVA DE MARGEM RMC BANCO AZUL (R$ 92,50) e CONTRIBUICAO ASSOCIATIVA (R$ 45,00)" in texto
    assert "Somam R$ 137,50 por mês e R$ 1.100,00 até agora" in texto
    assert "quem sabe se foi autorizado é a titular" in texto
    for passo in ("Meu INSS", "135", "cancelamento", "cópia do contrato", "bloqueie o benefício", "consumidor.gov.br"):
        assert passo.lower() in texto.lower()
    assert set(fontes(citacoes)) == {"inss-consignacao", "inss-bloqueio-consignado"}
    assert "R$ 137,50 por mês" in resumo


def test_sem_numeros_os_descontos_ainda_trazem_os_passos():
    titulos, texto, _, resumo = montar("Vi um desconto na minha pensão que não reconheço")

    assert titulos == ["DESCONTOS NO BENEFÍCIO"] and "repetem-se" not in texto and "Meu INSS" in texto
    assert "135" in resumo


@pytest.mark.parametrize(
    "consulta",
    ["Tem desconto na loja de roupas?", "Quanto é o desconto do boleto pago antes do vencimento?", "Meu benefício atrasou"],
)
def test_desconto_ou_beneficio_sozinhos_nao_abrem_a_secao(consulta):
    assert not montar(consulta)[0]


def test_ligacao_do_falso_inss_e_golpe_e_a_resposta_e_curta_e_calma():
    consulta = "Ligaram do INSS dizendo que minha pensão vai ser cortada se eu não fizer um Pix. É verdade?"

    titulos, texto, citacoes, resumo = montar(consulta)

    assert titulos == ["NÃO FAÇA O PIX"]
    assert texto.startswith("- É golpe. Desligue o telefone agora e não faça nenhum Pix.")
    assert "ligue você mesma para o 135" in texto and "senha do Gov.br" in texto and "MED" in texto
    assert "Combinem em família uma palavra" in texto, "sem palavra combinada, ensina a combinar"
    assert set(fontes(citacoes)) == {"inss-consignacao", "bcb-142"}
    assert resumo == "É golpe. Desligue o telefone e não faça nenhum Pix. Para conferir, ligue você mesma para o 135."


def test_com_a_palavra_da_familia_a_resposta_manda_pedir_por_ela_e_traz_a_dica():
    consulta = "Ligaram do INSS dizendo que minha pensão vai ser cortada se eu não fizer um Pix"

    _, texto, _, _ = montar(consulta, (), {"palavra_da_familia": {"combinada": True, "dica": "o cachorro da vovó"}})

    assert "Peça a palavra que a família combinou" in texto and "“o cachorro da vovó”" in texto
    assert "Combinem em família" not in texto


def test_pedido_urgente_em_nome_de_alguem_manda_desligar_e_ligar_de_volta():
    consulta = "Uma moça ligou dizendo que é minha filha e pediu um Pix urgente. O que eu faço?"

    titulos, texto, _, resumo = montar(consulta, (), {"palavra_da_familia": {"combinada": True}})

    assert titulos == ["NÃO FAÇA O PIX"] and texto.startswith("- Pare. Não faça o Pix agora")
    assert "Peça a palavra" in texto and "ligue de volta para o número que você já tem" in texto
    assert "falsa" not in texto and resumo.startswith("Pare.")


@pytest.mark.parametrize(
    "consulta",
    [
        "Quero fazer um Pix hoje para pagar o mercado",
        "Meu filho pediu um Pix de R$ 20 para o lanche",
        "Recebi uma mensagem do banco sobre minha fatura",
        "O INSS depositou minha aposentadoria hoje",
    ],
)
def test_conversa_comum_sobre_pix_ou_inss_nao_vira_alerta_de_golpe(consulta):
    assert not montar(consulta)[0]


CUIDADO = {
    "total": 4650.0, "media_mensal": 1550.0, "meses": 3, "lancamentos": 9,
    "por_mes": [{"mes": "2026-09", "total": 1550.0}, {"mes": "2026-10", "total": 1550.0}, {"mes": "2026-11", "total": 1550.0}],
}


def test_o_custo_do_cuidado_soma_o_que_foi_marcado_e_mostra_o_que_o_sus_pode_cobrir():
    consulta = "Quanto custa cuidar da minha mãe e como eu saio do parcelamento do cartão?"

    titulos, texto, citacoes, resumo = montar(consulta, (), {"cuidado": CUIDADO, "antecipacao": ANTECIPACAO})

    assert titulos == ["QUANTO CUSTA CUIDAR", "SAIR DO PARCELAMENTO"]
    assert "Você marcou 9 lançamentos" in texto and "R$ 4.650,00 em 3 meses" in texto
    assert "média de R$ 1.550,00 por mês (set/2026: R$ 1.550,00, out/2026: R$ 1.550,00 e nov/2026: R$ 1.550,00)" in texto
    assert "Componente Especializado da Assistência Farmacêutica (CEAF)" in texto and "donepezila" in texto
    assert "confirme na Secretaria de Saúde do seu estado" in texto
    assert "atenção psicossocial" in texto and "CRAS" in texto
    assert {"sus-alzheimer", "sus-ceaf-faq", "cdc"} <= set(fontes(citacoes))
    assert resumo.startswith("Antecipando, você economiza R$ 1.830,00")


def test_sem_marcas_o_custo_do_cuidado_diz_como_marcar_e_ainda_traz_o_sus():
    titulos, texto, citacoes, resumo = montar(
        "Quanto custa cuidar da minha mãe?", (), {"cuidado_sem_marcas": True}
    )

    assert titulos == ["QUANTO CUSTA CUIDAR"] and "aba Custos" in texto and "CEAF" in texto
    assert "sus-ceaf-faq" in fontes(citacoes) and "marque no extrato" in resumo


def test_a_antecipacao_compara_a_parcela_com_o_pagamento_a_mais_e_cita_o_cdc():
    titulos, texto, citacoes, _ = montar(
        "Posso antecipar as parcelas?", (), {"antecipacao": ANTECIPACAO}
    )

    assert titulos == ["SAIR DO PARCELAMENTO"]
    assert "parcela de R$ 690,00" in texto and "saldo de R$ 5.200,00" in texto and "8,00% ao mês" in texto
    assert "termina em 12 meses, com R$ 3.080,00 de juros" in texto
    assert "Com R$ 310,00 a mais por mês e R$ 1.100,00 de uma vez, termina em 6 meses" in texto
    assert "R$ 1.830,00 de juros a menos e 6 meses antes" in texto
    assert "só entra quando o dinheiro estiver na sua conta" in texto
    assert fontes(citacoes) == ["cdc"] and "art. 52, § 2º" in texto


def test_sem_dinheiro_a_mais_a_antecipacao_mostra_o_efeito_de_cada_cem_reais():
    sem_extra = ANTECIPACAO | {"com_antecipacao": None, "extra_mensal": 0.0, "valor_unico": 0.0,
                               "economia_juros": None, "meses_a_menos": None}

    _, texto, _, _ = montar("Como saio do parcelamento?", (), {"antecipacao": sem_extra})

    assert "Cada R$ 100,00 a mais por mês levariam a dívida a 11 meses e poupariam R$ 380,00 de juros" in texto
    assert "Me diga quanto vai sobrar" in texto


def test_sem_divida_cadastrada_a_antecipacao_pede_o_cadastro():
    titulos, texto, _, _ = montar("Como saio do parcelamento?", (), {"antecipacao_sem_divida": True})

    assert titulos == ["SAIR DO PARCELAMENTO"] and "Abra Dívidas" in texto


@pytest.mark.parametrize(
    "consulta",
    [
        "Quero acompanhar a conta da minha mãe com ela sabendo, como faço do jeito certo?",
        "Preciso de procuração ou curatela para cuidar do dinheiro do meu pai?",
        "O que é tomada de decisão apoiada?",
    ],
)
def test_acompanhar_a_conta_de_um_parente_cita_a_tomada_de_decisao_apoiada(consulta):
    titulos, texto, citacoes, _ = montar(consulta)

    assert titulos == ["ACOMPANHAR A CONTA DE QUEM VOCÊ CUIDA"]
    assert "art. 1.783-A" in texto and "só pode ler" in texto
    assert fontes(citacoes) == ["codigo-civil"]


@pytest.mark.parametrize("consulta", ["Quanto custa cuidar da minha mãe?", "Qual a conta de luz do mês?"])
def test_outras_perguntas_nao_abrem_a_tomada_de_decisao_apoiada(consulta):
    assert "ACOMPANHAR A CONTA DE QUEM VOCÊ CUIDA" not in montar(consulta)[0]


def test_o_cansaco_de_quem_cuida_recebe_acolhimento_e_rede_de_apoio_sem_dizer_que_e_fraqueza():
    titulos, texto, citacoes, _ = montar("Estou esgotada cuidando da minha mãe, o que posso fazer?")

    assert titulos == ["QUEM CUIDA TAMBÉM PRECISA DE CUIDADO"]
    assert "pedir ajuda não é fraqueza" in texto and "CRAS" in texto and "Melhor em Casa" in texto
    assert set(fontes(citacoes)) == {"sus-alzheimer"}


def test_o_apoio_a_quem_cuida_vale_mesmo_em_crise():
    titulos, *_ = montar("Estou esgotada, não aguento mais cuidar da minha mãe", ("crise",))

    assert titulos == ["QUEM CUIDA TAMBÉM PRECISA DE CUIDADO"]


@pytest.mark.parametrize("consulta", ["Estou cansada do trabalho", "Cuidar do cachorro me cansa"])
def test_cansaco_sem_cuidar_de_alguem_nao_abre_o_apoio(consulta):
    assert not montar(consulta)[0]


def test_o_protocolo_de_crise_de_quem_cuida_nao_manda_para_grupos_de_jogo():
    from pandora_rag.agents.specialists import BLOCO_PROTOCOLO_CRISE, bloco_de_crise

    cuidadora = bloco_de_crise("Estou esgotada cuidando da minha mãe")

    assert "188" in cuidadora and "Jogadores" not in cuidadora and "CAPS AD" not in cuidadora
    assert bloco_de_crise("Perdi tudo nas apostas, estou esgotada de cuidar da minha mãe") == BLOCO_PROTOCOLO_CRISE
    assert bloco_de_crise("Não consigo parar de apostar") == BLOCO_PROTOCOLO_CRISE


def test_o_contexto_do_cuidado_que_a_api_envia_e_entendido_inteiro():
    """O arquivo é gerado e conferido pelos testes da API (`test_conversa_cuidado.py`)."""
    corpo = json.loads((Path(__file__).parent / "fixtures" / "contexto_cuidado_api.json").read_text(encoding="utf-8"))
    contexto = ContextoPessoa.model_validate(corpo)

    # Nenhum campo enviado pode ser ignorado em silêncio.
    assert contexto.model_dump(mode="json", exclude_unset=True) == corpo
    assert contexto.cuidado.media_mensal == 1550.0 and contexto.descontos.total == 1100.0
    assert contexto.palavra_da_familia.combinada and contexto.antecipacao.meses_a_menos == 7


GASTOS = {
    "meses": ["2026-09", "2026-10", "2026-11"],
    "total_medio": 2450.0,
    "categorias": [
        {"nome": "Fatura do cartão, sem o detalhe das compras", "media_mensal": 1300.0},
        {"nome": "Alimentação", "media_mensal": 600.0, "essencial": 600.0},
        {"nome": "Transporte", "media_mensal": 250.0},
    ],
}


def test_os_maiores_gastos_repetem_a_conta_da_api_sem_buscar_lei():
    """Caso real: "qual o meu pricinpal gasto?" voltava "Sem fonte suficiente"."""
    titulos, texto, citacoes, resumo = montar("qual o meu pricinpal gasto?", (), {"gastos": GASTOS})

    assert titulos == ["PARA ONDE VAI O SEU DINHEIRO"] and not citacoes
    assert "fatura do cartão, sem o detalhe das compras: R$ 1.300,00 por mês, 53% de tudo" in texto
    assert "alimentação (R$ 600,00) e transporte (R$ 250,00)" in texto
    assert "R$ 2.450,00 por mês" in texto and "Envie a fatura" in texto and "Raio-X" in texto
    assert resumo.startswith("O seu maior gasto é fatura do cartão")


def test_sem_extrato_os_maiores_gastos_dizem_o_que_falta():
    titulos, texto, citacoes, _ = montar("Onde eu mais gasto?", (), {"gastos_sem_dados": True})

    assert titulos == ["PARA ONDE VAI O SEU DINHEIRO"] and "Enviar extrato" in texto and not citacoes
