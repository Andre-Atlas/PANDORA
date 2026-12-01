"""Textos fixos que acompanham a crise, a trava da CVM, a promessa de ganho e a simulação."""
import base64
import re
from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.agents import secoes_fixas
from pandora_rag.agents.models import (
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


def _acervo():
    """Um registro por trecho que os textos fixos citam."""
    todas = [
        *secoes_fixas._PROTECAO_DAS_APOSTAS[1],
        *secoes_fixas._CRITERIOS_DE_INVESTIMENTO[1],
        *secoes_fixas._EMPRESTIMO_INFORMAL[1],
        *secoes_fixas._LOJA_FALSA[1],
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
