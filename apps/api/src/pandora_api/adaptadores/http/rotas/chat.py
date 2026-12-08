"""Elpis: conversa pelos agentes (com os números de quem pergunta, anexos e voz) e conferência de documentos.

Pede conta: a resposta usa dados pessoais. Nada da conversa nem dos arquivos é guardado.
"""

import asyncio
import base64
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep, limite_de_chat, limite_de_preparo
from pandora_api.adaptadores.http.esquemas import (
    BoletoConferidoSaida,
    CitacaoSaida,
    ConferenciaDeLojaSaida,
    ConferenciaSaida,
    PerguntaChat,
    PixConferidoSaida,
    PreparoDoChat,
    RespostaChat,
    SimulacaoNaConversa,
    SinalDaLojaSaida,
    VerificacaoSaida,
)
from pandora_api.adaptadores.http.problemas import Problema, problema_de, respostas
from pandora_api.adaptadores.http.rotas.comum import simulacao
from pandora_api.dominio.conversa import (
    TAMANHO_MAXIMO_DO_ANEXO,
    Anexo,
    SimulacaoPedida,
    TipoDeAnexo,
    Verificacao,
    identificar_anexo,
)
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.loja import Anuncio, Pagamento
from pandora_api.portas.assistente import RespostaElpis

router = APIRouter(tags=["chat"], responses=respostas(401, 429, 503), dependencies=[Depends(limite_de_chat)])

preparo = APIRouter(tags=["chat"], responses=respostas(401, 422, 429), dependencies=[Depends(limite_de_preparo)])

_LIMITE_MB = TAMANHO_MAXIMO_DO_ANEXO // (1024 * 1024)
_log = logging.getLogger(__name__)


def saida_do_chat(r: RespostaElpis) -> RespostaChat:
    return RespostaChat(
        texto=r.texto,
        abstencao=r.abstencao,
        citacoes=[CitacaoSaida.model_validate(c) for c in r.citacoes],
        crise=r.crise,
        modelo=r.modelo,
        origem_resposta=r.origem_resposta,
        aviso=r.aviso,
        bloqueio_cvm=r.bloqueio_cvm,
        agentes=list(r.agentes),
        transcricao=r.transcricao,
        resumo_falado=r.resumo_falado,
        audio_wav_base64=base64.b64encode(r.audio_wav).decode("ascii") if r.audio_wav else None,
        verificacao=VerificacaoSaida(
            **_campos_da_verificacao(r.verificacao), contatos_avisados=r.contatos_avisados
        )
        if r.verificacao
        else None,
        pode_contestar_pix=r.pode_contestar_pix,
        simulacao=_simulacao_na_conversa(r.simulacao) if r.simulacao else None,
        simulou_troca=r.simulou_troca,
    )


def _simulacao_na_conversa(s: SimulacaoPedida) -> SimulacaoNaConversa:
    return SimulacaoNaConversa(
        aporte_mensal_centavos=s.aporte_mensal_centavos,
        valor_inicial_centavos=s.valor_inicial_centavos,
        cenarios=[simulacao(c) for c in s.cenarios],
    )


def _campos_da_verificacao(v: Verificacao) -> dict:
    return {
        "veredito": v.veredito,
        "lido": v.lido,
        "motivos": list(v.motivos),
        "sinais": list(v.sinais),
        "boleto": BoletoConferidoSaida.model_validate(v.boleto) if v.boleto else None,
        "pix": PixConferidoSaida.model_validate(v.pix) if v.pix else None,
        "instrucao_oculta_bloqueada": v.instrucao_oculta_bloqueada,
        "roteiro_med": list(v.roteiro_med),
        "prazo_med_dias": v.prazo_med_dias,
        "id_fim_a_fim": v.id_fim_a_fim,
    }


def _anexo(arquivo: UploadFile) -> Anexo:
    # Um byte além do limite basta para saber se passou, sem carregar um arquivo enorme na memória.
    return identificar_anexo(arquivo.filename or "arquivo", arquivo.file.read(TAMANHO_MAXIMO_DO_ANEXO + 1))


@router.post(
    "/chat",
    summary="Perguntar à Elpis (RF09)",
    description=(
        "A pergunta passa pelos agentes. A parte sobre leis e regras vem só das fontes oficiais, com citação; os "
        "números são os dos cálculos do PANDORA, e só com consentimento para `diagnostico_financeiro`. Sem fonte "
        "suficiente, devolve `abstencao`. Sinais de crise devolvem `crise` e os contatos de apoio, sem consultar o "
        "modelo. Pode levar mais de 10 s."
    ),
)
def perguntar(dados: PerguntaChat, usuario: UsuarioDep, c: ConteinerDep) -> RespostaChat:
    return saida_do_chat(c.chat.conversar(usuario.id, dados.pergunta, gerar_audio=dados.gerar_audio))


@router.post(
    "/chat/fluxo",
    summary="Perguntar à Elpis vendo a resposta enquanto ela é escrita",
    description=(
        "O mesmo `/chat`, em Server-Sent Events (`text/event-stream`). `parcial` traz `{texto}`, um pedaço do "
        "rascunho da resposta, assim que o modelo o escreve; `reinicio` pede para apagar o rascunho; `final` traz a "
        "mesma `RespostaChat` do `/chat`, que substitui o rascunho (pode mudar depois da conferência das fontes e "
        "do compliance); `erro` traz um problema RFC 9457. Crise, contas e documentos chegam direto no `final`."
    ),
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Eventos parcial, reinicio, final e erro."}},
)
async def perguntar_em_fluxo(dados: PerguntaChat, usuario: UsuarioDep, c: ConteinerDep) -> StreamingResponse:
    laco = asyncio.get_running_loop()
    fila: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()

    def emitir(evento: str, dados_do_evento: dict) -> None:
        laco.call_soon_threadsafe(fila.put_nowait, (evento, json.dumps(dados_do_evento, ensure_ascii=False)))

    def ao_parcial(evento: str, texto: str) -> None:
        emitir(evento, {"texto": texto} if evento == "parcial" else {})

    def trabalhar() -> None:
        try:
            r = c.chat.conversar(usuario.id, dados.pergunta, gerar_audio=dados.gerar_audio, ao_parcial=ao_parcial)
            emitir("final", saida_do_chat(r).model_dump(mode="json"))
        except Exception as exc:  # noqa: BLE001 - a resposta já começou: o erro vira evento, como o tratador faria
            problema = problema_de(exc)
            if problema is None:
                _log.warning("chat em fluxo falhou: %s", type(exc).__name__)
                problema = Problema(
                    type="urn:pandora:erro:elpis-indisponivel", title="A Elpis não está disponível agora.", status=503
                )
            emitir("erro", problema.model_dump(exclude_none=True))
        finally:
            laco.call_soon_threadsafe(fila.put_nowait, None)

    tarefa = asyncio.ensure_future(run_in_threadpool(trabalhar))

    async def eventos():
        while (item := await fila.get()) is not None:
            yield f"event: {item[0]}\ndata: {item[1]}\n\n"
        await tarefa

    return StreamingResponse(
        eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post(
    "/chat/anexos",
    summary="Perguntar à Elpis com foto, PDF ou áudio",
    description=(
        f"Um arquivo de até {_LIMITE_MB} MB: PNG, JPG, WEBP, PDF ou áudio. Com uma foto ou PDF, `audio` pode levar "
        "a pergunta falada, no mesmo limite. O áudio é transcrito no próprio servidor. O conteúdo é tratado só como "
        "dado e não é guardado."
    ),
    responses=respostas(413, 422),
)
def perguntar_com_anexo(
    usuario: UsuarioDep,
    c: ConteinerDep,
    arquivo: Annotated[UploadFile, File()],
    pergunta: Annotated[str, Form(max_length=2000)] = "",
    gerar_audio: Annotated[bool, Form()] = False,
    audio: Annotated[UploadFile | None, File(description="A pergunta gravada, junto de uma foto ou PDF.")] = None,
) -> RespostaChat:
    anexo = _anexo(arquivo)
    fala = _anexo(audio) if audio is not None else None
    if fala is not None and (fala.tipo != TipoDeAnexo.AUDIO or anexo.tipo == TipoDeAnexo.AUDIO):
        raise RespostaInvalida("Junto de um áudio, envie uma foto, um print ou um PDF.")
    return saida_do_chat(c.chat.conversar(usuario.id, pergunta, anexo, gerar_audio, audio=fala))


@router.post(
    "/verificacoes",
    tags=["protecao"],
    summary="Conferir um boleto, print ou código Pix (RF08)",
    description=(
        f"Envie ao menos um: `arquivo` (foto, print ou PDF, até {_LIMITE_MB} MB), `linha_digitavel` ou `qrcode_pix`. "
        "Confere os dígitos da linha digitável, o código Pix, o CNPJ e sinais de golpe. O documento não é guardado. "
        "Com sinal de golpe, os contatos de confiança escolhidos para esse aviso ficam sabendo, sem ver o documento."
    ),
    responses=respostas(413, 422),
)
def conferir_documento(
    usuario: UsuarioDep,
    c: ConteinerDep,
    arquivo: Annotated[UploadFile | None, File()] = None,
    linha_digitavel: Annotated[str | None, Form(max_length=256)] = None,
    qrcode_pix: Annotated[str | None, Form(max_length=4096)] = None,
) -> ConferenciaSaida:
    anexo = _anexo(arquivo) if arquivo is not None else None
    if anexo is not None and anexo.tipo == TipoDeAnexo.AUDIO:
        raise RespostaInvalida("Para conferir um documento, envie uma foto, um print ou um PDF.")
    resposta = c.chat.verificar(usuario.id, anexo, linha_digitavel, qrcode_pix)
    return ConferenciaSaida(
        **_campos_da_verificacao(resposta.verificacao),
        contatos_avisados=resposta.contatos_avisados,
        explicacao=resposta.texto,
    )


@router.post(
    "/lojas/verificacao",
    tags=["protecao"],
    summary="Conferir uma loja ou um anúncio antes de pagar (RF07)",
    description=(
        "Envie ao menos um: `link`, `texto`, `cnpj` ou `arquivo` (print ou foto do anúncio). Confere quatro sinais: "
        "pagamento só por Pix para pessoa, CNPJ ausente ou divergente, site registrado há pouco tempo e desconto alto "
        "com pressa. Para as bases públicas (BrasilAPI e RDAP) vão só o CNPJ e o domínio. Nada é guardado."
    ),
    responses=respostas(413, 422),
)
def conferir_loja(
    usuario: UsuarioDep,
    c: ConteinerDep,
    arquivo: Annotated[UploadFile | None, File()] = None,
    link: Annotated[str | None, Form(max_length=2048)] = None,
    texto: Annotated[str, Form(max_length=8000)] = "",
    cnpj: Annotated[str | None, Form(max_length=20)] = None,
    sem_cnpj: Annotated[bool, Form(description="Procurou no site e não achou CNPJ.")] = False,
    pagamento: Annotated[Pagamento, Form()] = Pagamento.NAO_SEI,
    desconto_percentual: Annotated[int | None, Form(ge=0, le=100)] = None,
    pressa: Annotated[bool, Form(description="Há contagem regressiva ou aviso de que acaba logo.")] = False,
) -> ConferenciaDeLojaSaida:
    anuncio = Anuncio(
        (link or "").strip() or None, texto, (cnpj or "").strip() or None, sem_cnpj, pagamento, desconto_percentual,
        pressa,
    )
    v = c.loja.verificar(anuncio, _anexo(arquivo) if arquivo is not None else None)
    return ConferenciaDeLojaSaida(
        risco=v.risco,
        veredito=v.veredito,
        conselho=v.conselho,
        sinais=[SinalDaLojaSaida.model_validate(s) for s in v.sinais],
        cnpj_consultado=v.cnpj_consultado,
        dominio_consultado=v.dominio_consultado,
    )


@preparo.post(
    "/chat/preparar",
    summary="Adiantar a resposta enquanto a pessoa digita",
    description=(
        "Leva o texto digitado até agora ao RAG, que adianta a busca das fontes. Não devolve resposta, não usa os "
        "dados da pessoa e não guarda o texto. Chamar é opcional; o limite é separado do de `/chat`."
    ),
    status_code=204,
)
def preparar_resposta(dados: PreparoDoChat, usuario: UsuarioDep, c: ConteinerDep) -> None:
    c.chat.preparar(dados.pergunta)
