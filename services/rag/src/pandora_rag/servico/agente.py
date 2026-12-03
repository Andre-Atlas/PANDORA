"""`POST /agente`: uma conversa passando pelo grafo multiagente, com o contexto real de quem pergunta.

Quem chama (a API) envia os dados já calculados; o serviço não consulta banco de pessoas. Anexos vivem num
diretório temporário apenas durante a chamada e nada do que chega é guardado ou registrado em log.
"""
from __future__ import annotations

import base64
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from pandora_rag.agents.artifact_store import ArtifactStore
from pandora_rag.agents.graph import GrafoPandora
from pandora_rag.agents.models import (
    ContextoPessoa,
    InspecaoFraude,
    ResultadoMultiagente,
)
from pandora_rag.agents.specialists import Redator
from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, RE_CITACAO
from pandora_rag.generate.revisadas import MENSAGEM_SEM_GARANTIA

MAX_MENSAGEM = 2000
MAX_ANEXO_BASE64 = 7_000_000  # os 5 MB que a API aceita, em base64
_TIPO_DE_MIDIA = {"imagem": "imagem_documento", "pdf": "pdf_documento", "audio": "audio_voz"}


class AnexoEntrada(BaseModel):
    tipo: Literal["imagem", "pdf", "audio"]
    nome: str = Field(min_length=1, max_length=128)
    mime_type: str = Field(min_length=3, max_length=64)
    conteudo_base64: str = Field(min_length=1, max_length=MAX_ANEXO_BASE64, repr=False)


class AgenteEntrada(BaseModel):
    mensagem: str = Field(default="", max_length=MAX_MENSAGEM)
    contexto: ContextoPessoa | None = None
    anexos: list[AnexoEntrada] = Field(default_factory=list, max_length=2)
    linha_digitavel: str | None = Field(default=None, max_length=256)
    qrcode_pix: str | None = Field(default=None, max_length=4096)
    gerar_audio: bool = False
    k: int = Field(default=3, ge=1, le=10)

    @model_validator(mode="after")
    def _algo_para_analisar(self) -> AgenteEntrada:
        if not (self.mensagem.strip() or self.anexos or self.linha_digitavel or self.qrcode_pix):
            raise ValueError("envie uma mensagem, um anexo, uma linha digitável ou um código Pix")
        return self


class CitacaoAgenteSaida(BaseModel):
    n: int
    norma: str
    artigo: str | None = None
    link: str
    trecho: str
    pagina: int | None = None
    ressalva: str | None = None
    origem: Literal["corpus", "web"] = "corpus"
    consultado_em: str | None = None
    data_coleta: str | None = None


class BoletoSaida(BaseModel):
    suspeito: bool
    motivos: list[str]
    codigo_banco: str | None = None
    valor_centavos: int | None = None
    linha_valida: bool


class PixSaida(BaseModel):
    suspeito: bool
    motivos: list[str]
    tipo_chave: str | None = None
    valor_centavos: int | None = None
    recebedor: str | None = None


class VerificacaoSaida(BaseModel):
    """Veredito sobre um documento. `lido` falso significa que nada pôde ser conferido: não é um aval."""

    lido: bool
    fraude: bool
    motivos: list[str]
    sinais: list[str]
    boleto: BoletoSaida | None = None
    pix: PixSaida | None = None
    instrucao_oculta_bloqueada: bool = False
    roteiro_med: list[str]
    prazo_med_dias: int
    id_fim_a_fim: str | None = None


class AgenteSaida(BaseModel):
    texto: str
    abstencao: bool
    citacoes: list[CitacaoAgenteSaida]
    modelo: str
    latencia_s: float
    origem_resposta: Literal["corpus", "web", "misto"] = "corpus"
    aviso: str | None = None
    crise: bool = False
    bloqueio_cvm: bool = False
    agentes: list[str]
    transcricao: str | None = None
    resumo_falado: str = ""
    audio_wav_base64: str | None = None
    verificacao: VerificacaoSaida | None = None
    pode_contestar_pix: bool = False
    """Há golpe em Pix relatado ou indicado: quem exibe pode oferecer os dados para o pedido de devolução."""


class AnexoInvalido(ValueError):
    """O anexo não pôde ser aceito; a mensagem não carrega conteúdo do arquivo."""


def executar_agente(
    grafo: GrafoPandora,
    entrada: AgenteEntrada,
    redator: Redator,
    llm_agentes: str | None = None,
    vlm: str | None = None,
) -> AgenteSaida:
    with ArtifactStore() as store:
        midias = []
        for anexo in entrada.anexos:
            try:
                conteudo = base64.b64decode(anexo.conteudo_base64, validate=True)
            except ValueError:  # cobre `binascii.Error` e texto fora do ASCII
                raise AnexoInvalido("anexo não está em base64") from None
            try:
                midias.append(
                    store.registrar_bytes(
                        conteudo,
                        tipo=_TIPO_DE_MIDIA[anexo.tipo],
                        nome_original=anexo.nome,
                        mime_type=anexo.mime_type,
                    )
                )
            except ValueError as erro:
                raise AnexoInvalido(str(erro)) from None

        falar = entrada.gerar_audio and grafo.sintetizador_voz.disponivel
        resultado = grafo.executar(
            consulta=entrada.mensagem,
            contexto=entrada.contexto,
            linha_digitavel=entrada.linha_digitavel,
            qrcode_pix=entrada.qrcode_pix,
            midias=midias,
            artifact_store=store,
            llm=llm_agentes,
            vlm=vlm,
            vlm_independente=True,
            redator=redator,
            listar_trechos=False,
            gerar_audio_tts=falar,
        )
        audio = None
        if resultado.audio_saida is not None:
            audio = base64.b64encode(store.obter_bytes(resultado.audio_saida.artefato_id)).decode("ascii")

    return _saida(resultado, entrada, audio)


def _saida(r: ResultadoMultiagente, entrada: AgenteEntrada, audio: str | None) -> AgenteSaida:
    veredito = r.veredito
    citados = {int(m.group(1)) for m in RE_CITACAO.finditer(r.resposta_final)}
    citacoes = [c for c in (r.evidencias.citacoes if r.evidencias else []) if c.n in citados]
    com_documento = bool(entrada.linha_digitavel or entrada.qrcode_pix) or any(
        a.tipo != "audio" for a in entrada.anexos
    )
    return AgenteSaida(
        texto=r.resposta_final,
        abstencao=any(m in r.resposta_final for m in (MENSAGEM_ABSTENCAO, MENSAGEM_SEM_GARANTIA)),
        citacoes=[CitacaoAgenteSaida(**c.model_dump(exclude={"score"})) for c in citacoes],
        modelo=r.modelo_resposta or (r.modelo_llm if r.modelo_llm != "offline" else None) or "regras",
        latencia_s=round(r.latencia_s, 2),
        origem_resposta=r.origem_resposta,
        aviso=r.aviso_resposta if citacoes else None,
        crise=bool(veredito and veredito.crise_acionada),
        bloqueio_cvm=bool(veredito and veredito.bloqueio_cvm_acionado),
        agentes=list(r.agentes_acionados),
        transcricao=r.percepcao.transcricao_voz_mascarada if r.percepcao else None,
        resumo_falado=r.resumo_falado_tts,
        audio_wav_base64=audio,
        verificacao=_verificacao(r) if com_documento else None,
        pode_contestar_pix=bool(r.inspecao_fraude and r.inspecao_fraude.roteiro_med_pix),
    )


def _verificacao(r: ResultadoMultiagente) -> VerificacaoSaida:
    inspecao = r.inspecao_fraude or InspecaoFraude()
    visual = r.percepcao.visual if r.percepcao else None
    leu_imagem = visual is not None and (
        visual.tipo_visual != "outro"
        or visual.valor_impresso_centavos is not None
        or visual.banco_impresso_no_layout is not None
        or bool(visual.sinais_engenharia_social)
    )
    lido = bool(inspecao.boleto or inspecao.pix_brcode or inspecao.texto_sanitizado or leu_imagem)
    boleto = inspecao.boleto
    pix = inspecao.pix_brcode
    return VerificacaoSaida(
        lido=lido or inspecao.fraude_detectada,
        fraude=inspecao.fraude_detectada,
        motivos=list(dict.fromkeys(inspecao.alertas)),
        sinais=list(inspecao.sinais_engenharia_social),
        boleto=BoletoSaida(
            suspeito=boleto.suspeito,
            motivos=boleto.motivos,
            codigo_banco=boleto.codigo_banco_extraido,
            valor_centavos=boleto.valor_boleto_centavos,
            linha_valida=boleto.tamanho_valido and boleto.digito_verificador_valido,
        )
        if boleto
        else None,
        pix=PixSaida(
            suspeito=pix.suspeito,
            motivos=pix.motivos,
            tipo_chave=pix.tipo_chave,
            valor_centavos=pix.valor_centavos,
            recebedor=pix.nome_recebedor_mascarado,
        )
        if pix
        else None,
        instrucao_oculta_bloqueada=inspecao.injection_detectada,
        roteiro_med=inspecao.roteiro_med_pix,
        prazo_med_dias=inspecao.prazo_med_dias,
        id_fim_a_fim=visual.id_fim_a_fim if visual else None,
    )
