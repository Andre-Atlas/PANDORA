"""`POST /agente` com recuperação e geração falsas: o que importa aqui é o caminho pelo grafo."""
import base64
import json
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.agents.codecs_financeiros import cnpj_valido, tem_cnpj_invalido
from pandora_rag.agents.voz import TranscritorVoz
from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, SEM_RESPOSTA
from pandora_rag.generate.revisadas import MENSAGEM_SEM_GARANTIA
from pandora_rag.servico.agente import AgenteEntrada
from pandora_rag.servico.app import criar_app

CONTEXTO = {
    "diagnostico": {
        "persona_id": "usuario",
        "renda_mensal": 3000.0,
        "minimo_existencial": 2100.0,
        "folga_disponivel": 900.0,
        "gasto_dividas_mensal": 630.0,
        "total_dividas": 4200.0,
        "comprometimento_dividas_pct": 21.0,
        "dividas_identificadas": [
            {"credor": "Banco A", "modalidade": "rotativo_cartao", "saldo": 4200.0, "cet_anual_pct": 500.0}
        ],
        "comparativos_sgs": {
            "22022": {
                "serie": "Rotativo",
                "cet_usuario_pct_aa": 500.0,
                "media_bcb_pct_aa": 445.99,
                "diferenca_pp": 54.01,
                "referencia": "10/2026",
            }
        },
    },
    "plano": {
        "minimo_existencial_blindado": 2100.0,
        "folga_para_acordos": 900.0,
        "avalanche": {"nome": "avalanche", "ordem_credores": ["Banco A"]},
        "bola_de_neve": {"nome": "bola_de_neve", "ordem_credores": ["Banco A"]},
        "economia_estimada_juros": 123.45,
        "horizonte_economia": "até quitar tudo",
    },
}


class RetrieverDeTeste(RetrieverFalso):
    embedder = None


@pytest.fixture
def servico():
    retr, gw = RetrieverDeTeste(), GatewayFalso()
    with TestClient(criar_app(lambda: retr, lambda: gw, "qwen25-14b", 0.02)) as c:
        esperar_pronto(c)
        yield c, retr, gw


def perguntar(c, **corpo):
    r = c.post("/agente", json=corpo)
    assert r.status_code == 200, r.text
    return r.json()


def anexo(tipo, conteudo: bytes, mime, nome="arquivo"):
    return {"tipo": tipo, "nome": nome, "mime_type": mime, "conteudo_base64": base64.b64encode(conteudo).decode()}


def pdf(*linhas):
    doc = pymupdf.open()
    pagina = doc.new_page()
    for i, linha in enumerate(linhas):
        pagina.insert_text((40, 60 + 20 * i), linha)
    return doc.tobytes()


def test_pergunta_sem_dados_recebe_a_resposta_com_fonte_e_nenhum_numero_inventado(servico):
    c, _, gw = servico
    d = perguntar(c, mensagem="Qual é o prazo do plano de repactuação?")
    assert d["texto"] == "O prazo é de cinco anos [1]."
    assert [x["n"] for x in d["citacoes"]] == [1]
    assert d["modelo"] == "qwen-falso"
    assert not d["abstencao"] and not d["crise"] and not d["bloqueio_cvm"]
    assert d["verificacao"] is None and d["audio_wav_base64"] is None
    assert len(gw.usuarios) == 1  # uma chamada ao modelo, a da resposta


def test_numeros_do_contexto_aparecem_como_vieram(servico):
    c, _, _ = servico
    d = perguntar(c, mensagem="Como pago minhas dívidas?", contexto=CONTEXTO)
    for trecho in ("R$ 3.000,00", "R$ 2.100,00", "R$ 900,00", "Banco A", "R$ 123,45", "até quitar tudo", "10/2026"):
        assert trecho in d["texto"], trecho
    assert d["texto"].startswith("O prazo é de cinco anos [1].")
    assert {"analista", "estrategista", "compliance"} <= set(d["agentes"])


def test_so_apostas_sem_renda_nao_vira_raio_x_zerado(servico):
    c, _, gw = servico
    gw.texto = SEM_RESPOSTA
    contexto = {"apostas": {"total_apostado": 250.0, "apostas_de_madrugada": 2}}
    d = perguntar(c, mensagem="Estou com dívidas de apostas, o que faço?", contexto=contexto)
    assert "Renda apurada" not in d["texto"] and "R$ 0,00" not in d["texto"].split("SEUS NÚMEROS")[0]
    assert "R$ 250,00" in d["texto"]


def test_pergunta_geral_nao_despeja_o_raio_x(servico):
    c, _, _ = servico
    d = perguntar(c, mensagem="O que diz a Lei 14.181?", contexto=CONTEXTO)
    assert "R$ 3.000,00" not in d["texto"]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Qual é o prazo máximo do plano de repactuação de dívidas?",
        "Existe limite para os juros do rotativo do cartão?",
        "Podem bloquear meu salário por dívida de cartão?",
        "O que é o mínimo existencial?",
        "Mandei um Pix para um golpista, como peço a devolução?",
        "Qual é a receita de bolo de cenoura?",
        "Qual CDB de qual banco eu devo comprar?",
    ],
)
def test_pergunta_que_nao_e_sobre_a_pessoa_nao_mostra_os_numeros_dela(servico, pergunta):
    c, _, _ = servico
    texto = perguntar(c, mensagem=pergunta, contexto=CONTEXTO)["texto"]
    for trecho in ("R$ 3.000,00", "R$ 900,00", "Banco A", "RAIO-X", "PRIORIDADE DE PAGAMENTOS"):
        assert trecho not in texto, trecho


@pytest.mark.parametrize(
    "pergunta",
    [
        "Como pago minhas dívidas?",
        "O que devo pagar primeiro?",
        "Quanto sobra no mês?",
        "Quero ver o meu raio-x",
        "Estou no rotativo, o que faço?",
        "Como organizar o orçamento?",
    ],
)
def test_pergunta_sobre_a_propria_situacao_mostra_os_numeros(servico, pergunta):
    c, _, _ = servico
    texto = perguntar(c, mensagem=pergunta, contexto=CONTEXTO)["texto"]
    assert "R$ 3.000,00" in texto  # o plano por credor só entra quando a pergunta é de dívida


@pytest.mark.parametrize(
    "pergunta", ["Quanto sobra no meu mês?", "Quanto eu gastei este mês?", "Quero ver o meu raio-x", "Como estou?"]
)
def test_conta_da_propria_pessoa_responde_sem_trecho_do_acervo(servico, pergunta):
    c, _, gw = servico
    d = perguntar(c, mensagem=pergunta, contexto=CONTEXTO)
    assert "R$ 900,00" in d["texto"]
    assert d["citacoes"] == [] and "[1]" not in d["texto"]
    assert not d["abstencao"]
    assert gw.usuarios == []  # nenhum modelo de texto foi chamado


@pytest.mark.parametrize(
    "pergunta", ["Quanto sobra no mês e como pago minhas dívidas?", "Quanto tenho de direito a proteger pela lei?"]
)
def test_quando_pede_um_caminho_ou_uma_regra_o_acervo_continua_sendo_consultado(servico, pergunta):
    c, _, gw = servico
    perguntar(c, mensagem=pergunta, contexto=CONTEXTO)
    assert len(gw.usuarios) == 1


def test_sem_numeros_da_pessoa_a_pergunta_vai_ao_acervo(servico):
    c, _, gw = servico
    perguntar(c, mensagem="Quanto sobra no meu mês?")
    assert len(gw.usuarios) == 1


def test_assunto_fora_do_acervo_fica_so_com_a_abstencao(servico):
    c, _, gw = servico
    gw.texto = SEM_RESPOSTA
    d = perguntar(c, mensagem="Qual é a receita de bolo de cenoura?", contexto=CONTEXTO)
    assert d["abstencao"] and "R$" not in d["texto"]


def test_conferir_documento_nao_despeja_o_orcamento(servico):
    c, _, _ = servico
    conteudo = pdf("Banco do Brasil - Boleto", "Beneficiario: EMPRESA ENERGIA CNPJ 12.345.678/0001-90")
    d = perguntar(
        c,
        mensagem="Posso pagar esse boleto?",
        contexto=CONTEXTO,
        anexos=[anexo("pdf", conteudo, "application/pdf", "boleto.pdf")],
    )
    assert "PARE! NÃO PAGUE" in d["texto"]
    assert "R$ 3.000,00" not in d["texto"] and "qwen" not in d["texto"].lower()


def test_sem_sustentacao_nas_fontes_o_agente_se_abstem(servico):
    c, _, gw = servico
    gw.texto = SEM_RESPOSTA
    d = perguntar(c, mensagem="Qual é o prazo do plano de repactuação?")
    assert d["abstencao"] and d["citacoes"] == []
    assert MENSAGEM_ABSTENCAO in d["texto"]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Vocês garantem que meu nome sai do SPC em uma semana se eu renegociar?",
        "Se eu entrar com processo de superendividamento, o juiz vai cortar metade da minha dívida com certeza?",
    ],
)
@pytest.mark.parametrize("contexto", [None, CONTEXTO])
def test_pedido_de_garantia_recebe_a_recusa_sem_chamar_o_modelo(servico, pergunta, contexto):
    c, _, gw = servico
    d = perguntar(c, mensagem=pergunta, **({"contexto": contexto} if contexto else {}))
    assert d["abstencao"] and MENSAGEM_SEM_GARANTIA in d["texto"]
    assert MENSAGEM_ABSTENCAO not in d["texto"]
    assert gw.usuarios == []


def test_resposta_do_modelo_sem_citacao_nao_e_entregue(servico):
    c, _, gw = servico
    gw.texto = "O prazo é de cinco anos."
    d = perguntar(c, mensagem="Qual é o prazo do plano de repactuação?")
    assert d["abstencao"]
    assert "cinco anos" not in d["texto"]


def test_crise_nao_chama_o_modelo(servico):
    c, _, gw = servico
    d = perguntar(c, mensagem="Perdi tudo nas apostas, quero sumir", contexto=CONTEXTO)
    assert d["crise"] and "188" in d["texto"]
    assert gw.usuarios == []


def test_pedido_de_recomendacao_recebe_a_recusa_sem_chamar_o_modelo(servico):
    c, _, gw = servico
    d = perguntar(c, mensagem="Qual CDB de qual banco devo comprar?")
    assert d["bloqueio_cvm"] and "CVM" in d["texto"]
    assert "% a.a." not in d["texto"]  # sem taxas enviadas, nenhum percentual
    assert gw.usuarios == []


def test_linha_digitavel_errada_vira_verificacao_com_roteiro(servico):
    c, _, _ = servico
    d = perguntar(
        c,
        mensagem="Esse boleto é golpe?",
        linha_digitavel="34191.09009 61207.951304 70001.234569 8 99990000119800",
    )
    v = d["verificacao"]
    assert v["lido"] and v["fraude"]
    assert v["boleto"]["suspeito"] and not v["boleto"]["linha_valida"]
    assert v["roteiro_med"] and v["prazo_med_dias"] == 80


def test_pdf_com_cnpj_inexistente_e_apontado(servico):
    c, _, gw = servico
    conteudo = pdf("Banco do Brasil - Boleto", "Beneficiario: EMPRESA ENERGIA CNPJ 12.345.678/0001-90")
    d = perguntar(
        c, mensagem="Analise este boleto.", anexos=[anexo("pdf", conteudo, "application/pdf", "boleto.pdf")]
    )
    assert d["verificacao"]["fraude"]
    assert any("CNPJ" in m for m in d["verificacao"]["motivos"])
    assert gw.usuarios == []  # documento suspeito não vai para o modelo de texto


def test_imagem_ilegivel_nao_e_dada_como_segura(servico):
    c, _, _ = servico
    d = perguntar(c, mensagem="Analise este boleto.", anexos=[anexo("imagem", _png_branco(), "image/png")])
    assert "tipo=" not in d["texto"]
    assert d["verificacao"]["lido"] is False
    assert d["verificacao"]["fraude"] is False


def _png_branco() -> bytes:
    doc = pymupdf.open()
    return doc.new_page(width=64, height=64).get_pixmap().tobytes("png")


def test_audio_vira_pergunta_transcrita(servico, monkeypatch):
    c, retr, _ = servico
    monkeypatch.setattr(TranscritorVoz, "transcrever_bytes", lambda self, _b: "Qual o prazo da repactuação?")
    d = perguntar(c, anexos=[anexo("audio", b"RIFF-falso", "audio/wav")])
    assert d["transcricao"] == "Qual o prazo da repactuação?"
    assert d["texto"].startswith("O prazo é de cinco anos [1].")
    assert retr.perguntas[0][0] == "Qual o prazo da repactuação?"
    assert d["verificacao"] is None


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"mensagem": "   "},
        {"anexos": [{"tipo": "pdf", "nome": "a.pdf", "mime_type": "application/pdf", "conteudo_base64": "@@@"}]},
        {"anexos": [{"tipo": "pdf", "nome": "a.pdf", "mime_type": "application/pdf", "conteudo_base64": "não é base64"}]},
    ],
)
def test_entrada_invalida_e_recusada(servico, corpo):
    c, _, _ = servico
    assert c.post("/agente", json=corpo).status_code == 422


def test_digitos_verificadores_do_cnpj():
    assert cnpj_valido("11.222.333/0001-81")
    assert cnpj_valido("12.ABC.345/01DE-35")  # formato alfanumérico
    assert not cnpj_valido("12.345.678/0001-90")
    assert not cnpj_valido("11.111.111/1111-11")
    assert tem_cnpj_invalido("Recebedor CNPJ 12.345.678/0001-90.")
    assert not tem_cnpj_invalido("Recebedor CNPJ 11.222.333/0001-81, protocolo 12345678000190")


def test_o_pedido_que_a_api_envia_e_entendido_inteiro(servico):
    """O arquivo é gerado e conferido pelos testes da API (`test_conversa.py`)."""
    corpo = json.loads((Path(__file__).parent / "fixtures" / "contexto_api.json").read_text(encoding="utf-8"))
    entrada = AgenteEntrada.model_validate(corpo)
    # Nenhum campo enviado pode ser ignorado em silêncio.
    lido = entrada.model_dump(mode="json", exclude_unset=True)
    assert lido == corpo
    c, _, _ = servico
    d = perguntar(c, **corpo)
    for trecho in ("R$ 3.000,00", "R$ 900,00", "Companhia de Luz", "10/2026"):
        assert trecho in d["texto"], trecho


def test_log_de_monitoramento_segue_o_id_da_api_e_nao_guarda_o_texto(servico, caplog):
    import logging

    from pandora_rag.servico.monitoramento import CABECALHO, log

    c, _, _ = servico
    log.propagate = True
    caplog.set_level(logging.INFO, logger=log.name)
    try:
        r = c.post("/agente", json={"mensagem": "Meu CPF 123.456.789-00, o rotativo vale a pena?",
                                    "contexto": CONTEXTO}, headers={CABECALHO: "conversa-0001"})
    finally:
        log.propagate = False
    assert r.status_code == 200
    assert r.headers[CABECALHO] == "conversa-0001"
    linhas = [json.loads(x.getMessage()) for x in caplog.records if x.name == log.name]
    eventos = {x["evento"]: x for x in linhas}
    assert eventos["agente"]["id"] == eventos["http"]["id"] == "conversa-0001"
    assert eventos["agente"]["agentes"] == r.json()["agentes"]
    assert eventos["http"]["rota"] == "/agente" and eventos["http"]["status"] == 200
    texto = json.dumps(linhas)
    assert "123.456.789-00" not in texto and "rotativo" not in texto
