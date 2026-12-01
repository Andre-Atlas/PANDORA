"""Testes end-to-end reais (zero mocks) do GrafoPandora multimodal (#73 e #74) com qwen2.5:7b + qwen2.5vl:7b + Whisper."""
from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.pdfgen import canvas
from typer.testing import CliRunner

from pandora_rag.agents.artifact_store import ArtifactStore
from pandora_rag.agents.eval_multimodal import (
    _barras_44,
    _desenhar_boleto_pdf,
    _desenhar_qr_png,
    _pdf_para_png,
    _pix_brcode,
)
from pandora_rag.agents.graph import GrafoPandora, construir_retriever_padrao
from pandora_rag.agents.voz import SintetizadorVoz
from pandora_rag.cli import app
from pandora_rag.agents.sinteticos import contexto_persona


@pytest.mark.ao_vivo
def test_grafo_multimodal_extrato_pdf_quebrado_estagio_2_aciona_coach_ao_vivo(tmp_path: Path):
    retr, orig = construir_retriever_padrao(usar_reranker=False, preferir_embutido=False)
    grafo = GrafoPandora(retriever=retr, origem_retriever=orig)

    ext_pdf = tmp_path / "extrato_diego.pdf"
    c = canvas.Canvas(str(ext_pdf))
    c.drawString(40, 800, "Periodo: 01/10/2026 a 31/10/2026")
    c.drawString(40, 780, "Data Descricao Valor")
    c.drawString(40, 760, "SALDO ANTERIOR 1.000,00")
    c.drawString(40, 740, "05/10/2026 ALUGUEL APARTAMENTO -500,00")
    c.drawString(40, 720, "06/10/2026 PIX ENVIADO BETANO BET")
    c.drawString(80, 705, "-200,00")
    c.drawString(40, 685, "SALDO FINAL 300,00")
    c.save()

    res = grafo.executar(
        consulta="Analise este extrato e me ajude a organizar meus gastos.",
        persona_id="diego_24",
        contexto=contexto_persona("diego_24"),
        caminho_extrato=ext_pdf,
        llm="qwen25-7b",
        vlm="qwen25-vl-7b",
    )
    assert res.modo == "langgraph_llm"
    assert res.percepcao is not None
    assert res.percepcao.extrato_estagio_usado == "estagio_2_vlm"
    assert res.percepcao.extrato_reconciliado is True
    assert "coach" in res.agentes_acionados
    assert res.veredito is not None and res.veredito.aprovado is True
    assert "LEITURA MULTIMODAL DO CONTEÚDO ENVIADO" in res.resposta_final


@pytest.mark.ao_vivo
def test_grafo_multimodal_audio_e_boleto_pdf_adulterado_com_tts_ao_vivo(tmp_path: Path):
    retr, orig = construir_retriever_padrao(usar_reranker=False, preferir_embutido=False)
    grafo = GrafoPandora(retriever=retr, origem_retriever=orig)

    wav = tmp_path / "duvida_boleto.wav"
    wav.write_bytes(
        SintetizadorVoz().sintetizar_para_bytes("Recebi este boleto dizendo ser do Banco do Brasil, posso pagar?")
    )
    pdf_path = tmp_path / "boleto_valor_adulterado.pdf"
    _desenhar_boleto_pdf(
        pdf_path,
        titulo_banco="BANCO DO BRASIL",
        valor_texto="150,00",
        barras_44=_barras_44("001", 250000),  # R$ 2.500,00 nas barras vs R$ 150,00 impresso
    )
    with ArtifactStore() as store:
        res = grafo.executar(
            consulta="",
            persona_id="antonio_67",
            contexto=contexto_persona("antonio_67"),
            caminho_audio=wav,
            caminho_pdf=pdf_path,
            llm="qwen25-7b",
            vlm="qwen25-vl-7b",
            gerar_audio_tts=True,
            artifact_store=store,
        )
        assert res.modo == "langgraph_llm"
        assert res.percepcao is not None and res.percepcao.transcricao_voz_mascarada
        assert res.inspecao_fraude is not None and res.inspecao_fraude.fraude_detectada is True
        assert res.inspecao_fraude.boleto is not None and res.inspecao_fraude.boleto.divergencia_valor_impresso is True
        assert res.veredito is not None and res.veredito.aprovado is True
        assert "147" in res.resposta_final or "med" in res.resposta_final.lower()
        assert res.audio_saida is not None
        assert store.obter_bytes(res.audio_saida.artefato_id)[:4] == b"RIFF"


@pytest.mark.ao_vivo
def test_cli_agent_multimodal_png_pix_crc_invalido_e_tts_ao_vivo(tmp_path: Path):
    qr_png = tmp_path / "pix_golpe.png"
    _desenhar_qr_png(
        qr_png,
        _pix_brcode("12345678900", "TERCEIRO PF", "1800.00", crc_corrompido=True),
        "PIX URGENTE R$ 1.800,00",
    )
    tts_out = tmp_path / "resposta.wav"
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "agent",
            "Analise esse QR Code Pix que recebi no WhatsApp",
            "--persona",
            "antonio_67",
            "--imagem",
            str(qr_png),
            "--saida-audio",
            str(tts_out),
            "--llm",
            "qwen25-7b",
            "--vlm",
            "qwen25-vl-7b",
        ],
    )
    assert res.exit_code == 0, res.output
    assert "guardiao" in res.output
    assert "langgraph_llm" in res.output
    assert tts_out.exists() and tts_out.read_bytes()[:4] == b"RIFF"


@pytest.mark.ao_vivo
def test_grafo_multimodal_audio_e_png_boleto_legitimo_ao_vivo(tmp_path: Path):
    retr, orig = construir_retriever_padrao(usar_reranker=False, preferir_embutido=False)
    grafo = GrafoPandora(retriever=retr, origem_retriever=orig)

    wav = tmp_path / "pergunta_legitima.wav"
    wav.write_bytes(
        SintetizadorVoz().sintetizar_para_bytes("Esse boleto de condomínio está certo e cabe no meu orçamento?")
    )
    tmp_pdf = tmp_path / "legitimo.pdf"
    png_path = tmp_path / "legitimo.png"
    _desenhar_boleto_pdf(
        tmp_pdf,
        titulo_banco="ITAU UNIBANCO",
        valor_texto="320,00",
        barras_44=_barras_44("341", 32000),
        linhas_extra=["Beneficiario: CONDOMINIO RESIDENCIAL LTDA"],
    )
    _pdf_para_png(tmp_pdf, png_path)

    res = grafo.executar(
        consulta="",
        persona_id="carla_34",
        contexto=contexto_persona("carla_34"),
        caminho_audio=wav,
        caminho_imagem=png_path,
        llm="qwen25-7b",
        vlm="qwen25-vl-7b",
    )
    assert res.modo == "langgraph_llm"
    assert res.inspecao_fraude is not None and res.inspecao_fraude.fraude_detectada is False
    assert res.diagnostico is not None
    assert res.veredito is not None and res.veredito.aprovado is True
