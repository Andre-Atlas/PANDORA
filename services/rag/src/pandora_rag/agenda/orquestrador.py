"""Reprocessa uma fonte: guarda a versão atual, recoleta, reindexa só ela e registra a execução.

As etapas entram por parâmetro (`coletar`, `reindexar`, ...), então a lógica se testa sem rede nem Postgres.
`padrao()` monta as etapas reais.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pandora_rag.agenda import registro as reg
from pandora_rag.agenda.trava import JaEmExecucao, trava_da_fonte
from pandora_rag.agenda.versoes import SemVersaoAnterior
from pandora_rag.index.incremental import Relatorio

logger = logging.getLogger("pandora.agenda")


class FonteDesconhecida(LookupError):
    pass


@dataclass
class Orquestrador:
    fontes: Callable[[], set[str]]
    coletar: Callable[[str], str]
    reindexar: Callable[[str], Relatorio]
    guardar_versao: Callable[[str], object]
    descartar_versao: Callable[[str], None]
    restaurar_versao: Callable[[str], None]
    registro: Path | None = None
    pasta_travas: Path | None = None

    def _checar(self, fonte_id: str) -> None:
        if fonte_id not in self.fontes():
            raise FonteDesconhecida(fonte_id)

    def _anotar(self, e: reg.Execucao, rel: Relatorio | None = None) -> reg.Execucao:
        if rel is not None:
            e.trechos_entraram, e.trechos_mudaram, e.trechos_sairam = (
                len(rel.trechos_entraram), len(rel.trechos_mudaram), len(rel.trechos_sairam))
        reg.registrar(e, self.registro)
        return e

    def reprocessar(self, fonte_id: str, origem: str = reg.MANUAL) -> reg.Execucao:
        """Recoleta e reindexa só `fonte_id`. Levanta `JaEmExecucao` se ela já estiver sendo processada."""
        self._checar(fonte_id)
        e = reg.Execucao(fonte_id, origem, reg.FALHOU)
        try:
            with trava_da_fonte(fonte_id, self.pasta_travas):
                try:
                    self.guardar_versao(fonte_id)
                    e.coleta = self.coletar(fonte_id)
                    if e.coleta.startswith("falha"):
                        self.descartar_versao(fonte_id)
                        e.erro = e.coleta[:200]
                        return self._anotar(e)
                    # reindexa sempre: se uma execução anterior coletou e caiu antes de indexar, esta termina o serviço
                    rel = self.reindexar(fonte_id)
                    e.resultado = reg.ATUALIZADA if rel.mudou else reg.SEM_MUDANCA
                    if not rel.mudou and e.coleta in ("sem mudança", "só layout"):
                        self.descartar_versao(fonte_id)
                    return self._anotar(e, rel)
                except Exception as erro:  # a falha de uma fonte nunca derruba a agenda
                    logger.exception("falha ao reprocessar %s", fonte_id)
                    e.erro = f"{type(erro).__name__}: {str(erro)[:160]}"
                    return self._anotar(e)
        except JaEmExecucao:
            self._anotar(reg.Execucao(fonte_id, origem, reg.EM_ANDAMENTO))
            raise

    def voltar(self, fonte_id: str, origem: str = reg.MANUAL) -> reg.Execucao:
        """Devolve a fonte à versão anterior (texto, bruto e lock) e reindexa só ela.

        Vale até a próxima coleta: se a página oficial ainda estiver na versão nova, ela volta a ser detectada."""
        self._checar(fonte_id)
        e = reg.Execucao(fonte_id, origem, reg.FALHOU)
        try:
            with trava_da_fonte(fonte_id, self.pasta_travas):
                try:
                    self.restaurar_versao(fonte_id)
                    rel = self.reindexar(fonte_id)
                    e.resultado = reg.REVERTIDA
                    return self._anotar(e, rel)
                except SemVersaoAnterior:
                    e.erro = "não há versão anterior guardada"
                    return self._anotar(e)
                except Exception as erro:
                    logger.exception("falha ao voltar %s", fonte_id)
                    e.erro = f"{type(erro).__name__}: {str(erro)[:160]}"
                    return self._anotar(e)
        except JaEmExecucao:
            self._anotar(reg.Execucao(fonte_id, origem, reg.EM_ANDAMENTO))
            raise


def padrao(modelo: str | None = None, estrategia: str = "estrutural") -> Orquestrador:
    """Etapas reais: coleta do corpus (`ingest.collect`) e reindexação de uma fonte numa tabela sombra."""
    from pandora_rag.agenda import versoes
    from pandora_rag.config import HISTORICO_INDEXACAO_PATH, RAW_DIR
    from pandora_rag.ingest.collect import caminho_bruto, coletar
    from pandora_rag.ingest.fontes import carregar_fontes

    def achar(fonte_id: str):
        return next(f for f in carregar_fontes() if f.id == fonte_id)

    def reindexar(fonte_id: str) -> Relatorio:
        import numpy as np

        from pandora_rag.config import DB_URL
        from pandora_rag.index.embedder import Embedder
        from pandora_rag.index.incremental import atualizar, registrar
        from pandora_rag.index.registro import montar_registros
        from pandora_rag.montagem import MODELO_EMBEDDING
        from pandora_rag.ingest.pipeline import ANTERIOR, CANDIDATA, TABELA
        from pandora_rag.index.store import PgVectorStore

        emb = Embedder(modelo or MODELO_EMBEDDING)
        cand = PgVectorStore(DB_URL, CANDIDATA, emb.dim)
        try:
            cand.copiar_de(TABELA)  # cópia com os vetores: só a fonte pedida é re-embedada
            novos = montar_registros(estrategia, [achar(fonte_id)])
            rel = atualizar(cand, novos, lambda regs: np.asarray(emb.passagens([r.texto_indexado(True) for r in regs])),
                            remover_ausentes=False)
            registrar(rel, HISTORICO_INDEXACAO_PATH)
            if rel.mudou:
                cand.trocar_com(TABELA, ANTERIOR)  # troca numa transação; a tabela anterior fica para voltar atrás
            else:
                cand.conn.execute(f"DROP TABLE IF EXISTS {CANDIDATA}")
            return rel
        finally:
            cand.conn.close()

    return Orquestrador(
        fontes=lambda: {f.id for f in carregar_fontes()},
        coletar=lambda i: coletar([achar(i)]).get(i, "falha: sem situação"),
        reindexar=reindexar,
        guardar_versao=lambda i: versoes.guardar(i, caminho_bruto(achar(i), RAW_DIR)),
        descartar_versao=versoes.descartar_ultima,
        restaurar_versao=lambda i: versoes.restaurar(i, caminho_bruto(achar(i), RAW_DIR)),
    )
