"""Serviço HTTP do RAG: carrega os modelos uma vez e responde perguntas com fontes.

A API do PANDORA chama este serviço; o front nunca fala com ele direto.
"""
from __future__ import annotations

import base64
import hmac
import logging
import threading
import time
from contextlib import asynccontextmanager
from typing import Callable, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import Leitura
from pydantic import BaseModel, Field

from pandora_rag.agents.graph import GrafoPandora
from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, SISTEMA, Resposta, preparar, responder
from pandora_rag.generate.cache import CacheDeRespostas
from pandora_rag.generate.normas import NormasConhecidas
from pandora_rag.generate.pii import mascarar
from pandora_rag.generate.revisadas import resposta_revisada
from pandora_rag.ingest.consulta_web import faixa
from pandora_rag.servico.agente import (
    MAX_ANEXO_BASE64,
    AgenteEntrada,
    AgenteSaida,
    AnexoInvalido,
    executar_agente,
)

logger = logging.getLogger("pandora.servico")

MAX_PERGUNTA = 2000
MAX_CONTEXTO = 4000
MAX_PDF_BASE64 = 7_000_000  # os 5 MB que a API aceita, em base64
MIN_PREPARO = 12  # menos que isso ainda não diz sobre o que é a pergunta


class PerguntaEntrada(BaseModel):
    pergunta: str = Field(min_length=1, max_length=MAX_PERGUNTA)
    contexto: str | None = Field(default=None, max_length=MAX_CONTEXTO)
    k: int = Field(default=3, ge=1, le=10)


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


class ResultadoFonte(BaseModel):
    fonte_id: str
    resultado: str
    coleta: str | None = None
    trechos_entraram: int = 0
    trechos_mudaram: int = 0
    trechos_sairam: int = 0
    erro: str | None = None
    versao_corpus: str | None = None


class ExecucaoFonte(BaseModel):
    fonte_id: str
    origem: str
    resultado: str
    inicio: str
    fim: str
    coleta: str = ""
    trechos_entraram: int = 0
    trechos_mudaram: int = 0
    trechos_sairam: int = 0
    erro: str = ""


class Recarga(BaseModel):
    estado: str
    chunks: int | None = None
    versao_corpus: str | None = None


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
    fontes_ops=None,
    agendador=None,
) -> FastAPI:
    """`fontes_ops` (um `agenda.Orquestrador`) liga o webhook que reprocessa uma fonte e `agendador`, a coleta
    por agenda; o webhook exige `token_admin` e, sem ele, fica desligado.

    `recarregar(antigo) -> novo` monta o retriever de novo depois de uma reindexação.
    Sem `token_admin`, o /recarregar só aceita chamadas da própria máquina.

    No /agente, `llm_agentes` liga o modelo dentro de cada agente (sem ele, os agentes decidem por regras e o
    modelo só redige a resposta com fontes) e `vlm` é o modelo que lê imagens."""
    estado: dict = {"retriever": None, "gateway": None, "erro": None, "recarregando": False, "grafo": None}
    trava = threading.Lock()  # a conexão com o pgvector é única
    trava_ocr = threading.Lock()  # um modelo visual na memória: uma leitura por vez
    trava_voz = threading.Lock()  # um modelo de fala: uma transcrição por vez
    cache = CacheDeRespostas()

    def _ligar_classificadores() -> None:
        if ligar_classificadores is None:
            return
        try:
            estado["classificadores"] = ligar_classificadores(estado["retriever"])
        except Exception as exc:  # sem eles, as regras continuam decidindo
            logger.warning("classificadores não carregaram: %s: %s", type(exc).__name__, exc)

    def carregar() -> None:
        try:
            estado["retriever"] = montar_retriever()
            estado["gateway"] = montar_gateway()
        except Exception as exc:  # o serviço sobe e informa o erro em /saude
            estado["erro"] = f"{type(exc).__name__}: {exc}"
            return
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
        if agendador is not None:
            agendador.start()
        yield
        if agendador is not None:
            agendador.shutdown(wait=False)

    app = FastAPI(title="PANDORA RAG", version="0.1.0", lifespan=ciclo)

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
                     cache=cache.estado() if pronto else None, classificadores=estado.get("classificadores"))

    def _autorizar(request: Request) -> None:
        if token_admin:
            if not hmac.compare_digest(request.headers.get("x-pandora-admin", ""), token_admin):
                raise HTTPException(403, "token de administração inválido")
        elif (request.client.host if request.client else "") not in LOOPBACK:
            raise HTTPException(403, "recarga só pela própria máquina")

    async def _recarga() -> Recarga:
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
        return Recarga(estado="recarregado", chunks=len(novo.registros), versao_corpus=versao_de(novo))

    @app.post("/recarregar", response_model=Recarga, response_model_exclude_none=True)
    async def recarregar_indice(request: Request) -> Recarga:
        """Troca o índice em memória pelo da tabela atual, sem reiniciar o serviço nem recarregar modelos."""
        _autorizar(request)
        return await _recarga()

    def _exigir_credencial(request: Request) -> None:
        """Webhook de fonte: sempre com credencial. Sem token configurado, fica desligado (nunca aberto)."""
        if fontes_ops is None or not token_admin:
            raise HTTPException(503, "webhook de fontes desligado: defina PANDORA_RAG_TOKEN_ADMIN")
        enviado = request.headers.get("x-pandora-admin")
        if not enviado:
            raise HTTPException(401, "credencial ausente")
        if not hmac.compare_digest(enviado, token_admin):
            raise HTTPException(403, "token de administração inválido")

    async def _executar_na_fonte(fonte_id: str, acao: str) -> ResultadoFonte:
        from pandora_rag.agenda import registro as reg
        from pandora_rag.agenda.orquestrador import FonteDesconhecida
        from pandora_rag.agenda.trava import JaEmExecucao

        try:
            e = await run_in_threadpool(getattr(fontes_ops, acao), fonte_id, reg.WEBHOOK)
        except FonteDesconhecida:
            raise HTTPException(404, "fonte desconhecida") from None
        except JaEmExecucao:
            raise HTTPException(409, "essa fonte já está sendo processada") from None
        if e.resultado == reg.FALHOU:
            raise HTTPException(502, f"{acao} falhou: {e.erro}")
        recarga = None
        if e.resultado in (reg.ATUALIZADA, reg.REVERTIDA) and recarregar is not None and estado["retriever"] is not None:
            recarga = (await _recarga()).versao_corpus
        return ResultadoFonte(fonte_id=fonte_id, resultado=e.resultado, coleta=e.coleta or None,
                              trechos_entraram=e.trechos_entraram, trechos_mudaram=e.trechos_mudaram,
                              trechos_sairam=e.trechos_sairam, erro=e.erro or None, versao_corpus=recarga)

    @app.post("/fontes/{fonte_id}/reprocessar", response_model=ResultadoFonte, response_model_exclude_none=True)
    async def reprocessar_fonte(fonte_id: str, request: Request) -> ResultadoFonte:
        """Recoleta e reindexa só esta fonte; recarrega o índice no ar se algo mudou."""
        _exigir_credencial(request)
        return await _executar_na_fonte(fonte_id, "reprocessar")

    @app.post("/fontes/{fonte_id}/voltar", response_model=ResultadoFonte, response_model_exclude_none=True)
    async def voltar_fonte(fonte_id: str, request: Request) -> ResultadoFonte:
        """Devolve esta fonte à versão anterior e reindexa só ela."""
        _exigir_credencial(request)
        return await _executar_na_fonte(fonte_id, "voltar")

    @app.get("/fontes/execucoes", response_model=list[ExecucaoFonte])
    def execucoes_das_fontes(request: Request, fonte: str | None = None, limite: int = 50) -> list[ExecucaoFonte]:
        """Últimas execuções (agenda, webhook e manuais), as mais recentes primeiro."""
        _exigir_credencial(request)
        from pandora_rag.agenda import registro as reg

        return [ExecucaoFonte(**e.__dict__) for e in reg.ler(fontes_ops.registro, fonte)[-max(1, min(limite, 500)):][::-1]]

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

    def _gerar(p: PerguntaEntrada, hits):
        if _cita_norma_desconhecida(p.pergunta, hits):
            return Resposta(MENSAGEM_ABSTENCAO, True, [], hits, "portao", 0.0, 0.0)
        return responder(estado["gateway"], llm, pergunta_para_llm(p.pergunta, p.contexto), hits,
                         limiar_abstencao=limiar_abstencao)

    def _com_web(p: PerguntaEntrada, hits, f: str):
        """Consulta monitorada: só a pergunta (mascarada dentro da consulta) vai às buscas, nunca o contexto."""
        c = consulta.consultar(p.pergunta, f, estado["retriever"], limiar_abstencao, p.k)
        juntos = sorted([*hits, *c.hits], key=lambda h: -(h.score_rerank if h.score_rerank is not None else h.score))[: p.k]
        return c, juntos

    def _buscar_e_gerar(p: PerguntaEntrada):
        """Recupera, consulta a web se preciso e redige. Quem chama segura a `trava`."""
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

        with trava:
            return executar_agente(_grafo(), entrada, redator, llm_agentes=llm_agentes, vlm=vlm)

    @app.post("/agente", response_model=AgenteSaida)
    async def conversar(entrada: AgenteEntrada) -> AgenteSaida:
        """Conversa pelo grafo multiagente: roteamento, cálculos, antifraude, fontes e compliance."""
        if estado["erro"]:
            raise HTTPException(503, f"RAG indisponível: {estado['erro']}")
        if estado["retriever"] is None:
            raise HTTPException(503, "RAG ainda carregando os modelos")
        try:
            return await run_in_threadpool(_conversar, entrada)
        except AnexoInvalido as erro:
            raise HTTPException(422, str(erro)) from None
        except Exception as exc:
            # o corpo da requisição tem dados pessoais: o log guarda só o tipo do erro
            logger.warning("agente falhou: %s", type(exc).__name__)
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
        """PDF sem texto: transcrito pelo modelo visual em quarentena. Nada do arquivo é guardado ou registrado."""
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

    return app


def app_padrao() -> FastAPI:
    """Fábrica para `uvicorn --factory`: monta o serviço com os componentes reais."""
    import os

    from pandora_rag.agents import classificadores
    from pandora_rag.agents.ingestao_adapter import ler_pdf_escaneado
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
    token = os.environ.get("PANDORA_RAG_TOKEN_ADMIN") or None
    fontes_ops = agendador = None
    if token:  # webhook de fontes só existe com credencial
        from pandora_rag.agenda import agendador as ag
        from pandora_rag.agenda.orquestrador import padrao
        from pandora_rag.coleta.catalogo import carregar_catalogo
        from pandora_rag.ingest.fontes import carregar_fontes
        from pandora_rag.ingest.pipeline import pedir_recarga

        fontes_ops = padrao()
        if os.environ.get("PANDORA_RAG_AGENDA") == "1":
            agendador = ag.criar_agendador(
                fontes_ops,
                lambda: ag.frequencias(carregar_catalogo(), {f.id for f in carregar_fontes()}),
                hora=int(os.environ.get("PANDORA_RAG_AGENDA_HORA", "3")),
                ao_atualizar=lambda: pedir_recarga(token=token),
            )
    return criar_app(montar_retriever, montar_gateway, LLM_PADRAO, LIMIAR_ABSTENCAO, recarregar=recarregar_retriever,
                     token_admin=token, registrar_lacuna=registrar, fontes_ops=fontes_ops, agendador=agendador,
                     consulta=consulta, limiar_alto=LIMIAR_ALTO, ler_escaneado=ler_pdf_escaneado,
                     llm_agentes=os.environ.get("PANDORA_LLM_AGENTES") or None,
                     vlm=os.environ.get("PANDORA_VLM") or MODELO_VLM_PADRAO,
                     ligar_classificadores=lambda r: sorted(classificadores.ativar(r.embedder.consultas).modelos),
                     transcrever=TranscritorVoz().transcrever_bytes)
