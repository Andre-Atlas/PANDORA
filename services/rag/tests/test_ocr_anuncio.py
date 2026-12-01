"""Print de anúncio: o modelo visual transcreve e o que sai não leva dado pessoal. Sem modelos de verdade."""
import base64
import io

import httpx
import pytest
from fastapi.testclient import TestClient
from pandora_ingestion.erros import ArquivoIlegivel
from PIL import Image

from pandora_rag.agents.ingestao_adapter import MAXIMO_DO_ANUNCIO, ler_anuncio
from pandora_rag.generate.pii import mascarar_menos_cnpj
from pandora_rag.servico.app import criar_app


def imagem() -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (80, 160), "white").save(saida, format="PNG")
    return saida.getvalue()


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-81", "11222333000181"])
def test_mascara_dados_pessoais_e_mantem_o_cnpj(cnpj):
    texto = f"Pix 123.456.789-09 ou 529.982.247-25 · CNPJ {cnpj} · (31) 99876-5432 · a@loja.com"
    assert mascarar_menos_cnpj(texto) == f"Pix [CPF] ou [CPF] · CNPJ {cnpj} · [TELEFONE] · [EMAIL]"


def test_transcricao_sai_mascarada_e_com_limite():
    lido = ler_anuncio(imagem(), transcrever=lambda _: "  70% OFF\nPix 123.456.789-09  " + "x" * MAXIMO_DO_ANUNCIO)
    assert lido.startswith("70% OFF\nPix [CPF]") and len(lido) == MAXIMO_DO_ANUNCIO


def test_sem_texto_ou_arquivo_que_nao_e_imagem_e_ilegivel():
    with pytest.raises(ArquivoIlegivel):
        ler_anuncio(imagem(), transcrever=lambda _: "   ")
    with pytest.raises(ArquivoIlegivel):
        ler_anuncio(b"%PDF-1.7", transcrever=lambda _: "x")

    def cortado(_):
        raise ValueError("json cortado")

    with pytest.raises(ArquivoIlegivel):
        ler_anuncio(imagem(), transcrever=cortado)


def test_modelo_fora_do_ar_nao_vira_arquivo_ilegivel():
    def fora(_):
        raise httpx.ConnectError("recusado")

    with pytest.raises(httpx.ConnectError):
        ler_anuncio(imagem(), transcrever=fora)


def cliente(ler=None) -> TestClient:
    return TestClient(criar_app(lambda: None, lambda: None, "x", None, ler_anuncio=ler))


def corpo() -> dict:
    return {"conteudo_base64": base64.b64encode(imagem()).decode()}


def test_endpoint_devolve_o_texto_e_os_erros():
    assert cliente(lambda _: "CNPJ 11.222.333/0001-81").post("/ocr/texto", json=corpo()).json() == {
        "texto": "CNPJ 11.222.333/0001-81"
    }
    assert cliente().post("/ocr/texto", json=corpo()).status_code == 501

    def ilegivel(_):
        raise ArquivoIlegivel("Não achamos texto nesta imagem.")

    def quebrado(_):
        raise RuntimeError("detalhe com dado")

    assert cliente(ilegivel).post("/ocr/texto", json=corpo()).status_code == 422
    resposta = cliente(quebrado).post("/ocr/texto", json=corpo())
    assert resposta.status_code == 502 and "detalhe com dado" not in resposta.text
    assert cliente(lambda _: "x").post("/ocr/texto", json={"conteudo_base64": "ç"}).status_code == 422
