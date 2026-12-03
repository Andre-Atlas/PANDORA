"""Armazenamento vetorial: em memória (experimentos) e pgvector (índice real).

Os dois expõem `buscar_vetor`, que devolve (posição, cosseno) ordenados, e aceitam o mesmo
filtro por metadado: `{campo: valor | [valores]}`.
"""
from __future__ import annotations

import re
from typing import Any, Protocol

import numpy as np

from pandora_rag.index.registro import Registro

CAMPOS_FILTRO = ("camada_dominio", "modalidade_divida", "elegivel_lei_14181", "nivel_urgencia", "fonte_id", "tipo")


def _aceita(reg: Registro, filtro: dict[str, Any] | None) -> bool:
    if not filtro:
        return True
    for campo, valor in filtro.items():
        atual = getattr(reg, campo)
        permitido = valor if isinstance(valor, (list, tuple, set)) else [valor]
        if atual not in permitido:
            return False
    return True


def mascara(registros: list[Registro], filtro: dict[str, Any] | None) -> np.ndarray:
    return np.array([_aceita(r, filtro) for r in registros], dtype=bool)


class Store(Protocol):
    registros: list[Registro]

    def buscar_vetor(self, consulta: np.ndarray, k: int, filtro: dict[str, Any] | None = None) -> list[tuple[int, float]]: ...


class MemoryStore:
    def __init__(self, registros: list[Registro], vetores: np.ndarray):
        assert len(registros) == len(vetores)
        self.registros = registros
        self.vetores = vetores.astype(np.float32)

    def buscar_vetor(self, consulta: np.ndarray, k: int, filtro: dict[str, Any] | None = None) -> list[tuple[int, float]]:
        scores = self.vetores @ consulta.astype(np.float32)
        scores = np.where(mascara(self.registros, filtro), scores, -np.inf)
        ordem = np.argsort(-scores)[:k]
        return [(int(i), float(scores[i])) for i in ordem if np.isfinite(scores[i])]


SQL_COLUNAS = """
    id TEXT PRIMARY KEY, fonte_id TEXT NOT NULL, titulo TEXT, orgao TEXT, tipo TEXT, norma TEXT,
    artigo TEXT, secao TEXT, pagina INT, ordem INT, texto TEXT NOT NULL, hash TEXT NOT NULL,
    citado BOOLEAN, estrategia TEXT, link TEXT, data_coleta TEXT, data_referencia_normativa DATE,
    camada_dominio TEXT, modalidade_divida TEXT, elegivel_lei_14181 BOOLEAN, nivel_urgencia TEXT,
    ressalva TEXT, versao_corpus TEXT, indexado_em TIMESTAMPTZ DEFAULT now()
"""
COLUNAS = [
    "id", "fonte_id", "titulo", "orgao", "tipo", "norma", "artigo", "secao", "pagina", "ordem", "texto", "hash",
    "citado", "estrategia", "link", "data_coleta", "data_referencia_normativa", "camada_dominio",
    "modalidade_divida", "elegivel_lei_14181", "nivel_urgencia", "ressalva", "versao_corpus",
]


class PgVectorStore:
    """Índice HNSW de cosseno no Postgres com pgvector. Uma tabela por coleção."""

    def __init__(self, url: str, tabela: str = "chunks", dim: int = 1024):
        import psycopg
        from pgvector.psycopg import register_vector
        from psycopg import sql

        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tabela):
            raise ValueError(f"nome de tabela inválido: {tabela!r}")
        self.tabela, self.dim = tabela, dim
        self._ident = sql.Identifier(tabela)
        self._idx_hnsw = sql.Identifier(f"{tabela}_hnsw")
        self._idx_fonte = sql.Identifier(f"{tabela}_fonte")
        self.conn = psycopg.connect(url, autocommit=True)
        self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(self.conn)
        self.registros: list[Registro] = []

    def criar_esquema(self, recriar: bool = False) -> None:
        from psycopg import sql

        if recriar:
            self.conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(self._ident))
        self.conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({}, embedding vector({}))").format(
                self._ident, sql.SQL(SQL_COLUNAS), sql.Literal(self.dim)
            )
        )
        self.conn.execute(
            sql.SQL(
                "CREATE INDEX IF NOT EXISTS {} ON {} "
                "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
            ).format(self._idx_hnsw, self._ident)
        )
        self.conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} (fonte_id)").format(
                self._idx_fonte, self._ident
            )
        )

    def inserir(self, registros: list[Registro], vetores: np.ndarray) -> None:
        from psycopg import sql

        marcadores = ", ".join(["%s"] * (len(COLUNAS) + 1))
        atualiza = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUNAS[1:] + ["embedding"])
        stmt = sql.SQL("INSERT INTO {} ({}, embedding) VALUES ({}) ON CONFLICT (id) DO UPDATE SET {}").format(
            self._ident,
            sql.SQL(", ".join(COLUNAS)),
            sql.SQL(marcadores),
            sql.SQL(atualiza),
        )
        with self.conn.cursor() as cur:
            cur.executemany(stmt, [[getattr(r, c) for c in COLUNAS] + [v] for r, v in zip(registros, vetores)])

    # --- reindexação incremental e troca sem queda ---------------------------------------

    def existe(self) -> bool:
        return self.conn.execute("SELECT to_regclass(%s) IS NOT NULL", [self.tabela]).fetchone()[0]

    def copiar_de(self, origem: str) -> None:
        """Recria esta tabela com o conteúdo de `origem` (vetores inclusos, sem re-embedar)."""
        assert origem.replace("_", "").isalnum(), "nome de tabela inválido"
        self.criar_esquema(recriar=True)
        if self.conn.execute("SELECT to_regclass(%s) IS NOT NULL", [origem]).fetchone()[0]:
            cols = ", ".join(COLUNAS + ["embedding"])
            self.conn.execute(f"INSERT INTO {self.tabela} ({cols}) SELECT {cols} FROM {origem}")

    def apagar_fontes(self, fonte_ids: list[str]) -> int:
        if not fonte_ids:
            return 0
        return self.conn.execute(f"DELETE FROM {self.tabela} WHERE fonte_id = ANY(%s)", [list(fonte_ids)]).rowcount

    def definir_versao(self, versao: str) -> None:
        self.conn.execute(f"UPDATE {self.tabela} SET versao_corpus = %s", [versao])

    def trocar_com(self, atual: str, anterior: str) -> None:
        """Esta tabela (candidata) vira `atual`; a atual vira `anterior`, para voltar atrás. Tudo numa transação."""
        for t in (atual, anterior):
            assert t.replace("_", "").isalnum(), "nome de tabela inválido"
        nova = self.tabela

        def renomear(cur, de: str, para: str) -> None:
            cur.execute(f"ALTER TABLE {de} RENAME TO {para}")
            cur.execute(f"ALTER TABLE {para} RENAME CONSTRAINT {de}_pkey TO {para}_pkey")
            for sufixo in ("hnsw", "fonte"):
                cur.execute(f"ALTER INDEX IF EXISTS {de}_{sufixo} RENAME TO {para}_{sufixo}")

        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {anterior}")
            if self.conn.execute("SELECT to_regclass(%s) IS NOT NULL", [atual]).fetchone()[0]:
                renomear(cur, atual, anterior)
            renomear(cur, nova, atual)
        self.tabela = atual

    def salvar_fonte_de(self, origem: str, fonte_id: str) -> int:
        """Salva apenas os chunks atuais de `fonte_id` de `origem` nesta tabela, preservando outras fontes."""
        from psycopg import sql

        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", origem):
            raise ValueError(f"nome de tabela inválido: {origem!r}")
        self.criar_esquema(recriar=False)
        if not self.conn.execute("SELECT to_regclass(%s) IS NOT NULL", [origem]).fetchone()[0]:
            return 0
        orig_ident = sql.Identifier(origem)
        qtd = self.conn.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE fonte_id = %s").format(orig_ident), [fonte_id]
        ).fetchone()[0]
        if not qtd:
            return 0
        cols = sql.SQL(", ".join(COLUNAS + ["embedding"]))
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(sql.SQL("DELETE FROM {} WHERE fonte_id = %s").format(self._ident), [fonte_id])
            cur.execute(
                sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} WHERE fonte_id = %s").format(
                    self._ident, cols, cols, orig_ident
                ),
                [fonte_id],
            )
            return cur.rowcount

    def restaurar_fonte_de(self, origem: str, fonte_id: str) -> int:
        """Restaura apenas os chunks de `fonte_id` a partir da tabela `origem` (ex.: `chunks_anterior`)."""
        from psycopg import sql

        from pandora_rag.index.registro import versao_do_corpus

        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", origem):
            raise ValueError(f"nome de tabela inválido: {origem!r}")
        if not self.conn.execute("SELECT to_regclass(%s) IS NOT NULL", [origem]).fetchone()[0]:
            raise ValueError(f"tabela de rollback {origem!r} não existe")
        orig_ident = sql.Identifier(origem)
        qtd = self.conn.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE fonte_id = %s").format(orig_ident), [fonte_id]
        ).fetchone()[0]
        if not qtd:
            raise ValueError(f"fonte {fonte_id!r} não encontrada em {origem}")
        cols = sql.SQL(", ".join(COLUNAS + ["embedding"]))
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(sql.SQL("DELETE FROM {} WHERE fonte_id = %s").format(self._ident), [fonte_id])
            cur.execute(
                sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} WHERE fonte_id = %s").format(
                    self._ident, cols, cols, orig_ident
                ),
                [fonte_id],
            )
            restaurados = cur.rowcount
        regs = self.carregar_registros()
        self.definir_versao(versao_do_corpus([r.hash for r in regs]))
        return restaurados

    def carregar_registros(self) -> list[Registro]:
        from psycopg import sql

        stmt = sql.SQL("SELECT {} FROM {} ORDER BY fonte_id, ordem").format(
            sql.SQL(", ".join(COLUNAS)), self._ident
        )
        with self.conn.cursor() as cur:
            cur.execute(stmt)
            linhas = cur.fetchall()
        self.registros = [Registro(**{c: (str(v) if c == "data_referencia_normativa" else v) for c, v in zip(COLUNAS, l)}) for l in linhas]
        return self.registros

    def contar(self) -> int:
        from psycopg import sql

        return self.conn.execute(sql.SQL("SELECT count(*) FROM {}").format(self._ident)).fetchone()[0]

    def buscar_vetor(self, consulta: np.ndarray, k: int, filtro: dict[str, Any] | None = None) -> list[tuple[int, float]]:
        from psycopg import sql

        if not self.registros:
            self.carregar_registros()
        posicao = {r.id: i for i, r in enumerate(self.registros)}
        onde, params = [], []
        for campo, valor in (filtro or {}).items():
            if campo not in CAMPOS_FILTRO:
                raise ValueError(f"campo de filtro inválido: {campo}")
            valores = list(valor) if isinstance(valor, (list, tuple, set)) else [valor]
            onde.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(campo)))
            params.append(valores)
        clausula = sql.SQL("WHERE ") + sql.SQL(" AND ").join(onde) if onde else sql.SQL("")
        stmt = sql.SQL("SELECT id, 1 - (embedding <=> %s) FROM {} {} ORDER BY embedding <=> %s LIMIT %s").format(
            self._ident, clausula
        )
        with self.conn.cursor() as cur:
            cur.execute(stmt, [consulta, *params, consulta, k])
            # logo depois de uma troca de tabela, ids novos ainda não estão na memória: são ignorados
            # até o /recarregar terminar, em vez de derrubar a consulta
            return [(posicao[i], float(s)) for i, s in cur.fetchall() if i in posicao]
