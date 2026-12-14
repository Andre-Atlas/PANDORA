"""Copia o acervo oficial do banco do RAG para o banco do app, usado no modo de consulta (sem o modelo).

    cd apps/api
    PANDORA_DB_URL='<banco do app>' uv run python ../../scripts/exportar_acervo.py

Sem PANDORA_RAG_DB_URL, lê o banco do RAG local (porta 5433). A cópia troca o acervo inteiro numa transação
só; rode de novo quando o corpus mudar.
"""

from __future__ import annotations

import os
import sys

import psycopg

from pandora_api.adaptadores.persistencia.postgres import BancoPostgres
from pandora_api.adaptadores.rag.acervo import normalizar

RAG_PADRAO = "postgresql://pandora:pandora_local@localhost:5433/pandora_rag"
COLUNAS = "id, norma, artigo, link, pagina, ressalva, data_coleta, texto"


def main() -> None:
    destino = os.environ.get("PANDORA_DB_URL")
    if not destino:
        sys.exit("Defina PANDORA_DB_URL com o banco do app.")
    with psycopg.connect(os.environ.get("PANDORA_RAG_DB_URL", RAG_PADRAO)) as origem:
        linhas = origem.execute(f"SELECT {COLUNAS}, secao FROM chunks").fetchall()
    if not linhas:
        sys.exit("O banco do RAG está vazio: nada foi alterado.")
    trechos = [
        (*linha[:8], normalizar(" ".join(filter(None, (linha[1], linha[8], linha[2], linha[7]))))) for linha in linhas
    ]
    banco = BancoPostgres(destino)
    try:
        banco.migrar()
        with banco.conexao() as con, con.cursor() as cur:
            cur.execute("DELETE FROM acervo_trecho")
            cur.executemany(
                f"INSERT INTO acervo_trecho ({COLUNAS}, busca) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", trechos
            )
    finally:
        banco.fechar()
    print(f"{len(trechos)} trechos copiados.")


if __name__ == "__main__":
    main()
