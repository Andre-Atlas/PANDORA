"""Conversa pelos agentes: o contexto que sai da API, anexos, voz e conferência de documentos."""

from __future__ import annotations

import base64
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from pandora_api.adaptadores.rag.contexto import contexto_para_o_rag
from pandora_api.adaptadores.rag.http import AssistenteHttp, pedido_para_o_rag
from pandora_api.aplicacao.chat import MENSAGEM_CRISE, PEDIDO_DE_VERIFICACAO
from pandora_api.dominio.apostas import resumir
from pandora_api.dominio.conversa import (
    TAMANHO_MAXIMO_DO_ANEXO,
    ContextoDaPessoa,
    SimulacaoPedida,
    TipoDeAnexo,
    Verificacao,
    identificar_anexo,
)
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida, Serie, analisar
from pandora_api.dominio.erros import ArquivoGrandeDemais, AssistenteIndisponivel, RespostaInvalida
from pandora_api.dominio.folego import Situacao, calcular
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.pedido_de_simulacao import pedido_de_simulacao
from pandora_api.dominio.plano import Metodo, montar_plano
from pandora_api.dominio.reserva import simular_reserva
from pandora_api.dominio.transacao import Categoria, FormaPagamento, OrigemCategoria, Transacao
from pandora_api.portas.assistente import PedidoDeConversa, RespostaElpis

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
WEBM = b"\x1a\x45\xdf\xa3" + b"0" * 40
CONTRATO = Path(__file__).resolve().parents[3] / "services" / "rag" / "tests" / "fixtures" / "contexto_api.json"
LINHA = "34191.09008 61207.951309 70001.234560 8 99990000119800"


def consentir(cliente):
    cliente.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})


def com_dados(cliente):
    consentir(cliente)
    r = cliente.patch("/perfil", json={"renda_mensal_centavos": 300_000, "gasto_essencial_centavos": 210_000})
    assert r.status_code == 200, r.text
    r = cliente.post(
        "/dividas",
        json={
            "credor": "Banco A",
            "modalidade": "rotativo_cartao",
            "saldo_centavos": 420_000,
            "cet_anual": "500",
            "parcela_mensal_centavos": 30_000,
        },
    )
    assert r.status_code == 201, r.text


# --- o que sai sobre a pessoa ------------------------------------------------


def test_sem_consentimento_so_vao_as_taxas_publicas(autenticado, assistente):
    autenticado.post("/chat", json={"pergunta": "Como pago minhas dívidas?"})
    contexto = assistente.pedidos[0].contexto
    assert {s.codigo for s in contexto.taxas} == {"432", "12", "22022", "25467"}
    assert contexto.orcamento is None and contexto.dividas == () and contexto.apostas is None


def test_com_consentimento_vao_os_numeros_dos_motores(autenticado, assistente):
    com_dados(autenticado)
    plano = autenticado.post("/plano", json={"metodo": "avalanche"}).json()

    autenticado.post("/chat", json={"pergunta": "Como pago minhas dívidas?"})

    contexto = assistente.pedidos[0].contexto
    assert contexto.orcamento.renda_centavos == 300_000
    assert contexto.orcamento.folga_centavos == plano["folga_mensal_centavos"] == 90_000
    assert [a.divida.credor for a in contexto.dividas] == ["Banco A"]
    assert contexto.avalanche.metodo == Metodo.AVALANCHE and contexto.bola_de_neve.metodo == Metodo.BOLA_DE_NEVE
    assert contexto.apostas is None  # sem lançamentos, não se afirma "nenhuma aposta"


def test_consentimento_revogado_para_de_mandar_os_dados(autenticado, assistente):
    com_dados(autenticado)
    for c in autenticado.get("/consentimentos").json():
        assert autenticado.post(f"/consentimentos/{c['id']}/revogacao").status_code == 200
    autenticado.post("/chat", json={"pergunta": "Como pago minhas dívidas?"})
    assert assistente.pedidos[0].contexto.orcamento is None and assistente.pedidos[0].contexto.dividas == ()


def test_uma_parte_que_falha_nao_derruba_a_conversa(autenticado, assistente, taxas):
    com_dados(autenticado)

    def quebrar(codigos):
        raise RuntimeError("Banco A deve 420000")

    taxas.ultimas = quebrar
    r = autenticado.post("/chat", json={"pergunta": "Como pago minhas dívidas?"})
    contexto = assistente.pedidos[0].contexto
    assert r.status_code == 200 and contexto.orcamento is not None
    assert contexto.taxas == () and contexto.dividas == () and contexto.avalanche is None


# --- anexos e voz ------------------------------------------------------------


def test_anexo_vai_com_o_tipo_lido_do_conteudo(autenticado, assistente):
    r = autenticado.post(
        "/chat/anexos",
        files={"arquivo": ("print.pdf", PNG, "application/pdf")},
        data={"pergunta": "Isso é golpe?", "gerar_audio": "true"},
    )
    assert r.status_code == 200, r.text
    (pedido,) = assistente.pedidos
    assert (pedido.anexo.tipo, pedido.anexo.mime_type) == (TipoDeAnexo.IMAGEM, "image/png")
    assert pedido.mensagem == "Isso é golpe?" and pedido.gerar_audio


def test_audio_sozinho_vale_como_pergunta(autenticado, assistente):
    assistente.resposta = RespostaElpis(
        "Até cinco anos [1].", False, "falso", transcricao="qual o prazo", audio_wav=b"RIFF"
    )
    d = autenticado.post("/chat/anexos", files={"arquivo": ("voz.webm", WEBM, "audio/webm")}).json()
    assert d["transcricao"] == "qual o prazo" and base64.b64decode(d["audio_wav_base64"]) == b"RIFF"
    assert assistente.pedidos[0].anexo.tipo == TipoDeAnexo.AUDIO


def test_crise_falada_acolhe_mesmo_se_o_rag_nao_perceber(autenticado, assistente):
    assistente.resposta = RespostaElpis("Veja o plano [1].", False, "falso", transcricao="eu quero sumir")
    d = autenticado.post("/chat/anexos", files={"arquivo": ("voz.webm", WEBM, "audio/webm")}).json()
    assert d["crise"] and d["texto"] == MENSAGEM_CRISE and d["transcricao"] == "eu quero sumir"


@pytest.mark.parametrize(
    ("conteudo", "status"),
    [
        (b"MZ executavel", 422),
        (b"\x00\x00\x00\x18ftypheic" + b"0" * 20, 422),
        (b"%PDF-" + b"0" * TAMANHO_MAXIMO_DO_ANEXO, 413),
    ],
)
def test_arquivo_que_nao_vale_e_recusado_antes_do_rag(autenticado, assistente, conteudo, status):
    r = autenticado.post("/chat/anexos", files={"arquivo": ("a.bin", conteudo, "application/octet-stream")})
    assert r.status_code == status and assistente.pedidos == []


@pytest.mark.parametrize(
    ("conteudo", "mime"),
    [
        (b"%PDF-1.7", "application/pdf"),
        (b"\xff\xd8\xff\xe0", "image/jpeg"),
        (b"RIFF0000WEBPVP8 ", "image/webp"),
        (b"RIFF0000WAVEfmt ", "audio/wav"),
        (b"OggS0000", "audio/ogg"),
        (b"\x00\x00\x00\x20ftypM4A ", "audio/mp4"),
        (b"ID3\x04", "audio/mpeg"),
    ],
)
def test_formatos_reconhecidos(conteudo, mime):
    assert identificar_anexo("x", conteudo).mime_type == mime


def test_limite_do_anexo():
    with pytest.raises(ArquivoGrandeDemais):
        identificar_anexo("x", b"%PDF-" + b"0" * TAMANHO_MAXIMO_DO_ANEXO)
    with pytest.raises(RespostaInvalida):
        identificar_anexo("x", b"")


# --- conferência de documentos -----------------------------------------------


def _conferido(**mudancas) -> RespostaElpis:
    base = dict(
        lido=True,
        fraude=False,
        motivos=(),
        sinais=(),
        boleto=None,
        pix=None,
        instrucao_oculta_bloqueada=False,
        roteiro_med=("Fale com o seu banco.",),
        prazo_med_dias=80,
    )
    return RespostaElpis("Conferido.", False, "regras", verificacao=Verificacao(**{**base, **mudancas}))


@pytest.mark.parametrize(
    ("mudancas", "veredito"),
    [({}, "sem_indicios"), ({"fraude": True}, "pare"), ({"lido": False}, "nao_lido")],
)
def test_veredito_do_documento(autenticado, assistente, mudancas, veredito):
    assistente.resposta = _conferido(**mudancas)
    r = autenticado.post("/verificacoes", data={"linha_digitavel": LINHA})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["veredito"] == veredito and d["explicacao"] == "Conferido." and d["prazo_med_dias"] == 80
    (pedido,) = assistente.pedidos
    assert pedido.mensagem == PEDIDO_DE_VERIFICACAO and pedido.linha_digitavel == LINHA and pedido.contexto is None


@pytest.mark.parametrize(
    "corpo",
    [{}, {"data": {"linha_digitavel": "   "}}, {"files": {"arquivo": ("v.webm", WEBM, "audio/webm")}}],
)
def test_conferencia_pede_um_documento(autenticado, assistente, corpo):
    assert autenticado.post("/verificacoes", **corpo).status_code == 422
    assert assistente.pedidos == []


def test_conferencia_sem_veredito_do_rag_nao_vira_aval(autenticado, assistente):
    r = autenticado.post("/verificacoes", data={"linha_digitavel": LINHA})
    assert r.status_code == 503


def test_conferencia_pede_login(cliente):
    assert cliente.post("/verificacoes", data={"linha_digitavel": LINHA}).status_code == 401


# --- o formato que o RAG lê --------------------------------------------------


def _transacao(n, quando, valor, categoria, descricao) -> Transacao:
    return Transacao(
        UUID(int=100 + n), "conta", quando, valor, FormaPagamento.PIX, descricao, None, categoria,
        OrigemCategoria.MODELO, 0.9, "teste", False,
    )


def _cenario() -> ContextoDaPessoa:
    momento = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
    series = {
        "22022": Serie("22022", date(2026, 10, 1), Decimal("445.99"), "Rotativo do cartão", "a.a."),
        "25467": Serie("25467", date(2026, 10, 1), Decimal("1.77"), "Consignado INSS", "a.m."),
        "432": Serie("432", date(2026, 11, 28), Decimal("13.75"), "Meta Selic", "a.a."),
        "12": Serie("12", date(2026, 11, 28), Decimal("0.050788"), "CDI", "a.d."),
        "433": Serie("433", date(2026, 10, 1), Decimal("0.14"), "IPCA", "a.m."),
    }

    def divida(n, credor, modalidade, saldo, cet, parcela, original=None, atraso=0):
        return analisar(
            Divida(
                UUID(int=n), UUID(int=9), credor, modalidade, saldo, cet, parcela, None, original, atraso,
                OrigemDivida.MANUAL, momento, momento,
            ),
            series,
        )

    dividas = (
        divida(1, "Banco A", Modalidade.ROTATIVO_CARTAO, 420_000, Decimal("500"), 30_000, 180_000),
        divida(2, "Banco B", Modalidade.CONSIGNADO_INSS, 250_000, None, 20_000),
        divida(3, "Companhia de Luz", Modalidade.SERVICO_ESSENCIAL, 18_000, None, None, atraso=12),
    )
    orcamento = Orcamento(300_000, 210_000, ("2026-10",), False, False)
    # Salário às 9h, aposta duas horas depois e outra de madrugada; a última cai nas duas regras.
    lancamentos = [
        _transacao(1, datetime(2026, 11, 5, 12, 0, tzinfo=UTC), 300_000, Categoria.RENDA, "SALARIO"),
        _transacao(2, datetime(2026, 11, 5, 14, 0, tzinfo=UTC), -5_000, Categoria.APOSTAS_BETS, "BET"),
        _transacao(3, datetime(2026, 11, 6, 5, 0, tzinfo=UTC), -7_000, Categoria.APOSTAS_BETS, "BET"),
    ]
    apostas = resumir(lancamentos, lambda _t: None, date(2026, 9, 1), date(2026, 11, 10))
    return ContextoDaPessoa(
        orcamento,
        dividas,
        montar_plano(dividas, orcamento, Metodo.AVALANCHE),
        montar_plano(dividas, orcamento, Metodo.BOLA_DE_NEVE),
        apostas,
        tuple(series.values()),
        SimulacaoPedida(
            50_000, 100_000, (simular_reserva(50_000, 12, 100_000, series["432"], series["12"], []),)
        ),
    )


def test_o_formato_enviado_e_o_do_contrato_com_o_rag():
    """O mesmo arquivo é validado pelo RAG: mudou aqui, o teste de lá acusa se ele não entender."""
    corpo = pedido_para_o_rag(PedidoDeConversa("Como pago minhas dívidas?", _cenario()), k=3)
    texto = json.dumps(corpo, ensure_ascii=False, indent=2) + "\n"
    assert CONTRATO.read_text(encoding="utf-8") == texto


def test_valores_do_contexto_saem_em_reais_sem_refazer_contas():
    contexto = _cenario()
    d = contexto_para_o_rag(contexto)
    assert d["diagnostico"]["folga_disponivel"] == 900.0
    assert d["diagnostico"]["gasto_dividas_mensal"] == 500.0
    assert d["perfil"]["meta_reserva_6_meses"] == 12600.0 and d["perfil"]["capacidade_poupanca"] == 400.0
    assert d["plano"]["avalanche"]["ordem_credores"][0] == "Companhia de Luz"
    assert d["plano"]["alerta_teto_rotativo_lei_14690"] is True
    # Taxa não informada vai com a média do BCB, mas não entra na comparação como se fosse da pessoa.
    assert list(d["diagnostico"]["comparativos_sgs"]) == ["22022"]
    assert d["taxas"]["432"]["referencia"] == "28/11/2026" and d["taxas"]["433"]["unidade"] == "% a.m."
    assert "transacoes" not in d
    # A aposta da madrugada também veio nas 24 h do salário: conta uma vez só no valor de risco.
    assert d["apostas"] == {
        "total_apostado": 120.0,
        "premios_recebidos": 0.0,
        "renda_no_periodo": 3000.0,
        "apostas_de_madrugada": 1,
        "apostas_apos_receber": 2,
        "valor_em_horario_de_risco": 120.0,
    }


def test_contexto_vazio_nao_inventa_numero():
    assert contexto_para_o_rag(ContextoDaPessoa()) == {"taxas": {}}


def test_o_folego_vai_ao_rag_em_reais_e_sem_o_que_nao_foi_pedido():
    folego = calcular(Situacao(4_250_000, 559_000, 250_000, 5))

    d = contexto_para_o_rag(ContextoDaPessoa(folego=folego))

    assert d["folego"] == {
        "caixa": 42_500.0,
        "essencial": 5_590.0,
        "parcela_do_seguro": 2_500.0,
        "parcelas_do_seguro": 5,
        "meses": float(folego.meses),
        "passa_do_teto": folego.passa_do_teto,
        "reavaliar_no_mes": folego.reavaliar_no_mes,
        "sai_antes": d["folego"]["sai_antes"],
        "sai_depois": 5_590.0,
    }
    assert d["folego"]["sai_antes"] == 3_090.0
    assert "folego_sem_dados" not in d
    assert contexto_para_o_rag(ContextoDaPessoa(folego_sem_dados=True))["folego_sem_dados"] is True


def _rag(corpo: dict | None, status: int = 200, vistos: list | None = None) -> AssistenteHttp:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if vistos is not None:
            vistos.append((pedido.url.path, json.loads(pedido.content)))
        return httpx.Response(status, json=corpo)

    return AssistenteHttp(
        "http://rag", cliente=httpx.Client(base_url="http://rag", transport=httpx.MockTransport(responder))
    )


DO_AGENTE = {
    "texto": "PARE: não pague.",
    "abstencao": False,
    "citacoes": [],
    "modelo": "regras",
    "latencia_s": 0.4,
    "crise": False,
    "bloqueio_cvm": False,
    "agentes": ["orquestrador", "protetor"],
    "audio_wav_base64": base64.b64encode(b"RIFF").decode(),
    "verificacao": {
        "lido": True,
        "fraude": True,
        "motivos": ["dígito errado"],
        "sinais": [],
        "boleto": {"suspeito": True, "motivos": ["dígito errado"], "linha_valida": False},
        "pix": None,
        "instrucao_oculta_bloqueada": False,
        "roteiro_med": ["Fale com o seu banco."],
        "prazo_med_dias": 80,
    },
}


def test_adaptador_manda_o_anexo_em_base64_e_le_o_veredito():
    vistos: list = []
    anexo = identificar_anexo("p.png", PNG)
    r = _rag(DO_AGENTE, vistos=vistos).conversar(PedidoDeConversa("é golpe?", anexo=anexo))

    caminho, corpo = vistos[0]
    assert caminho == "/agente" and "contexto" not in corpo
    assert base64.b64decode(corpo["anexos"][0]["conteudo_base64"]) == PNG
    assert r.verificacao.fraude and not r.verificacao.boleto.linha_valida
    assert r.audio_wav == b"RIFF" and r.agentes == ("orquestrador", "protetor")


@pytest.mark.parametrize(("corpo", "status"), [({"texto": "oi"}, 200), (None, 503), ([1], 200)])
def test_adaptador_trata_resposta_estranha_como_indisponivel(corpo, status):
    with pytest.raises(AssistenteIndisponivel):
        _rag(corpo, status).conversar(PedidoDeConversa("oi"))


def test_anexo_que_o_rag_nao_abre_vira_aviso_para_a_pessoa():
    with pytest.raises(RespostaInvalida):
        _rag({"detail": "x"}, 422).conversar(PedidoDeConversa(anexo=identificar_anexo("p.png", PNG)))
    with pytest.raises(AssistenteIndisponivel):
        _rag({"detail": "x"}, 422).conversar(PedidoDeConversa("oi"))


# --- simulação pedida na conversa ---------------------------------------------

JULIA = "Quanto meus R$ 500 por mês vão virar em 1 e 2 anos e por que dizem que a poupança rende menos?"


@pytest.mark.parametrize(
    ("mensagem", "esperado"),
    [
        (JULIA, (50_000, 0, (12, 24))),
        ("Se eu guardar 300 reais todo mês, quanto tenho em um ano e meio?", (30_000, 0, (12,))),
        ("simula R$ 1.500,00 guardados por 6 meses", (0, 150_000, (6,))),
        ("Tenho R$ 2 mil e vou juntar R$ 200 por mês. Quanto rende em 1 ano e 6 meses?", (20_000, 200_000, (18,))),
        ("Todo mês consigo poupar R$ 250, quanto vira?", (25_000, 0, (12, 24))),
        ("Quanto rende mil reais?", None),
        ("Quanto vira 500 por mês em 2, 3, 5 e 10 anos?", (50_000, 0, (24, 36, 60))),
    ],
)
def test_pedido_de_simulacao(mensagem, esperado):
    p = pedido_de_simulacao(mensagem)
    assert (p and (p.aporte_mensal_centavos, p.valor_inicial_centavos, p.prazos_em_meses)) == esperado


@pytest.mark.parametrize(
    "mensagem",
    [
        "O cartão rende juros de quanto se eu deixar R$ 500 por mês?",
        "Minha parcela de R$ 300 por mês vai virar quanto?",
        "Posso investir?",
        "Recebi um boleto de R$ 500, posso pagar?",
        "Perdi 500 reais em aposta",
    ],
)
def test_sem_pedido_de_simulacao(mensagem):
    assert pedido_de_simulacao(mensagem) is None


def test_pergunta_com_valores_leva_e_devolve_a_simulacao(autenticado, assistente):
    r = autenticado.post("/chat", json={"pergunta": JULIA})
    assert r.status_code == 200, r.text
    (pedido,) = assistente.pedidos
    assert [c.meses for c in pedido.contexto.simulacao.cenarios] == [12, 24]
    assert pedido.contexto.orcamento is None  # a simulação não depende dos dados guardados
    s = r.json()["simulacao"]
    assert s["aporte_mensal_centavos"] == 50_000
    assert [c["aportado_centavos"] for c in s["cenarios"]] == [600_000, 1_200_000]
    direto = autenticado.post("/reserva/simulacao", json={"aporte_mensal_centavos": 50_000, "meses": 12}).json()
    assert s["cenarios"][0] == direto


def test_sem_as_taxas_a_conversa_segue_sem_simulacao(autenticado, assistente, taxas):
    taxas.fora_do_ar = True
    r = autenticado.post("/chat", json={"pergunta": JULIA})
    assert r.status_code == 200 and r.json()["simulacao"] is None
    assert assistente.pedidos[0].contexto.simulacao is None


def test_pedido_falado_refaz_a_resposta_com_os_numeros(autenticado, assistente):
    assistente.resposta = RespostaElpis(
        "Veja [1].", False, "falso", transcricao="quanto 500 reais por mês rendem em um ano"
    )
    d = autenticado.post("/chat/anexos", files={"arquivo": ("voz.webm", WEBM, "audio/webm")}).json()
    primeiro, segundo = assistente.pedidos
    assert primeiro.contexto.simulacao is None and primeiro.anexo is not None
    assert segundo.anexo is None and segundo.mensagem.startswith("quanto 500 reais")
    assert [c.meses for c in segundo.contexto.simulacao.cenarios] == [12]
    assert d["transcricao"] == "quanto 500 reais por mês rendem em um ano" and d["simulacao"]["cenarios"]


# --- foto com a pergunta falada ------------------------------------------------


def test_foto_e_audio_vao_juntos(autenticado, assistente):
    r = autenticado.post(
        "/chat/anexos",
        files={"arquivo": ("print.png", PNG, "image/png"), "audio": ("voz.webm", WEBM, "audio/webm")},
    )
    assert r.status_code == 200, r.text
    (pedido,) = assistente.pedidos
    assert (pedido.anexo.tipo, pedido.audio.tipo) == (TipoDeAnexo.IMAGEM, TipoDeAnexo.AUDIO)
    enviados = pedido_para_o_rag(pedido, k=3)["anexos"]
    assert [a["tipo"] for a in enviados] == ["imagem", "audio"]


@pytest.mark.parametrize(
    ("arquivo", "audio"),
    [(("a.webm", WEBM), ("b.webm", WEBM)), (("a.png", PNG), ("b.png", PNG))],
)
def test_o_segundo_arquivo_so_pode_ser_a_fala_de_um_documento(autenticado, assistente, arquivo, audio):
    r = autenticado.post("/chat/anexos", files={"arquivo": (*arquivo, "x/y"), "audio": (*audio, "x/y")})
    assert r.status_code == 422 and assistente.pedidos == []


def test_adaptador_le_o_pix_a_contestar():
    corpo = DO_AGENTE | {"pode_contestar_pix": True}
    corpo["verificacao"] = DO_AGENTE["verificacao"] | {"id_fim_a_fim": "E1234"}
    r = _rag(corpo).conversar(PedidoDeConversa("caí num golpe"))
    assert r.pode_contestar_pix and r.verificacao.id_fim_a_fim == "E1234"
    antigo = _rag(DO_AGENTE).conversar(PedidoDeConversa("oi"))
    assert not antigo.pode_contestar_pix and antigo.verificacao.id_fim_a_fim is None


# --- dados do Pix para o MED ---------------------------------------------------


def test_med_pede_consentimento(autenticado):
    assert autenticado.get("/protecao/med").status_code == 403


def test_med_lista_os_pix_enviados_no_prazo(autenticado, repos):
    consentir(autenticado)
    usuario = UUID(autenticado.get("/eu").json()["id"])
    transacoes = repos[4]

    def pix(n, quando, valor, forma=FormaPagamento.PIX):
        return Transacao(
            UUID(int=500 + n), "conta", quando, valor, forma, f"PIX {n}", None, Categoria.TRANSFERENCIA,
            OrigemCategoria.MODELO, 0.9, "teste", False,
        )

    transacoes.adicionar(
        usuario,
        [
            pix(1, datetime(2026, 11, 8, 17, 30, 45, tzinfo=UTC), -35_000),
            pix(2, datetime(2026, 9, 1, 3, 0, tzinfo=UTC), -10_000),  # meia-noite em Brasília: sem hora
            pix(3, datetime(2026, 8, 21, 15, 0, tzinfo=UTC), -10_000),  # 81 dias: fora do prazo
            pix(4, datetime(2026, 11, 9, 15, 0, tzinfo=UTC), 50_000),  # recebido
            pix(5, datetime(2026, 11, 9, 15, 0, tzinfo=UTC), -50_000, FormaPagamento.BOLETO),
        ],
    )
    d = autenticado.get("/protecao/med").json()
    assert d["prazo_dias"] == 80
    assert [(p["destino"], p["data"], p["hora"], p["valor_centavos"], p["pedir_ate"]) for p in d["pix"]] == [
        ("PIX 1", "2026-11-08", "14:30:00", 35_000, "2027-01-27"),
        ("PIX 2", "2026-09-01", None, 10_000, "2026-11-20"),
    ]
