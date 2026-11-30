"""Migrações do banco, aplicadas em ordem e uma única vez (tabela `schema_migrations`).

Regra: uma migração publicada nunca muda. Para alterar o esquema, acrescente outra com o próximo número.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Migracao:
    versao: int
    nome: str
    comandos: tuple[str, ...]


# A 1 usa IF NOT EXISTS porque bancos criados antes do controle de versão já têm estas tabelas.
ESQUEMA_INICIAL = Migracao(
    1,
    "esquema inicial: conta, consentimento, extrato e transação",
    (
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id UUID PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            senha_hash TEXT NOT NULL,
            criado_em TIMESTAMPTZ NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sessoes (
            token_hash TEXT PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            criada_em TIMESTAMPTZ NOT NULL,
            expira_em TIMESTAMPTZ NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS consentimentos (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            finalidade TEXT NOT NULL,
            versao_termo TEXT NOT NULL,
            aceito_em TIMESTAMPTZ NOT NULL,
            revogado_em TIMESTAMPTZ
        )
        """,
        "CREATE INDEX IF NOT EXISTS consentimentos_usuario ON consentimentos (usuario_id)",
        """
        CREATE TABLE IF NOT EXISTS extratos (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            nome_arquivo TEXT NOT NULL,
            status TEXT NOT NULL,
            recebido_em TIMESTAMPTZ NOT NULL,
            transacoes_importadas INTEGER,
            avisos TEXT[] NOT NULL DEFAULT '{}'
        )
        """,
        "CREATE INDEX IF NOT EXISTS extratos_usuario ON extratos (usuario_id)",
        """
        CREATE TABLE IF NOT EXISTS transacoes (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            conta_id TEXT NOT NULL,
            data_hora TIMESTAMPTZ NOT NULL,
            mes CHAR(7) NOT NULL,
            valor_centavos BIGINT NOT NULL,
            forma_pagamento TEXT NOT NULL,
            descricao_mascarada TEXT NOT NULL,
            mcc CHAR(4),
            categoria TEXT NOT NULL,
            origem_categoria TEXT NOT NULL,
            confianca_categoria DOUBLE PRECISION,
            versao_modelo TEXT,
            essencial BOOLEAN NOT NULL,
            parcela_numero SMALLINT,
            parcela_total SMALLINT
        )
        """,
        "CREATE INDEX IF NOT EXISTS transacoes_usuario_mes ON transacoes (usuario_id, mes, data_hora DESC)",
    ),
)

CONEXOES_OPEN_FINANCE = Migracao(
    2,
    "conexões do Open Finance",
    (
        """
        CREATE TABLE conexoes_open_finance (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            item_id UUID NOT NULL UNIQUE,
            instituicao TEXT NOT NULL,
            ambiente_de_testes BOOLEAN NOT NULL,
            status TEXT NOT NULL,
            criada_em TIMESTAMPTZ NOT NULL,
            sincronizada_em TIMESTAMPTZ,
            transacoes_importadas INTEGER,
            avisos TEXT[] NOT NULL DEFAULT '{}'
        )
        """,
        "CREATE INDEX conexoes_open_finance_usuario ON conexoes_open_finance (usuario_id)",
    ),
)

MIGRACOES: tuple[Migracao, ...] = (ESQUEMA_INICIAL, CONEXOES_OPEN_FINANCE)
