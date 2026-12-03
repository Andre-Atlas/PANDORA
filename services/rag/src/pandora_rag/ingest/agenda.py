"""Agendamento determinístico por frequência, trava por fonte, histórico e rollback.

Cada fonte pode ser reprocessada isoladamente (pela agenda ou por webhook autenticado),
sem reindexar o corpus inteiro. Antes de alterar `chunks`, o estado atual é copiado para
`chunks_anterior`, permitindo rollback por fonte sem afetar as demais.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from pandora_rag.config import EXECUCOES_PATH, FONTES_PATH, LOCK_PATH, RAW_DIR, TEXT_DIR
from pandora_rag.index.incremental import (
    MemoriaIncremental,
    Relatorio,
    StoreIncremental,
    assinatura,
    atualizar,
)
from pandora_rag.index.registro import Registro, montar_registros
from pandora_rag.ingest.collect import coletar_uma, ler_lock
from pandora_rag.ingest.fontes import Fonte, carregar_fontes
from pandora_rag.ingest.web import ClienteEducado

logger = logging.getLogger("pandora.agenda")

INTERVALOS_FREQUENCIA: dict[str, timedelta | None] = {
    "diaria": timedelta(days=1),
    "semanal": timedelta(days=7),
    "mensal": timedelta(days=30),
    "trimestral": timedelta(days=90),
    "semestral": timedelta(days=180),
    "anual": timedelta(days=365),
    "eventual": timedelta(days=30),
    "estatica": None,
}


class StoreVersionavel(StoreIncremental, Protocol):
    """Store incremental com suporte a snapshot e restauração por fonte."""

    def salvar_fonte_de(self, origem: Any, fonte_id: str) -> int: ...  # noqa: ANN401
    def restaurar_fonte_de(self, origem: Any, fonte_id: str) -> int: ...  # noqa: ANN401


class FonteNaoEncontradaError(KeyError):
    """Fonte não consta no manifesto `fontes.yaml`."""


class FonteEmExecucaoError(RuntimeError):
    """Já existe um reprocessamento ativo para esta fonte."""


class SemVersaoAnteriorError(ValueError):
    """Não há versão anterior da fonte em `chunks_anterior` para rollback."""


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _iso(dt: datetime) -> str:
    return _utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(valor: str | None) -> datetime | None:
    if not valor:
        return None
    return _utc(datetime.fromisoformat(valor.replace("Z", "+00:00")))


def _gravar_json_atomico(caminho: Path, dados: dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conteudo = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=caminho.parent,
            prefix=f".{caminho.name}.",
            suffix=".tmp",
            delete=False,
        ) as arq:
            temp_path = Path(arq.name)
            arq.write(conteudo)
            arq.flush()
            os.fsync(arq.fileno())
        os.replace(temp_path, caminho)
    except Exception:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise


def frequencia_da_fonte(fonte: Fonte, mapa_catalogo: dict[str, str] | None = None) -> str:
    """Resolve a frequência da fonte: campo próprio em `fontes`, depois catálogo, senão `eventual`."""
    if fonte.frequencia:
        return fonte.frequencia
    if mapa_catalogo and fonte.id in mapa_catalogo:
        return mapa_catalogo[fonte.id]
    return "eventual"


def mapa_frequencias_catalogo(fontes_path: Path = FONTES_PATH) -> dict[str, str]:
    """Mapeia `fonte_id -> frequencia` a partir da seção `catalogo` de `fontes.yaml`."""
    from pandora_rag.coleta.catalogo import carregar_catalogo

    if not fontes_path.exists():
        return {}
    try:
        itens = carregar_catalogo(fontes_path)
    except (KeyError, ValueError):
        return {}
    return {a.fonte_id: item.frequencia for item in itens for a in item.alvos if a.fonte_id}


def fonte_vencida(frequencia: str, ultima_sucesso: datetime | None, agora: datetime) -> bool:
    """Indica de forma determinística se uma fonte deve ser coletada no instante `agora`."""
    if frequencia not in INTERVALOS_FREQUENCIA:
        raise ValueError(f"frequência desconhecida: {frequencia!r}")
    intervalo = INTERVALOS_FREQUENCIA[frequencia]
    if intervalo is None:
        return False
    if ultima_sucesso is None:
        return True
    return (_utc(agora) - _utc(ultima_sucesso)) >= intervalo


class TravaPorFonte:
    """Impede execução simultânea da mesma fonte sem bloquear fontes diferentes."""

    def __init__(self) -> None:
        self._guarda = threading.Lock()
        self._travas: dict[str, threading.Lock] = {}

    def _trava_de(self, fonte_id: str) -> threading.Lock:
        with self._guarda:
            if fonte_id not in self._travas:
                self._travas[fonte_id] = threading.Lock()
            return self._travas[fonte_id]

    @contextmanager
    def adquirir(self, fonte_id: str, bloquear: bool = False) -> Iterator[None]:
        trava = self._trava_de(fonte_id)
        if not trava.acquire(blocking=bloquear):
            raise FonteEmExecucaoError(f"fonte {fonte_id!r} já está em execução")
        try:
            yield
        finally:
            trava.release()


class RegistroExecucoes:
    """Histórico persistido em JSON de execuções, sucessos e falhas por fonte."""

    def __init__(self, caminho: Path = EXECUCOES_PATH) -> None:
        self.caminho = caminho
        self._trava = threading.Lock()

    @contextmanager
    def _trava_arquivo(self) -> Iterator[None]:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        lock_file = self.caminho.with_name(f".{self.caminho.name}.lock")
        with self._trava, lock_file.open("a+", encoding="utf-8") as arq:
            fcntl.flock(arq.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(arq.fileno(), fcntl.LOCK_UN)

    def ler(self) -> dict[str, Any]:
        with self._trava_arquivo():
            return self._ler_sem_trava()

    def _ler_sem_trava(self) -> dict[str, Any]:
        if not self.caminho.exists():
            return {"ultima_por_fonte": {}, "historico": []}
        dados = json.loads(self.caminho.read_text(encoding="utf-8"))
        dados.setdefault("ultima_por_fonte", {})
        dados.setdefault("historico", [])
        return dados

    def _gravar_sem_trava(self, dados: dict[str, Any]) -> None:
        _gravar_json_atomico(self.caminho, dados)

    def ultima_sucesso(self, fonte_id: str) -> datetime | None:
        entrada = self.ler()["ultima_por_fonte"].get(fonte_id, {})
        return _parse_iso(entrada.get("ultima_sucesso_em"))

    def registrar(
        self,
        fonte_id: str,
        status: str,
        origem: str,
        iniciado_em: datetime,
        finalizado_em: datetime,
        situacao_coleta: str | None = None,
        chunks_atualizados: int = 0,
        versao_corpus: str | None = None,
        erro: str | None = None,
    ) -> dict[str, Any]:
        duracao = round(max(0.0, (_utc(finalizado_em) - _utc(iniciado_em)).total_seconds()), 4)
        evento = {
            "fonte_id": fonte_id,
            "status": status,
            "origem": origem,
            "iniciado_em": _iso(iniciado_em),
            "finalizado_em": _iso(finalizado_em),
            "duracao_s": duracao,
            "situacao_coleta": situacao_coleta,
            "chunks_atualizados": chunks_atualizados,
            "versao_corpus": versao_corpus,
            "erro": erro,
        }
        with self._trava_arquivo():
            dados = self._ler_sem_trava()
            dados["historico"].append(evento)
            anterior = dados["ultima_por_fonte"].get(fonte_id, {})
            resumo = {
                "fonte_id": fonte_id,
                "ultimo_status": status,
                "ultima_execucao_em": evento["finalizado_em"],
                "ultima_sucesso_em": (
                    evento["finalizado_em"] if status == "sucesso" else anterior.get("ultima_sucesso_em")
                ),
                "ultimo_erro": erro if status == "falha" else None,
            }
            dados["ultima_por_fonte"][fonte_id] = resumo
            self._gravar_sem_trava(dados)
        return evento


def fontes_vencidas(
    fontes: list[Fonte],
    registro: RegistroExecucoes,
    agora: datetime,
    mapa_catalogo: dict[str, str] | None = None,
) -> list[Fonte]:
    """Seleciona apenas as fontes vencidas no instante `agora` conforme sua frequência."""
    vencidas: list[Fonte] = []
    for f in fontes:
        freq = frequencia_da_fonte(f, mapa_catalogo)
        if fonte_vencida(freq, registro.ultima_sucesso(f.id), agora):
            vencidas.append(f)
    return vencidas


class ReprocessadorFonte:
    """Reprocessa ou faz rollback de uma única fonte com trava, snapshot e histórico."""

    def __init__(
        self,
        store_atual: StoreVersionavel,
        store_anterior: StoreVersionavel,
        embedar: Callable[[list[Registro]], np.ndarray],
        fontes_fn: Callable[[], list[Fonte]] | None = None,
        coletar_fn: Callable[[Fonte], str] | None = None,
        montar_registros_fn: Callable[[Fonte], list[Registro]] | None = None,
        registro: RegistroExecucoes | None = None,
        trava: TravaPorFonte | None = None,
        relogio: Callable[[], datetime] = lambda: datetime.now(UTC),
        estrategia: str = "estrutural",
        raw_dir: Path = RAW_DIR,
        texto_dir: Path = TEXT_DIR,
        lock_path: Path = LOCK_PATH,
        trava_corpus: threading.Lock | None = None,
        trava_indice: threading.Lock | None = None,
    ) -> None:
        self.store_atual = store_atual
        self.store_anterior = store_anterior
        self.embedar = embedar
        self.fontes_fn = fontes_fn or (lambda: carregar_fontes(FONTES_PATH))
        self.coletar_fn = coletar_fn
        self.montar_registros_fn = montar_registros_fn
        self.registro = registro or RegistroExecucoes()
        self.trava = trava or TravaPorFonte()
        self.relogio = relogio
        self.estrategia = estrategia
        self.raw_dir = raw_dir
        self.texto_dir = texto_dir
        self.lock_path = lock_path
        self._trava_corpus = trava_corpus or threading.Lock()
        self._trava_indice = trava_indice or threading.Lock()

    def _buscar_fonte(self, fonte_id: str) -> Fonte:
        for f in self.fontes_fn():
            if f.id == fonte_id:
                return f
        raise FonteNaoEncontradaError(f"fonte {fonte_id!r} não encontrada em fontes.yaml")

    def _coletar(self, fonte: Fonte) -> str:
        if self.coletar_fn is not None:
            return self.coletar_fn(fonte)
        with self._trava_corpus:
            lock = ler_lock(self.lock_path)
            with ClienteEducado() as cliente:
                situacao = coletar_uma(fonte, cliente, lock, raiz=self.raw_dir, texto_dir=self.texto_dir)
            lock["fontes"] = dict(sorted(lock["fontes"].items()))
            _gravar_json_atomico(self.lock_path, lock)
        return situacao

    def _registros(self, fonte: Fonte) -> list[Registro]:
        if self.montar_registros_fn is not None:
            return self.montar_registros_fn(fonte)
        with self._trava_corpus:
            return montar_registros(
                self.estrategia, fontes=[fonte], texto_dir=self.texto_dir, lock_path=self.lock_path
            )

    def _salvar_snapshot_anterior(self, fonte_id: str) -> None:
        if isinstance(self.store_atual, MemoriaIncremental) and isinstance(self.store_anterior, MemoriaIncremental):
            self.store_anterior.salvar_fonte_de(self.store_atual, fonte_id)
            return
        self.store_anterior.salvar_fonte_de(getattr(self.store_atual, "tabela", "chunks"), fonte_id)

    def _restaurar_de_anterior(self, fonte_id: str) -> int:
        origem = (
            self.store_anterior
            if isinstance(self.store_anterior, MemoriaIncremental)
            else getattr(self.store_anterior, "tabela", "chunks_anterior")
        )
        try:
            return self.store_atual.restaurar_fonte_de(origem, fonte_id)
        except ValueError as exc:
            raise SemVersaoAnteriorError(str(exc)) from exc

    def _versao_atual(self) -> str | None:
        regs = self.store_atual.carregar_registros()
        return regs[0].versao_corpus if regs else None

    def _registrar_falha_segura(
        self,
        fonte_id: str,
        origem: str,
        inicio: datetime,
        situacao: str | None,
        exc: Exception,
    ) -> None:
        try:
            self.registro.registrar(
                fonte_id=fonte_id,
                status="falha",
                origem=origem,
                iniciado_em=inicio,
                finalizado_em=self.relogio(),
                situacao_coleta=situacao,
                erro=f"{type(exc).__name__}: {exc}",
            )
        except Exception:
            logger.exception("falha ao persistir registro de erro para %s", fonte_id)

    def _fonte_mudou_no_store(self, fonte_id: str, regs: list[Registro]) -> bool:
        atuais_fonte = [r for r in self.store_atual.carregar_registros() if r.fonte_id == fonte_id]
        return not atuais_fonte or assinatura(atuais_fonte) != assinatura(regs)

    def reprocessar(self, fonte_id: str, origem: str = "webhook") -> dict[str, Any]:
        """Coleta e reindexa somente `fonte_id`, mantendo `chunks_anterior` para rollback."""
        fonte = self._buscar_fonte(fonte_id)
        with self.trava.adquirir(fonte_id, bloquear=False):
            inicio = self.relogio()
            situacao: str | None = None
            try:
                situacao = self._coletar(fonte)
                regs = self._registros(fonte)
                if not regs:
                    raise ValueError(f"nenhum chunk gerado para {fonte_id!r}")
                with self._trava_indice:
                    if self._fonte_mudou_no_store(fonte_id, regs):
                        self._salvar_snapshot_anterior(fonte_id)
                    rel: Relatorio = atualizar(self.store_atual, regs, self.embedar, remover_ausentes=False)
                fim = self.relogio()
                self.registro.registrar(
                    fonte_id=fonte_id,
                    status="sucesso",
                    origem=origem,
                    iniciado_em=inicio,
                    finalizado_em=fim,
                    situacao_coleta=situacao,
                    chunks_atualizados=rel.trechos_embedados,
                    versao_corpus=rel.versao_depois,
                )
                return {
                    "fonte_id": fonte_id,
                    "situacao": situacao,
                    "mudou": rel.mudou,
                    "chunks_atualizados": rel.trechos_embedados,
                    "versao_corpus": rel.versao_depois,
                }
            except Exception as exc:
                self._registrar_falha_segura(fonte_id, origem, inicio, situacao, exc)
                raise

    def rollback(self, fonte_id: str, origem: str = "webhook") -> dict[str, Any]:
        """Restaura apenas os chunks de `fonte_id` a partir de `chunks_anterior`."""
        self._buscar_fonte(fonte_id)
        with self.trava.adquirir(fonte_id, bloquear=False):
            inicio = self.relogio()
            try:
                with self._trava_indice:
                    restaurados = self._restaurar_de_anterior(fonte_id)
                    versao = self._versao_atual()
                fim = self.relogio()
                self.registro.registrar(
                    fonte_id=fonte_id,
                    status="rollback",
                    origem=origem,
                    iniciado_em=inicio,
                    finalizado_em=fim,
                    chunks_atualizados=restaurados,
                    versao_corpus=versao,
                )
                return {
                    "fonte_id": fonte_id,
                    "chunks_restaurados": restaurados,
                    "versao_corpus": versao,
                }
            except Exception as exc:
                self._registrar_falha_segura(fonte_id, origem, inicio, None, exc)
                raise


def executar_agenda(
    reprocessador: ReprocessadorFonte,
    mapa_catalogo: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Dispara apenas as fontes vencidas no relógio atual, isolando falhas por fonte."""
    agora = reprocessador.relogio()
    fontes = reprocessador.fontes_fn()
    vencidas = fontes_vencidas(fontes, reprocessador.registro, agora, mapa_catalogo)
    resultados: dict[str, dict[str, Any]] = {}
    for fonte in vencidas:
        try:
            resultados[fonte.id] = reprocessador.reprocessar(fonte.id, origem="agenda")
        except Exception as exc:
            resultados[fonte.id] = {"fonte_id": fonte.id, "erro": f"{type(exc).__name__}: {exc}"}
    return resultados
