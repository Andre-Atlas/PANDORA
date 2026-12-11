"""Adaptadores de ingestão (leitor real, OCR por HTTP, classificador) e as contas puras do Raio-X."""

from __future__ import annotations

import base64
import json
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from falsos import OcrFalso

from pandora_api.adaptadores.ingestao.classificador import ClassificadorLightGBM
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.ingestao.ocr_http import OcrHttp
from pandora_api.aplicacao.raio_x import (
    AVISO_CONSENTIMENTO_REVOGADO,
    AVISO_FALHA_NA_IMAGEM,
    AVISO_INTERROMPIDO,
    AVISO_LENDO_IMAGEM,
)
from pandora_api.dominio.erros import ArquivoIlegivel, FormatoNaoSuportado, OcrIndisponivel, PrecisaDeOcr
from pandora_api.dominio.extrato import StatusExtrato
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
    TransacaoLida,
)
from pandora_api.portas.ingestao import LeituraExtrato

OFX = b"""OFXHEADER:100
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS>
<BANKACCTFROM><ACCTID>12345-6</BANKACCTFROM>
<BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261005100000<TRNAMT>-123,45<FITID>abc<MEMO>SUPERMERCADO BOM PRECO</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""


def test_le_ofx_sem_guardar_o_numero_da_conta():
    (t,) = LeitorPandora().ler("extrato.ofx", OFX).transacoes
    assert (t.valor_centavos, t.descricao_mascarada) == (-12345, "SUPERMERCADO BOM PRECO")
    assert t.data_hora == datetime(2026, 10, 5, 10, tzinfo=FUSO_DA_PESSOA)
    assert t.conta_id.startswith("ofx-") and "12345" not in t.conta_id


def test_le_csv_brasileiro_com_ponto_e_virgula_e_latin1():
    csv = "Data;Histórico;Valor\n05/10/2026;SUPERMERCADO;-1.234,56\n06/10/2026 14:30;PARC 03/10 LOJA;-99,90\n"
    primeira, segunda = LeitorPandora().ler("extrato.CSV", csv.encode("latin-1")).transacoes
    assert primeira.valor_centavos == -123456 and primeira.conta_id == "principal"
    assert primeira.forma_pagamento == FormaPagamento.OUTRA
    assert segunda.parcela is not None and (segunda.parcela.numero, segunda.parcela.total) == (3, 10)


@pytest.mark.parametrize(
    ("texto", "segredo"),
    [
        ("PIX ENVIADO 123.456.789-09", "123.456.789-09"),
        ("TED 12.345.678/0001-90 EMPRESA", "12.345.678/0001-90"),
        ("CARTAO 5502 0912 3456 7890", "5502 0912 3456 7890"),
        ("COBRANCA contato@exemplo.com", "contato@exemplo.com"),
    ],
)
def test_descricao_chega_sem_documento_cartao_nem_email(texto, segredo):
    csv = f"data,valor,descricao\n2026-10-01,-1.00,{texto}\n".encode()
    (t,) = LeitorPandora().ler("x.csv", csv).transacoes
    assert segredo not in t.descricao_mascarada


@pytest.mark.parametrize(
    ("nome", "conteudo", "erro"),
    [
        ("planilha.xls", b"\xd0\xcf\x11\xe0", FormatoNaoSuportado),
        ("planilha.xlsx", b"PK", ArquivoIlegivel),
        ("quebrado.pdf", b"%PDF-1.7", ArquivoIlegivel),
        ("campo.csv", b"data,valor,descricao\n2026-10-01,-1.00," + b"x" * 200_000 + b"\n", ArquivoIlegivel),
    ],
)
def test_erros_do_leitor_viram_erros_do_dominio(nome, conteudo, erro):
    with pytest.raises(erro):
        LeitorPandora().ler(nome, conteudo)


def _pdf_sem_texto() -> bytes:
    """Um PDF válido de uma página em branco: o que o leitor vê num extrato escaneado."""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
    ]
    corpo, posicoes = b"%PDF-1.4\n", []
    for numero, objeto in enumerate(objetos, start=1):
        posicoes.append(len(corpo))
        corpo += b"%d 0 obj\n%s\nendobj\n" % (numero, objeto)
    tabela = b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    return (
        corpo
        + b"xref\n0 4\n0000000000 65535 f \n"
        + tabela
        + b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(corpo)
    )


def test_pdf_escaneado_pede_ocr():
    with pytest.raises(PrecisaDeOcr):
        LeitorPandora().ler("foto.pdf", _pdf_sem_texto())


# --- OCR por HTTP ------------------------------------------------------------


def _ocr(responder) -> OcrHttp:
    return OcrHttp("http://rag", httpx.Client(base_url="http://rag", transport=httpx.MockTransport(responder)))


RESPOSTA_OCR = {
    "transacoes": [
        {
            "conta_id": "principal",
            "data_hora": "2026-10-05T00:00:00-03:00",
            "valor_centavos": -5000,
            "forma_pagamento": "PIX",
            "descricao_mascarada": "PIX ENVIADO MERCADO",
            "parcela": None,
        }
    ],
    "avisos": [],
    "reconciliado": False,
    "divergencia_centavos": -1250,
}


def test_ocr_envia_o_pdf_e_converte_a_resposta():
    recebido = {}

    def responder(pedido: httpx.Request) -> httpx.Response:
        recebido.update(json.loads(pedido.content), caminho=pedido.url.path)
        return httpx.Response(200, json=RESPOSTA_OCR)

    leitura = _ocr(responder).ler(b"%PDF conteudo")
    assert recebido["caminho"] == "/ocr/extrato"
    assert base64.b64decode(recebido["conteudo_base64"]) == b"%PDF conteudo"
    (t,) = leitura.transacoes
    assert (t.valor_centavos, t.forma_pagamento) == (-5000, FormaPagamento.PIX)
    assert "reconhecimento de imagem" in leitura.avisos[0] and "R$ 12,50" in leitura.avisos[1]


@pytest.mark.parametrize(
    ("resposta", "erro"),
    [
        (httpx.Response(422, json={"detail": "sem lançamentos"}), ArquivoIlegivel),
        (httpx.Response(503), OcrIndisponivel),
        (httpx.Response(200, json={"nada": 1}), OcrIndisponivel),
        (httpx.Response(200, content=b"<html>"), OcrIndisponivel),
    ],
)
def test_ocr_distingue_arquivo_ruim_de_servico_fora(resposta, erro):
    with pytest.raises(erro):
        _ocr(lambda _: resposta).ler(b"x")


def test_ocr_fora_do_ar():
    def cair(pedido):
        raise httpx.ConnectError("recusado", request=pedido)

    with pytest.raises(OcrIndisponivel):
        _ocr(cair).ler(b"x")


# --- PDF escaneado, do envio ao fim ------------------------------------------


@pytest.fixture
def com_consentimento(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


def _lida(valor: int = -5000, descricao: str = "MERCADO") -> TransacaoLida:
    quando = datetime(2026, 10, 5, tzinfo=FUSO_DA_PESSOA)
    return TransacaoLida("principal", quando, valor, FormaPagamento.PIX, descricao, mcc="5411")


def _enviar_foto(cliente) -> dict:
    return cliente.post("/extratos", files={"arquivo": ("foto.pdf", _pdf_sem_texto(), "application/pdf")}).json()


def test_pdf_escaneado_e_lido_em_segundo_plano(com_consentimento, ocr: OcrFalso, agendador):
    ocr.leitura = LeituraExtrato((_lida(),), ("Confira os valores.",))
    enviado = _enviar_foto(com_consentimento)
    assert enviado["status"] == StatusExtrato.PROCESSANDO and enviado["avisos"] == [AVISO_LENDO_IMAGEM]
    assert ocr.chamadas == 0, "a requisição não espera o OCR"

    agendador.rodar()
    situacao = com_consentimento.get(f"/extratos/{enviado['id']}").json()
    assert (situacao["status"], situacao["transacoes_importadas"]) == ("concluido", 1)
    assert situacao["avisos"] == ["Confira os valores."]
    assert com_consentimento.get("/transacoes").json()["total"] == 1


@pytest.mark.parametrize(
    ("erro", "aviso"),
    [
        (OcrIndisponivel("fora"), AVISO_FALHA_NA_IMAGEM),
        (RuntimeError("quebrou"), AVISO_FALHA_NA_IMAGEM),
        (ArquivoIlegivel("Imagem ilegível."), "Imagem ilegível."),
    ],
)
def test_falha_na_leitura_nao_deixa_o_extrato_processando(com_consentimento, ocr, agendador, erro, aviso):
    ocr.erro = erro
    enviado = _enviar_foto(com_consentimento)
    agendador.rodar()
    situacao = com_consentimento.get(f"/extratos/{enviado['id']}").json()
    assert (situacao["status"], situacao["avisos"]) == ("falhou", [aviso])


def test_consentimento_revogado_durante_a_leitura_nao_importa_nada(com_consentimento, ocr, agendador):
    ocr.leitura = LeituraExtrato((_lida(),))
    enviado = _enviar_foto(com_consentimento)
    consentimento = com_consentimento.get("/consentimentos").json()[0]
    revogar = f"/consentimentos/{consentimento['id']}/revogacao"
    ocr.antes_de_responder = lambda: com_consentimento.post(revogar).raise_for_status()
    agendador.rodar()
    situacao = com_consentimento.get(f"/extratos/{enviado['id']}").json()
    assert (situacao["status"], situacao["avisos"]) == ("falhou", [AVISO_CONSENTIMENTO_REVOGADO])
    assert com_consentimento.get("/transacoes").json()["total"] == 0


@pytest.mark.parametrize("erro", [None, OcrIndisponivel("fora")])
def test_dados_excluidos_durante_a_leitura_nao_voltam(com_consentimento, ocr, agendador, repos, erro):
    ocr.leitura, ocr.erro = LeituraExtrato((_lida(),)), erro
    _enviar_foto(com_consentimento)
    ocr.antes_de_responder = lambda: com_consentimento.delete("/eu/dados").raise_for_status()
    agendador.rodar()
    for repo in repos:
        assert repo.dados == {}, type(repo).__name__


def test_leitura_interrompida_e_marcada_na_subida(com_consentimento, repos):
    enviado = _enviar_foto(com_consentimento)
    extratos = repos[3]
    assert extratos.interromper_pendentes(AVISO_INTERROMPIDO) == 1
    situacao = com_consentimento.get(f"/extratos/{enviado['id']}").json()
    assert (situacao["status"], situacao["avisos"]) == ("falhou", [AVISO_INTERROMPIDO])


@pytest.mark.parametrize(
    "conteudo", [b"\x89PNG\r\n\x1a\n resto", b"\xff\xd8\xff\xe0 resto", b"RIFF0000WEBP resto"]
)
def test_prints_em_sequencia_vao_a_leitura_de_imagem_e_o_repetido_nao_entra_duas_vezes(
    com_consentimento, ocr: OcrFalso, agendador, conteudo
):
    """Quem rola a tela e tira vários prints repete linhas entre um e outro."""
    ocr.leitura = LeituraExtrato((_lida(descricao="MERCADO"), _lida(-12_000, "PIX BET")))
    primeiro = com_consentimento.post("/extratos", files={"arquivo": ("1.jpg", conteudo, "image/jpeg")}).json()
    assert primeiro["status"] == StatusExtrato.PROCESSANDO and primeiro["avisos"] == [AVISO_LENDO_IMAGEM]
    agendador.rodar()
    ocr.leitura = LeituraExtrato((_lida(-12_000, "PIX BET"), _lida(-20_000, "PIX JOGOS")))
    segundo = com_consentimento.post("/extratos", files={"arquivo": ("2.jpg", conteudo, "image/jpeg")}).json()
    agendador.rodar()

    situacao = com_consentimento.get(f"/extratos/{segundo['id']}").json()
    assert situacao["transacoes_importadas"] == 1
    assert any("já estavam importadas" in a for a in situacao["avisos"])
    assert com_consentimento.get("/transacoes").json()["total"] == 3


# --- Classificador -----------------------------------------------------------


class _ModeloEspiao:
    """Faz o papel do `pandora_ml`: o LightGBM de verdade é testado em `services/ml`."""

    def __init__(self) -> None:
        self.recebido: list[dict] = []

    def classificar(self, transacoes):
        from pandora_ml.classificador.modelo import Previsao

        self.recebido = list(transacoes)
        return [Previsao("ALIMENTACAO", 0.87, True, "lightgbm-0.2.0") for _ in transacoes]

    def essencial(self, transacao, categoria):
        self.recebido = [transacao]
        return categoria == "SAUDE"


def test_classificador_traduz_a_transacao_para_o_formato_do_modelo():
    modelo = _ModeloEspiao()
    adaptador = ClassificadorLightGBM(modelo)
    (c,) = adaptador.classificar([replace(_lida(-12345), descricao_original="PIX ENVIADO MERCEARIA DO ZE")])
    assert (c.categoria, c.confianca, c.versao_modelo, c.essencial) == (
        Categoria.ALIMENTACAO,
        0.87,
        "lightgbm-0.2.0",
        True,
    )
    assert modelo.recebido[0] == {
        "description_masked": "PIX ENVIADO MERCEARIA DO ZE",
        "mcc": "5411",
        "payment_method": "PIX",
        "amount": -123.45,
        "posted_at": datetime(2026, 10, 5, tzinfo=FUSO_DA_PESSOA),
    }
    assert adaptador.essencial(_transacao(-100, Categoria.LAZER, False, datetime.now(UTC)), Categoria.SAUDE) is True
    assert modelo.recebido[0]["description_masked"] == "x", "transação guardada só tem a descrição mascarada"
    adaptador.classificar([_lida()])
    assert modelo.recebido[0]["description_masked"] == "MERCADO", "sem original, vale a mascarada"


def test_texto_original_serve_so_para_classificar(com_consentimento, repos, conteiner, monkeypatch):
    vistos: list[str] = []
    classificador = conteiner.transacoes._classificador
    classificar = classificador.classificar

    def espiar(transacoes):
        vistos.extend(t.descricao_original for t in transacoes)
        return classificar(transacoes)

    monkeypatch.setattr(classificador, "classificar", espiar)
    csv = b"data,valor,descricao\n2026-10-05,-10.00,PIX ENVIADO JOAO PEREIRA\n"
    enviado = com_consentimento.post("/extratos", files={"arquivo": ("x.csv", csv, "text/csv")})
    assert vistos == ["PIX ENVIADO JOAO PEREIRA"]
    listadas = com_consentimento.get("/transacoes")
    assert listadas.json()["itens"][0]["descricao_mascarada"] == "PIX ENVIADO ***"
    for texto in (enviado.text, listadas.text, *(repr(repo.dados) for repo in repos)):
        assert "JOAO" not in texto
    assert "JOAO" not in repr(replace(_lida(), descricao_original="JOAO"))


# --- Raio-X ------------------------------------------------------------------


def _transacao(valor: int, categoria: Categoria, essencial: bool, quando: datetime) -> Transacao:
    return Transacao(
        uuid4(),
        "c",
        quando,
        valor,
        FormaPagamento.PIX,
        "x",
        None,
        categoria,
        OrigemCategoria.MODELO,
        None,
        None,
        essencial,
    )


def test_raio_x_usa_o_mes_de_brasilia_e_ignora_transferencias():
    virada = datetime(2026, 11, 1, 2, 30, tzinfo=UTC)  # 31/10 às 23h30 em Brasília
    transacoes = [
        _transacao(300000, Categoria.RENDA, False, virada),
        _transacao(-100000, Categoria.MORADIA, True, virada),
        _transacao(-20000, Categoria.LAZER, False, virada),
        _transacao(-50000, Categoria.TRANSFERENCIA, False, virada),
        _transacao(-30000, Categoria.INVESTIMENTO, False, virada),
        _transacao(5000, Categoria.LAZER, False, virada),  # estorno: entrada não é gasto
        _transacao(-999, Categoria.LAZER, False, datetime(2026, 11, 1, 12, tzinfo=UTC)),
    ]
    r = montar_raio_x("2026-10", transacoes)
    assert (r.renda_centavos, r.minimo_existencial_centavos, r.folga_centavos) == (300000, 100000, 200000)
    assert [(g.categoria, g.total_centavos) for g in r.gastos] == [
        (Categoria.MORADIA, 100000),
        (Categoria.LAZER, 20000),
    ]
    assert r.transacoes_consideradas == 6


def test_folga_negativa_quando_o_essencial_nao_cabe_na_renda():
    quando = datetime(2026, 10, 10, tzinfo=FUSO_DA_PESSOA)
    r = montar_raio_x(
        "2026-10",
        [_transacao(100000, Categoria.RENDA, False, quando), _transacao(-150000, Categoria.MORADIA, True, quando)],
    )
    assert r.folga_centavos == -50000
