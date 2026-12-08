"""Leitura de extrato escaneado: o modelo visual transcreve, o código confere. Sem modelos de verdade."""
import base64
import io
import json
from datetime import date

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from pandora_ingestion.erros import ArquivoIlegivel
from PIL import Image

from pandora_rag.agents.ingestao_adapter import (
    AVISO_DATA_DO_GRUPO,
    AVISO_SEM_ANO,
    MAXIMO_PAGINAS_OCR,
    _converter_extrato_vlm_para_leitura,
    ler_documento_escaneado,
)
from pandora_rag.agents.models import ExtratoDocumentalVLM
from pandora_rag.servico.app import criar_app


def pdf_em_branco(paginas: int = 1) -> bytes:
    with pymupdf.open() as doc:
        for _ in range(paginas):
            doc.new_page()
        return doc.tobytes()


def extrato(*lancamentos, **campos) -> ExtratoDocumentalVLM:
    itens = [{"data": d, "descricao": t, "valor_brl": v, "natureza": n} for d, t, v, n in lancamentos]
    return ExtratoDocumentalVLM.model_validate({"lancamentos": itens, **campos})


def paginas(*respostas):
    fila = list(respostas)

    def extrair(_imagem: str):
        resposta = fila.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    return extrair


def test_junta_as_paginas_e_confere_o_saldo_em_centavos():
    leitura = ler_documento_escaneado(
        pdf_em_branco(2),
        extrair_pagina=paginas(
            extrato(("05/10/2026", "SUPERMERCADO", "100,00", "D"), saldo_inicial_brl="1.000,00"),
            extrato(("06/10/2026", "PIX 123.456.789-09", "50,00", "C"), saldo_final_ou_total_brl="950,00"),
        ),
    )
    assert [t.valor_centavos for t in leitura.transacoes] == [-10000, 5000]
    assert leitura.reconciliado is True and leitura.usou_ocr is True and leitura.avisos == ()
    assert "123.456.789-09" not in leitura.transacoes[1].descricao_mascarada


def test_avisa_pagina_ilegivel_saldo_que_nao_fecha_e_paginas_demais():
    boa = extrato(("05/10/2026", "LOJA", "10,00", "D"), saldo_inicial_brl="100,00", saldo_final_ou_total_brl="50,00")
    vazia = extrato()
    leitura = ler_documento_escaneado(
        pdf_em_branco(MAXIMO_PAGINAS_OCR + 2),
        extrair_pagina=paginas(boa, ValueError("json cortado"), *[vazia] * (MAXIMO_PAGINAS_OCR - 2)),
    )
    assert leitura.reconciliado is False and leitura.divergencia_centavos == -4000
    assert "A página 2 não pôde ser lida." in leitura.avisos
    assert any(f"de {MAXIMO_PAGINAS_OCR + 2}" in a for a in leitura.avisos)


def test_nada_legivel_ou_arquivo_quebrado_e_arquivo_ilegivel():
    with pytest.raises(ArquivoIlegivel):
        ler_documento_escaneado(pdf_em_branco(), extrair_pagina=paginas(extrato()))
    with pytest.raises(ArquivoIlegivel):
        ler_documento_escaneado(b"nao sou pdf", extrair_pagina=paginas())


def test_modelo_fora_do_ar_nao_vira_arquivo_ilegivel():
    with pytest.raises(httpx.ConnectError):
        ler_documento_escaneado(pdf_em_branco(), extrair_pagina=paginas(httpx.ConnectError("recusado")))


def cliente(ler):
    return TestClient(criar_app(lambda: None, lambda: None, "x", None, ler_escaneado=ler))


def corpo(conteudo: bytes = b"%PDF") -> dict:
    return {"conteudo_base64": base64.b64encode(conteudo).decode()}


def test_endpoint_devolve_o_formato_que_a_api_espera():
    recebido = []

    def ler(conteudo: bytes):
        recebido.append(conteudo)
        return ler_documento_escaneado(
            pdf_em_branco(),
            extrair_pagina=paginas(extrato(("05/10/2026", "LOJA PARC 02/03", "10,00", "D"))),
        )

    r = cliente(ler).post("/ocr/extrato", json=corpo(b"%PDF dados"))
    assert r.status_code == 200 and recebido == [b"%PDF dados"]
    d = r.json()
    assert set(d) == {"transacoes", "avisos", "reconciliado", "divergencia_centavos"}
    (t,) = d["transacoes"]
    assert (t["valor_centavos"], t["data_hora"], t["parcela"]) == (
        -1000,
        "2026-10-05T00:00:00-03:00",
        {"numero": 2, "total": 3},
    )
    json.dumps(d)


@pytest.mark.parametrize(
    ("erro", "status"),
    [(ArquivoIlegivel("nada legível"), 422), (httpx.ConnectError("recusado"), 502)],
)
def test_endpoint_separa_arquivo_ruim_de_modelo_fora(erro, status):
    def ler(_):
        raise erro

    assert cliente(ler).post("/ocr/extrato", json=corpo()).status_code == status


def test_endpoint_sem_leitor_ou_com_base64_ruim():
    assert cliente(None).post("/ocr/extrato", json=corpo()).status_code == 501
    assert cliente(lambda _: None).post("/ocr/extrato", json={"conteudo_base64": "%%%"}).status_code == 422


def test_em_extrato_com_sinal_o_valor_sem_sinal_e_entrada():
    leitura = ler_documento_escaneado(
        pdf_em_branco(),
        extrair_pagina=paginas(
            extrato(("03/08/2026", "MERCADO", "-150,35", "D"), ("05/08/2026", "CREDITO SALARIO", "2.000,00", "D"))
        ),
    )
    assert [t.valor_centavos for t in leitura.transacoes] == [-15035, 200000]


def test_original_volta_so_para_a_api_classificar():
    def ler(_):
        item = ("05/10/2026", "PIX ENVIADO JOAO PEREIRA", "-10,00", "D")
        return ler_documento_escaneado(pdf_em_branco(), extrair_pagina=paginas(extrato(item)))

    (t,) = cliente(ler).post("/ocr/extrato", json=corpo()).json()["transacoes"]
    assert t["descricao_mascarada"] == "PIX ENVIADO ***" and t["descricao_original"] == "PIX ENVIADO JOAO PEREIRA"


def imagem(formato: str, tamanho=(1080, 2400)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", tamanho, "white").save(buf, format=formato)
    return buf.getvalue()


@pytest.mark.parametrize("formato", ["PNG", "JPEG", "WEBP"])
def test_print_e_foto_vao_inteiros_ao_modelo_reduzidos(formato):
    recebidas = []

    def extrair(base):
        recebidas.append(Image.open(io.BytesIO(base64.b64decode(base))).size)
        return extrato(("05/10/2026", "LOJA", "10,00", "D"))

    leitura = ler_documento_escaneado(imagem(formato), extrair_pagina=extrair)

    assert recebidas == [(810, 1800)]
    assert [t.valor_centavos for t in leitura.transacoes] == [-1000]


def test_imagem_enorme_ou_cortada_e_arquivo_ilegivel():
    with pytest.raises(ArquivoIlegivel, match="grande demais"):
        ler_documento_escaneado(imagem("PNG", (8000, 6000)), extrair_pagina=paginas())
    with pytest.raises(ArquivoIlegivel, match="abrir"):
        ler_documento_escaneado(imagem("PNG")[:40], extrair_pagina=paginas())


@pytest.mark.parametrize(
    ("impressa", "esperada"),
    [
        ("17/10", date(2026, 10, 17)),
        ("17 OUT", date(2026, 10, 17)),
        ("sexta-feira, 17 de outubro", date(2026, 10, 17)),
        ("Sáb, 3 de out.", date(2026, 10, 3)),
        ("02/12", date(2026, 12, 2)),  # amanhã: o relógio do banco pode estar à frente
        ("20/12", date(2025, 12, 20)),  # ainda não chegou neste ano
        ("17 de out de 2024", date(2024, 10, 17)),
    ],
)
def test_data_sem_ano_vale_a_ocorrencia_mais_recente(impressa, esperada):
    leitura = _converter_extrato_vlm_para_leitura(extrato((impressa, "LOJA", "10,00", "D")), hoje=date(2026, 12, 1))

    assert leitura.transacoes[0].data_hora.date() == esperada
    assert (AVISO_SEM_ANO in leitura.avisos) is ("2024" not in impressa)


@pytest.mark.parametrize("impressa", ["ontem", "31/02", "17 de brumário"])
def test_data_que_nao_da_para_saber_fica_de_fora(impressa):
    boa = ("05/10/2026", "LOJA", "10,00", "D")
    leitura = _converter_extrato_vlm_para_leitura(
        extrato(boa, (impressa, "OUTRA", "5,00", "D")), hoje=date(2026, 12, 1)
    )

    assert len(leitura.transacoes) == 1 and any("data inválida" in a for a in leitura.avisos)


def test_linha_sem_data_no_grupo_do_dia_usa_a_data_de_cima():
    """Print agrupado por dia (rosangela1): só a primeira linha do dia traz a data."""
    itens = [
        {"data": "quinta, 17 de setembro", "hora": "06:40", "descricao": "CREDITO BOLSA FAMILIA", "valor_brl": "+ R$ 700,00", "natureza": "C"},
        {"data": "", "hora": "23:40", "descricao": "PIX ENVIADO BET.BR APOSTAS", "valor_brl": "- R$ 100,00"},
        {"data": "sexta, 18 de setembro", "hora": "17:20", "descricao": "PIX RECEBIDO DIARIA FAXINA", "valor_brl": "+ R$ 220,00", "natureza": "C"},
    ]
    leitura = _converter_extrato_vlm_para_leitura(
        ExtratoDocumentalVLM.model_validate({"lancamentos": itens}), hoje=date(2026, 12, 8)
    )

    lidas = [(t.data_hora.strftime("%Y-%m-%d %H:%M"), t.valor_centavos) for t in leitura.transacoes]
    assert lidas == [("2026-09-17 06:40", 70000), ("2026-09-17 23:40", -10000), ("2026-09-18 17:20", 22000)]
    assert AVISO_DATA_DO_GRUPO in leitura.avisos and not any("data inválida" in a for a in leitura.avisos)


def test_linha_sem_data_e_sem_nada_acima_fica_de_fora():
    leitura = _converter_extrato_vlm_para_leitura(
        extrato(("", "OUTRA", "5,00", "D"), ("05/10/2026", "LOJA", "10,00", "D")), hoje=date(2026, 12, 1)
    )

    assert len(leitura.transacoes) == 1 and any("data inválida" in a for a in leitura.avisos)
    assert AVISO_DATA_DO_GRUPO not in leitura.avisos


@pytest.mark.parametrize(
    ("hora", "esperado"), [("23:12", (23, 12)), ("02h05", (2, 5)), ("", (0, 0)), (None, (0, 0)), ("99:99", (0, 0))]
)
def test_horario_copiado_da_linha_entra_na_data(hora, esperado):
    item = {"data": "17/10/2026", "hora": hora, "descricao": "PIX", "valor_brl": "-120,00"}
    leitura = _converter_extrato_vlm_para_leitura(ExtratoDocumentalVLM.model_validate({"lancamentos": [item]}))

    momento = leitura.transacoes[0].data_hora
    assert (momento.hour, momento.minute) == esperado
