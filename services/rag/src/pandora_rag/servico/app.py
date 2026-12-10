"""Serviço HTTP do RAG: carrega os modelos uma vez e responde perguntas com fontes.

A API do PANDORA chama este serviço; o front nunca fala com ele direto.
"""
from __future__ import annotations

import asyncio
import base64
import hmac
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from contextlib import ExitStack, asynccontextmanager, closing
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import Leitura
from pydantic import BaseModel, Field

from pandora_rag.agents.graph import GrafoPandora
from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, SISTEMA, Resposta, preparar, responder
from pandora_rag.generate import fluxo
from pandora_rag.generate.cache import CacheDeRespostas
from pandora_rag.generate.normas import NormasConhecidas
from pandora_rag.generate.pii import mascarar
from pandora_rag.generate.revisadas import fontes_citadas_fora_do_indice, resposta_revisada
from pandora_rag.ingest.agenda import (
    FonteEmExecucaoError,
    FonteNaoEncontradaError,
    SemVersaoAnteriorError,
)
from pandora_rag.ingest.consulta_web import faixa
from pandora_rag.ingest.fontes import ID_VALIDO
from pandora_rag.rastreio import iniciar as iniciar_rastreio
from pandora_rag.rastreio import trecho
from pandora_rag.servico.agente import (
    MAX_ANEXO_BASE64,
    AgenteEntrada,
    AgenteSaida,
    AnexoInvalido,
    executar_agente,
)
from pandora_rag.servico.monitoramento import registrar_evento, registrar_monitoramento

logger = logging.getLogger("pandora.servico")

MAX_PERGUNTA = 2000
MAX_CONTEXTO = 4000
MAX_PDF_BASE64 = 7_000_000  # os 5 MB que a API aceita, em base64
MIN_PREPARO = 12  # menos que isso ainda não diz sobre o que é a pergunta


class PerguntaEntrada(BaseModel):
    pergunta: str = Field(min_length=1, max_length=MAX_PERGUNTA)
    contexto: str | None = Field(default=None, max_length=MAX_CONTEXTO)
    k: int = Field(default=3, ge=1, le=10)


class TemaDeLicaoEntrada(BaseModel):
    """Tema de uma lição nova do "Aprender mais". Só o assunto: nada sobre a pessoa."""

    id: str = Field(min_length=1, max_length=80)
    titulo: str = Field(min_length=1, max_length=80)
    busca: str = Field(min_length=1, max_length=300)
    guia: str = Field(min_length=1, max_length=300)
    k: int = Field(default=4, ge=1, le=10)


class LicaoGeradaSaida(BaseModel):
    licao: dict | None = Field(description="No formato de `trilha.v1.json`; `null` quando as fontes não bastam.")


class CitacaoSaida(BaseModel):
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


class RespostaSaida(BaseModel):
    texto: str
    abstencao: bool
    motivo: str
    citacoes: list[CitacaoSaida]
    modelo: str
    latencia_s: float
    faixa: Literal["alta", "ambigua", "baixa"] | None = None  # adequação do corpus à pergunta
    origem_resposta: Literal["corpus", "web", "misto"] = "corpus"
    aviso: str | None = None


class Saude(BaseModel):
    estado: str
    pronto: bool
    chunks: int | None = None
    versao_corpus: str | None = None
    recarregando: bool | None = None
    consulta_web: dict | None = None
    cache: dict[str, int] | None = None
    classificadores: list[str] | None = None
    fontes_citadas_fora_do_indice: list[str] | None = Field(
        None, description="Fontes que os textos fixos citam e o índice não tem: as seções delas saem das respostas."
    )


class Recarga(BaseModel):
    estado: str
    chunks: int | None = None
    versao_corpus: str | None = None


class WebhookColetaEntrada(BaseModel):
    fonte_id: str = Field(min_length=1, max_length=120)


class ColetaFonteSaida(BaseModel):
    fonte_id: str
    situacao: str
    mudou: bool
    chunks_atualizados: int
    versao_corpus: str | None = None
    recarregado: bool = False


class RollbackFonteSaida(BaseModel):
    fonte_id: str
    chunks_restaurados: int
    versao_corpus: str | None = None
    recarregado: bool = False


class OcrEntrada(BaseModel):
    conteudo_base64: str = Field(min_length=1, max_length=MAX_PDF_BASE64)


class ParcelaOcr(BaseModel):
    numero: int
    total: int


class TransacaoOcr(BaseModel):
    conta_id: str
    data_hora: str
    valor_centavos: int
    forma_pagamento: str
    descricao_mascarada: str
    descricao_original: str = Field(
        "", repr=False, description="Com PII: a API usa só em memória, para classificar. Nunca guardar."
    )
    parcela: ParcelaOcr | None = None


class OcrSaida(BaseModel):
    transacoes: list[TransacaoOcr]
    avisos: list[str]
    reconciliado: bool | None
    divergencia_centavos: int


class TextoDeImagemSaida(BaseModel):
    texto: str


class TranscricaoEntrada(BaseModel):
    conteudo_base64: str = Field(min_length=1, max_length=MAX_ANEXO_BASE64, repr=False)


class TranscricaoSaida(BaseModel):
    texto: str = Field(description="O que foi dito, já sem dado pessoal. Vazio quando não há fala.")


class PreparoEntrada(BaseModel):
    """O que a pessoa digitou até agora. Serve para adiantar a busca; nada é guardado."""

    pergunta: str = Field(min_length=MIN_PREPARO, max_length=MAX_PERGUNTA, repr=False)
    k: int = Field(default=3, ge=1, le=10)


class PreparoSaida(BaseModel):
    aceito: bool


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def versao_de(retriever) -> str | None:
    regs = getattr(retriever, "registros", None) or []
    return getattr(regs[0], "versao_corpus", None) if regs else None


def motivo_da(resp: Resposta) -> str:
    if not resp.abstencao:
        return "ok"
    return "portao" if resp.modelo == "portao" else "llm"


def pergunta_para_llm(pergunta: str, contexto: str | None) -> str:
    """O contexto (por exemplo, a questão de uma lição) orienta a resposta, mas nunca vira fonte."""
    if not contexto:
        return pergunta
    return f"CONTEXTO DA CONVERSA (não é fonte):\n{contexto.strip()}\n\n{pergunta}"


def _exigir_token(app: FastAPI) -> None:
    """Com PANDORA_RAG_TOKEN definido, todo pedido (menos /saude) precisa de `Authorization: Bearer <token>`.
    Serve para o RAG rodar fora da rede local, atrás de uma VPN ou túnel; sem a variável, nada muda."""
    token = os.environ.get("PANDORA_RAG_TOKEN", "").strip()
    if not token:
        return
    esperado = f"Bearer {token}".encode()

    @app.middleware("http")
    async def _conferir(request, call_next):
        if request.url.path != "/saude" and not hmac.compare_digest(
            request.headers.get("authorization", "").encode(), esperado
        ):
            return JSONResponse({"detail": "não autorizado"}, status_code=401)
        return await call_next(request)


def criar_app(
    montar_retriever: Callable[[], object],
    montar_gateway: Callable[[], object],
    llm: str,
    limiar_abstencao: float | None,
    recarregar: Callable[[object], object] | None = None,
    token_admin: str | None = None,
    registrar_lacuna: Callable[[str, str, float | None], None] | None = None,
    consulta=None,
    limiar_alto: float | None = None,
    ler_escaneado: Callable[[bytes], Leitura] | None = None,
    llm_agentes: str | None = None,
    vlm: str | None = None,
    ligar_classificadores: Callable[[object], list[str]] | None = None,
    transcrever: Callable[[bytes], str] | None = None,
    ler_anuncio: Callable[[bytes], str] | None = None,
    token_webhook: str | None = None,
    reprocessar_fonte: Callable[[str], dict] | None = None,
    rollback_fonte: Callable[[str], dict] | None = None,
) -> FastAPI:
    """`recarregar(antigo) -> novo` monta o retriever de novo depois de uma reindexação.
    Sem `token_admin`, o /recarregar só aceita chamadas da própria máquina.

    No /agente, `llm_agentes` liga o modelo dentro de cada agente (sem ele, os agentes decidem por regras e o
    modelo só redige a resposta com fontes) e `vlm` é o modelo que lê imagens."""
    estado: dict = {"retriever": None, "gateway": None, "erro": None, "recarregando": False, "grafo": None}
    trava = threading.Lock()  # a conexão com o pgvector é única
    trava_ocr = threading.Lock()  # um modelo visual na memória: uma leitura por vez
    trava_voz = threading.Lock()  # um modelo de fala: uma transcrição por vez

    def _vetor_da_pergunta(pergunta: str):
        """O mesmo embedding da busca. Sem embedder (serviço de teste), o cache compara só as palavras."""
        embedder = getattr(estado["retriever"], "embedder", None)
        return embedder.consultas([pergunta])[0] if embedder is not None else None

    cache = CacheDeRespostas(vetorizar=_vetor_da_pergunta)

    def _ligar_classificadores() -> None:
        if ligar_classificadores is None:
            return
        try:
            estado["classificadores"] = ligar_classificadores(estado["retriever"])
        except Exception as exc:  # sem eles, as regras continuam decidindo
            logger.warning("classificadores não carregaram: %s: %s", type(exc).__name__, exc)

    def _conferir_fontes_citadas(retriever) -> None:
        """Um índice velho tira seções inteiras das respostas sem erro nenhum: avisa no log e em /saude."""
        faltam = fontes_citadas_fora_do_indice(getattr(retriever, "registros", []))
        estado["fontes_fora"] = faltam or None
        if faltam:
            logger.warning(
                "o índice não tem %d fonte(s) citada(s) pelos textos fixos (%s); as seções delas saem das "
                "respostas. Reindexe (docs/rag/11-guia-operacao.md).",
                len(faltam),
                ", ".join(faltam),
            )

    def carregar() -> None:
        iniciar_rastreio()
        try:
            estado["retriever"] = montar_retriever()
            estado["gateway"] = montar_gateway()
        except Exception as exc:  # o serviço sobe e informa o erro em /saude
            estado["erro"] = f"{type(exc).__name__}: {exc}"
            return
        _conferir_fontes_citadas(estado["retriever"])
        with trava:
            _ligar_classificadores()
            _aquecer("Pergunta de aquecimento.", [])

    def _aquecer(pergunta: str, hits, so_se_carregado: bool = False) -> None:
        """Adiantamento é só ganho de tempo: uma falha aqui não afeta nenhuma resposta."""
        try:
            preparar(estado["gateway"], llm, pergunta, hits, so_se_carregado)
        except Exception as exc:
            logger.warning("aquecimento do modelo falhou: %s", type(exc).__name__)

    @asynccontextmanager
    async def ciclo(_: FastAPI):
        # carrega em segundo plano para /saude responder já durante o aquecimento
        threading.Thread(target=carregar, daemon=True).start()
        yield

    app = FastAPI(title="PANDORA RAG", version="0.1.0", lifespan=ciclo)
    registrar_monitoramento(app)
    _exigir_token(app)

    @app.get("/saude", response_model=Saude, response_model_exclude_none=True)
    def saude() -> Saude:
        if estado["erro"]:
            return Saude(estado=estado["erro"], pronto=False)
        pronto = estado["retriever"] is not None
        n = len(estado["retriever"].registros) if pronto else None
        return Saude(estado="pronto" if pronto else "carregando", pronto=pronto, chunks=n,
                     versao_corpus=versao_de(estado["retriever"]) if pronto else None,
                     recarregando=estado["recarregando"] or None,
                     consulta_web=consulta.saude() if consulta is not None and consulta.config.ligada else None,
                     cache=cache.estado() if pronto else None, classificadores=estado.get("classificadores"),
                     fontes_citadas_fora_do_indice=estado.get("fontes_fora"))

    @app.post("/recarregar", response_model=Recarga, response_model_exclude_none=True)
    async def recarregar_indice(request: Request) -> Recarga:
        """Troca o índice em memória pelo da tabela atual, sem reiniciar o serviço nem recarregar modelos."""
        if token_admin:
            if not hmac.compare_digest(request.headers.get("x-pandora-admin", ""), token_admin):
                raise HTTPException(403, "token de administração inválido")
        elif (request.client.host if request.client else "") not in LOOPBACK:
            raise HTTPException(403, "recarga só pela própria máquina")
        if recarregar is None:
            raise HTTPException(501, "recarga não configurada")
        if estado["retriever"] is None:
            raise HTTPException(503, "RAG ainda carregando os modelos")
        if estado["recarregando"]:
            raise HTTPException(409, "já existe uma recarga em andamento")
        estado["recarregando"] = True
        try:
            # monta o novo fora da trava: as perguntas continuam respondidas pelo índice antigo
            novo = await run_in_threadpool(recarregar, estado["retriever"])
            with trava:
                estado["retriever"] = novo
                cache.limpar()
        except Exception as exc:
            raise HTTPException(500, f"falha na recarga: {type(exc).__name__}: {exc}") from exc
        finally:
            estado["recarregando"] = False
        _conferir_fontes_citadas(novo)
        return Recarga(estado="recarregado", chunks=len(novo.registros), versao_corpus=versao_de(novo))

    def _autorizar_webhook(request: Request) -> None:
        esperado = token_webhook or token_admin
        if not esperado:
            raise HTTPException(403, "credencial inválida")
        fornecido = request.headers.get("x-pandora-admin", "")
        if not fornecido:
            auth = request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                fornecido = auth[7:].strip()
        if not fornecido or not hmac.compare_digest(fornecido.encode("utf-8"), esperado.encode("utf-8")):
            raise HTTPException(403, "credencial inválida")

    def _validar_fonte_id(fonte_id: str) -> None:
        if len(fonte_id) > 120 or not ID_VALIDO.fullmatch(fonte_id):
            raise HTTPException(422, "identificador de fonte inválido")

    async def _recarregar_se_ativo() -> bool:
        if recarregar is None or estado["retriever"] is None:
            return False
        if estado["recarregando"]:
            return False
        estado["recarregando"] = True
        try:
            novo = await run_in_threadpool(recarregar, estado["retriever"])
            with trava:
                estado["retriever"] = novo
                cache.limpar()
            return True
        finally:
            estado["recarregando"] = False

    async def _executar_coleta_fonte(fonte_id: str, request: Request) -> ColetaFonteSaida:
        _autorizar_webhook(request)
        _validar_fonte_id(fonte_id)
        if reprocessar_fonte is None:
            raise HTTPException(501, "reprocessamento por fonte não configurado")
        try:
            res = await run_in_threadpool(reprocessar_fonte, fonte_id)
        except FonteNaoEncontradaError as exc:
            raise HTTPException(404, str(exc)) from None
        except FonteEmExecucaoError as exc:
            raise HTTPException(409, str(exc)) from None
        except Exception as exc:
            logger.warning("coleta da fonte %s falhou: %s: %s", fonte_id, type(exc).__name__, exc)
            raise HTTPException(502, f"falha ao coletar fonte: {type(exc).__name__}") from exc
        recarregado = await _recarregar_se_ativo() if res.get("mudou") else False
        return ColetaFonteSaida(**res, recarregado=recarregado)

    @app.post("/coletar/{fonte_id}", response_model=ColetaFonteSaida)
    async def coletar_fonte_endpoint(fonte_id: str, request: Request) -> ColetaFonteSaida:
        """Webhook interno autenticado: reprocessa somente a fonte pedida e recarrega o índice."""
        return await _executar_coleta_fonte(fonte_id, request)

    @app.post("/webhook/coletar", response_model=ColetaFonteSaida)
    async def webhook_coletar_endpoint(entrada: WebhookColetaEntrada, request: Request) -> ColetaFonteSaida:
        """Webhook interno autenticado (corpo JSON): reprocessa somente a fonte pedida."""
        return await _executar_coleta_fonte(entrada.fonte_id, request)

    @app.post("/rollback/{fonte_id}", response_model=RollbackFonteSaida)
    async def rollback_fonte_endpoint(fonte_id: str, request: Request) -> RollbackFonteSaida:
        """Restaura apenas `fonte_id` para a versão em `chunks_anterior` sem afetar outras fontes."""
        _autorizar_webhook(request)
        _validar_fonte_id(fonte_id)
        if rollback_fonte is None:
            raise HTTPException(501, "rollback por fonte não configurado")
        try:
            res = await run_in_threadpool(rollback_fonte, fonte_id)
        except (FonteNaoEncontradaError, SemVersaoAnteriorError) as exc:
            raise HTTPException(404, str(exc)) from None
        except FonteEmExecucaoError as exc:
            raise HTTPException(409, str(exc)) from None
        except Exception as exc:
            logger.warning("rollback da fonte %s falhou: %s: %s", fonte_id, type(exc).__name__, exc)
            raise HTTPException(500, f"falha no rollback: {type(exc).__name__}") from exc
        recarregado = await _recarregar_se_ativo()
        return RollbackFonteSaida(**res, recarregado=recarregado)

    def _chave_do_cache(pergunta: str, contexto: str | None, k: int) -> str | None:
        """Com contexto, a resposta depende de quem pergunta: não entra no cache."""
        if contexto:
            return None
        return cache.chave(pergunta, k, versao_de(estado["retriever"]), llm, limiar_abstencao, SISTEMA)

    def _cita_norma_desconhecida(pergunta: str, hits) -> bool:
        retriever = estado["retriever"]
        if estado.get("normas_de") is not retriever:  # uma vez por índice carregado
            estado["normas"] = NormasConhecidas(getattr(retriever, "registros", None) or [])
            estado["normas_de"] = retriever
        return bool(estado["normas"].desconhecidas(pergunta, NormasConhecidas(h.registro for h in hits)))

    def _conferidor():
        """O reranker da busca confere cada frase citada (PANDORA_CHECAGEM=0 desliga)."""
        reranker = getattr(estado["retriever"], "reranker", None)
        if reranker is None or os.environ.get("PANDORA_CHECAGEM") == "0":
            return None
        return reranker.pontuar

    def _gerar(p: PerguntaEntrada, hits):
        if _cita_norma_desconhecida(p.pergunta, hits):
            return Resposta(MENSAGEM_ABSTENCAO, True, [], hits, "portao", 0.0, 0.0)
        return responder(estado["gateway"], llm, pergunta_para_llm(p.pergunta, p.contexto), hits,
                         limiar_abstencao=limiar_abstencao, pontuar=_conferidor())

    def _com_web(p: PerguntaEntrada, hits, f: str):
        """Consulta monitorada: só a pergunta (mascarada dentro da consulta) vai às buscas, nunca o contexto."""
        c = consulta.consultar(p.pergunta, f, estado["retriever"], limiar_abstencao, p.k)
        juntos = sorted([*hits, *c.hits], key=lambda h: -(h.score_rerank if h.score_rerank is not None else h.score))[: p.k]
        return c, juntos

    def _buscar_e_gerar(p: PerguntaEntrada):
        """Recupera, consulta a web se preciso e redige. Quem chama segura a `trava`."""
        with trecho("elpis.responder", "CHAIN", pergunta=p.pergunta, k=p.k) as span:
            resp, c, f, hits = _buscar_e_gerar_sem_rastreio(p)
            span.set_outputs({"texto": resp.texto, "abstencao": resp.abstencao, "faixa": f, "modelo": resp.modelo})
            return resp, c, f, hits

    def _buscar_e_gerar_sem_rastreio(p: PerguntaEntrada):
        revisada = resposta_revisada(estado["retriever"], p.pergunta)
        if revisada is not None:
            return revisada, None, "baixa" if revisada.abstencao else "alta", revisada.hits
        chave = _chave_do_cache(p.pergunta, p.contexto, p.k)
        guardada = cache.obter(chave)
        if guardada is not None:
            return guardada, None, "alta", guardada.hits
        usar_web = consulta is not None and consulta.config.ligada
        c = None
        hits = estado["retriever"].buscar(p.pergunta, p.k)
        f = faixa(hits, limiar_abstencao, limiar_alto)
        if usar_web and f != "alta":
            c, hits = _com_web(p, hits, f)
        resp = _gerar(p, hits)
        if usar_web and c is None and resp.abstencao:
            # o corpus parecia bom, mas o LLM não achou sustentação: tenta as fontes oficiais
            f = "baixa"
            c, hits = _com_web(p, hits, f)
            if c.hits:
                resp = _gerar(p, hits)
        if c is None:
            cache.guardar(chave, resp)
        return resp, c, f, hits

    def _monitorar(p: PerguntaEntrada, resp: Resposta, c, hits) -> None:
        if c is not None:
            citados = [resp.hits[x.n - 1].registro for x in resp.citacoes if x.origem == "web"] if not resp.abstencao else []
            try:
                consulta.registrar(c, not resp.abstencao, [r.link for r in citados],
                                   hits[0].score_rerank if hits and hits[0].registro.origem == "corpus" else None)
                if citados:
                    consulta.encaminhar(p.pergunta, c, citados)
            except (OSError, ValueError) as erro:  # monitoramento nunca derruba a resposta
                logger.warning("registro da consulta web falhou: %s", erro)
        if resp.abstencao and registrar_lacuna is not None:
            notas = [h.score_rerank if h.score_rerank is not None else h.score for h in hits]
            try:
                registrar_lacuna(p.pergunta, motivo_da(resp), max(notas) if notas else None)
            except OSError:
                pass  # registrar lacuna nunca pode derrubar a resposta

    def _responder(p: PerguntaEntrada) -> RespostaSaida:
        t0 = time.perf_counter()
        with trava:
            resp, c, f, hits = _buscar_e_gerar(p)
        _monitorar(p, resp, c, hits)
        return RespostaSaida(
            texto=resp.texto,
            abstencao=resp.abstencao,
            motivo=motivo_da(resp),
            citacoes=[CitacaoSaida(**c.__dict__) for c in resp.citacoes],
            modelo=resp.modelo,
            latencia_s=round(time.perf_counter() - t0, 2),
            faixa=f,
            origem_resposta=resp.origem_resposta,
            aviso=resp.aviso,
        )

    def _grafo() -> GrafoPandora:
        """Um grafo por índice carregado: a recarga troca o retriever, e o grafo é remontado sobre ele."""
        atual = estado["grafo"]
        if atual is None or atual.retriever is not estado["retriever"]:
            opcoes = {} if limiar_abstencao is None else {"limiar_abstencao": limiar_abstencao}
            atual = estado["grafo"] = GrafoPandora(retriever=estado["retriever"], origem_retriever="servico", **opcoes)
        return atual

    def _conversar(entrada: AgenteEntrada) -> AgenteSaida:
        def redator(pergunta: str) -> Resposta:
            p = PerguntaEntrada(pergunta=pergunta[:MAX_PERGUNTA], k=entrada.k)
            resp, c, _, hits = _buscar_e_gerar(p)
            _monitorar(p, resp, c, hits)
            return resp

        t0 = time.perf_counter()
        with trava:
            saida = executar_agente(_grafo(), entrada, redator, llm_agentes=llm_agentes, vlm=vlm)
        registrar_evento(
            "agente",
            agentes=saida.agentes,
            anexos=[a.tipo for a in entrada.anexos],
            abstencao=saida.abstencao,
            crise=saida.crise,
            bloqueio_cvm=saida.bloqueio_cvm,
            citacoes=len(saida.citacoes),
            origem=saida.origem_resposta,
            modelo=saida.modelo,
            s=round(time.perf_counter() - t0, 2),
        )
        return saida

    def _exigir_pronto() -> None:
        if estado["erro"]:
            raise HTTPException(503, f"RAG indisponível: {estado['erro']}")
        if estado["retriever"] is None:
            raise HTTPException(503, "RAG ainda carregando os modelos")

    @app.post("/agente/fluxo", responses={200: {"content": {"text/event-stream": {}}}})
    async def conversar_em_fluxo(entrada: AgenteEntrada) -> StreamingResponse:
        """O mesmo /agente em Server-Sent Events: `parcial` traz cada pedaço da resposta com fontes enquanto o
        modelo escreve (rascunho), `reinicio` manda apagar o rascunho, `final` traz o AgenteSaida completo (que
        substitui o rascunho) e `erro` traz `status` e `detail` quando algo falha depois de começar."""
        _exigir_pronto()
        laco = asyncio.get_running_loop()
        fila: asyncio.Queue = asyncio.Queue()

        def emitir(evento: str | None, dados: dict | None) -> None:
            laco.call_soon_threadsafe(fila.put_nowait, (evento, dados))

        def trabalhar() -> None:
            try:
                with fluxo.ouvindo(fluxo.Transmissor(emitir)):
                    saida = _conversar(entrada)
                emitir("final", saida.model_dump(mode="json"))
            except AnexoInvalido as erro:
                emitir("erro", {"status": 422, "detail": str(erro)})
            except Exception as exc:  # noqa: BLE001 - o corpo tem dados pessoais: só o tipo do erro vai ao log
                logger.warning("agente em fluxo falhou: %s", type(exc).__name__)
                emitir("erro", {"status": 502, "detail": f"falha ao responder: {type(exc).__name__}"})
            finally:
                emitir(None, None)

        tarefa = asyncio.ensure_future(run_in_threadpool(trabalhar))

        async def eventos():
            while True:
                evento, dados = await fila.get()
                if evento is None:
                    break
                yield f"event: {evento}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n"
            await tarefa

        return StreamingResponse(eventos(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/agente", response_model=AgenteSaida)
    async def conversar(entrada: AgenteEntrada) -> AgenteSaida:
        """Conversa pelo grafo multiagente: roteamento, cálculos, antifraude, fontes e compliance."""
        _exigir_pronto()
        try:
            return await run_in_threadpool(_conversar, entrada)
        except AnexoInvalido as erro:
            raise HTTPException(422, str(erro)) from None
        except Exception as exc:
            # o corpo da requisição tem dados pessoais: o log guarda só o tipo do erro
            logger.warning("agente falhou: %s", type(exc).__name__)
            registrar_evento("agente_falhou", logging.ERROR, erro=type(exc).__name__)
            raise HTTPException(502, f"falha ao responder: {type(exc).__name__}") from exc

    @app.post("/responder", response_model=RespostaSaida)
    async def responder_pergunta(p: PerguntaEntrada) -> RespostaSaida:
        if estado["erro"]:
            raise HTTPException(503, f"RAG indisponível: {estado['erro']}")
        if estado["retriever"] is None:
            raise HTTPException(503, "RAG ainda carregando os modelos")
        if not p.pergunta.strip():
            raise HTTPException(422, "pergunta vazia")
        try:
            return await run_in_threadpool(_responder, p)
        except Exception as exc:
            raise HTTPException(502, f"falha ao gerar a resposta: {type(exc).__name__}") from exc

    def _gerar_licao(tema: TemaDeLicaoEntrada) -> LicaoGeradaSaida:
        from pandora_rag.trilha import gerar_licao

        with trava:
            licao = gerar_licao(
                estado["retriever"], estado["gateway"], llm, tema.model_dump(exclude={"k"}), limiar_abstencao, tema.k
            )
        return LicaoGeradaSaida(licao=licao)

    @app.post("/trilha/licao", response_model=LicaoGeradaSaida)
    async def gerar_licao_da_trilha(tema: TemaDeLicaoEntrada) -> LicaoGeradaSaida:
        """Explicação com fontes e perguntas de cinco alternativas, cada uma com o porquê. Leva até minutos."""
        if estado["erro"]:
            raise HTTPException(503, f"RAG indisponível: {estado['erro']}")
        if estado["retriever"] is None:
            raise HTTPException(503, "RAG ainda carregando os modelos")
        try:
            return await run_in_threadpool(_gerar_licao, tema)
        except Exception as exc:
            raise HTTPException(502, f"falha ao gerar a lição: {type(exc).__name__}") from exc

    def _preparar(entrada: PreparoEntrada) -> None:
        # Quem já está respondendo tem prioridade: se o modelo está ocupado, o adiantamento é descartado.
        if not trava.acquire(blocking=False):
            return
        try:
            retriever = estado["retriever"]
            pergunta = mascarar(entrada.pergunta.strip())[0]  # a mesma limpeza que os agentes fazem
            if resposta_revisada(retriever, pergunta) is not None:
                return
            if cache.obter(_chave_do_cache(pergunta, None, entrada.k), contar=False) is not None:
                return
            hits = retriever.buscar(pergunta, entrada.k)
            if faixa(hits, limiar_abstencao, limiar_alto) != "baixa":
                _aquecer(pergunta, hits, so_se_carregado=True)  # nunca troca o modelo que está na memória
        except Exception as exc:
            logger.warning("preparo falhou: %s", type(exc).__name__)
        finally:
            trava.release()

    @app.post("/preparar", response_model=PreparoSaida, status_code=202)
    async def preparar_resposta(entrada: PreparoEntrada, tarefas: BackgroundTasks) -> PreparoSaida:
        """Adianta a busca e a leitura das fontes enquanto a pessoa digita. Não devolve resposta."""
        pronto = estado["retriever"] is not None and not estado["erro"]
        if pronto:
            tarefas.add_task(_preparar, entrada)
        return PreparoSaida(aceito=pronto)

    @app.post("/transcrever", response_model=TranscricaoSaida)
    async def transcrever_audio(entrada: TranscricaoEntrada) -> TranscricaoSaida:
        """Só a transcrição de uma fala curta, sem modelo de linguagem. O áudio não é guardado nem registrado."""
        if transcrever is None:
            raise HTTPException(501, "transcrição não configurada")
        try:
            conteudo = base64.b64decode(entrada.conteudo_base64, validate=True)
        except ValueError:  # cobre `binascii.Error` e texto fora do ASCII
            raise HTTPException(422, "conteúdo não está em base64") from None

        def _ouvir() -> str:
            with trava_voz:
                return transcrever(conteudo)

        try:
            texto = await run_in_threadpool(_ouvir)
        except (OSError, ValueError) as exc:
            logger.warning("áudio ilegível: %s", type(exc).__name__)
            raise HTTPException(422, "não consegui abrir este áudio") from None
        except Exception as exc:
            logger.warning("transcrição falhou: %s", type(exc).__name__)
            raise HTTPException(502, f"falha ao transcrever: {type(exc).__name__}") from exc
        return TranscricaoSaida(texto=texto[:MAX_PERGUNTA])

    @app.post("/ocr/extrato", response_model=OcrSaida)
    async def ler_extrato_escaneado(entrada: OcrEntrada) -> OcrSaida:
        """PDF sem texto, print ou foto de extrato: transcrito pelo modelo visual em quarentena. Nada do arquivo é
        guardado ou registrado."""
        if ler_escaneado is None:
            raise HTTPException(501, "leitura de imagem não configurada")
        try:
            conteudo = base64.b64decode(entrada.conteudo_base64, validate=True)
        except ValueError:  # cobre `binascii.Error` e texto fora do ASCII
            raise HTTPException(422, "conteúdo não está em base64") from None

        def _ler() -> Leitura:
            with trava_ocr:
                return ler_escaneado(conteudo)

        try:
            leitura = await run_in_threadpool(_ler)
        except ArquivoIlegivel as erro:
            raise HTTPException(422, str(erro)) from None
        except Exception as exc:
            logger.warning("leitura de imagem falhou: %s", type(exc).__name__)
            raise HTTPException(502, f"falha ao ler a imagem: {type(exc).__name__}") from exc
        return OcrSaida(
            transacoes=[
                TransacaoOcr.model_validate(t.como_dict() | {"descricao_original": t.descricao_original})
                for t in leitura.transacoes
            ],
            avisos=list(leitura.avisos),
            reconciliado=leitura.reconciliado,
            divergencia_centavos=leitura.divergencia_centavos,
        )

    @app.post("/ocr/texto", response_model=TextoDeImagemSaida)
    async def ler_print_de_anuncio(entrada: OcrEntrada) -> TextoDeImagemSaida:
        """O texto de um print de anúncio, transcrito pelo modelo visual em quarentena e sem dado pessoal (o CNPJ
        fica). É dado não confiável. Nada do arquivo é guardado ou registrado."""
        if ler_anuncio is None:
            raise HTTPException(501, "leitura de imagem não configurada")
        try:
            conteudo = base64.b64decode(entrada.conteudo_base64, validate=True)
        except ValueError:  # cobre `binascii.Error` e texto fora do ASCII
            raise HTTPException(422, "conteúdo não está em base64") from None

        def _ler() -> str:
            with trava_ocr:
                return ler_anuncio(conteudo)

        try:
            texto = await run_in_threadpool(_ler)
        except ArquivoIlegivel as erro:
            raise HTTPException(422, str(erro)) from None
        except Exception as exc:
            logger.warning("leitura de anúncio falhou: %s", type(exc).__name__)
            raise HTTPException(502, f"falha ao ler a imagem: {type(exc).__name__}") from exc
        return TextoDeImagemSaida(texto=texto)

    return app


def app_padrao() -> FastAPI:
    """Fábrica para `uvicorn --factory`: monta o serviço com os componentes reais."""
    import os

    from pandora_rag.agents import classificadores
    from pandora_rag.agents.ingestao_adapter import ler_anuncio, ler_documento_escaneado
    from pandora_rag.agents.perceiver import MODELO_VLM_PADRAO
    from pandora_rag.agents.voz import TranscritorVoz
    from pandora_rag.config import LIMIAR_ABSTENCAO
    from pandora_rag.montagem import (
        LLM_PADRAO,
        montar_gateway,
        montar_retriever,
        recarregar_retriever,
    )

    registrar = None
    if os.environ.get("PANDORA_REGISTRAR_LACUNAS") == "1":
        from pandora_rag.ingest.lacunas import Registrador

        registrar = Registrador()
    from pandora_rag.config import LIMIAR_ALTO
    from pandora_rag.ingest.consulta_web import Config, ConsultaMonitorada

    cfg = Config.carregar()
    consulta = ConsultaMonitorada(cfg) if cfg.ligada else None

    from pandora_rag.config import DB_URL
    from pandora_rag.index.store import PgVectorStore
    from pandora_rag.ingest.agenda import RegistroExecucoes, ReprocessadorFonte, TravaPorFonte
    from pandora_rag.montagem import MODELO_EMBEDDING

    trava_fontes = TravaPorFonte()
    registro_exec = RegistroExecucoes()
    trava_corpus = threading.Lock()
    trava_indice = threading.Lock()
    trava_embedder = threading.Lock()
    cache_embedder: dict = {"emb": None}

    def _montar_retriever_compartilhado():
        retr = montar_retriever()
        with trava_embedder:
            cache_embedder["emb"] = retr.embedder
        return retr

    def _obter_embedder():
        with trava_embedder:
            if cache_embedder["emb"] is None:
                from pandora_rag.index.embedder import Embedder

                cache_embedder["emb"] = Embedder(MODELO_EMBEDDING)
            return cache_embedder["emb"]

    def _reprocessar_fonte(fonte_id: str) -> dict:
        emb = _obter_embedder()
        with ExitStack() as stack:
            atual = PgVectorStore(DB_URL, "chunks", emb.dim)
            stack.enter_context(closing(atual.conn))
            anterior = PgVectorStore(DB_URL, "chunks_anterior", emb.dim)
            stack.enter_context(closing(anterior.conn))
            proc = ReprocessadorFonte(
                store_atual=atual,
                store_anterior=anterior,
                embedar=lambda regs: emb.passagens([r.texto_indexado(True) for r in regs]),
                registro=registro_exec,
                trava=trava_fontes,
                trava_corpus=trava_corpus,
                trava_indice=trava_indice,
            )
            return proc.reprocessar(fonte_id, origem="webhook")

    def _rollback_fonte(fonte_id: str) -> dict:
        with ExitStack() as stack:
            atual = PgVectorStore(DB_URL, "chunks")
            stack.enter_context(closing(atual.conn))
            anterior = PgVectorStore(DB_URL, "chunks_anterior")
            stack.enter_context(closing(anterior.conn))
            proc = ReprocessadorFonte(
                store_atual=atual,
                store_anterior=anterior,
                embedar=lambda regs: None,
                registro=registro_exec,
                trava=trava_fontes,
                trava_corpus=trava_corpus,
                trava_indice=trava_indice,
            )
            return proc.rollback(fonte_id, origem="webhook")

    return criar_app(_montar_retriever_compartilhado, montar_gateway, LLM_PADRAO, LIMIAR_ABSTENCAO,
                     recarregar=recarregar_retriever,
                     token_admin=os.environ.get("PANDORA_RAG_TOKEN_ADMIN") or None, registrar_lacuna=registrar,
                     consulta=consulta, limiar_alto=LIMIAR_ALTO, ler_escaneado=ler_documento_escaneado,
                     ler_anuncio=ler_anuncio,
                     llm_agentes=os.environ.get("PANDORA_LLM_AGENTES") or None,
                     vlm=os.environ.get("PANDORA_VLM") or MODELO_VLM_PADRAO,
                     ligar_classificadores=lambda r: sorted(classificadores.ativar(r.embedder.consultas).modelos),
                     transcrever=TranscritorVoz().transcrever_bytes,
                     token_webhook=os.environ.get("PANDORA_RAG_TOKEN_WEBHOOK") or None,
                     reprocessar_fonte=_reprocessar_fonte,
                     rollback_fonte=_rollback_fonte)
