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

MOTORES_FINANCEIROS = Migracao(
    3,
    "dívidas, perfil, travas, metas e perfil de investidor",
    (
        """
        CREATE TABLE dividas (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            credor TEXT NOT NULL,
            modalidade TEXT NOT NULL,
            saldo_centavos BIGINT NOT NULL CHECK (saldo_centavos >= 0),
            cet_anual NUMERIC(14, 4),
            parcela_mensal_centavos BIGINT,
            parcelas_restantes INTEGER,
            saldo_original_centavos BIGINT,
            dias_atraso INTEGER NOT NULL DEFAULT 0,
            origem TEXT NOT NULL,
            criada_em TIMESTAMPTZ NOT NULL,
            atualizada_em TIMESTAMPTZ NOT NULL,
            id_externo TEXT,
            nota TEXT,
            ignorada BOOLEAN NOT NULL DEFAULT FALSE,
            UNIQUE (usuario_id, id_externo)
        )
        """,
        "CREATE INDEX dividas_usuario ON dividas (usuario_id)",
        """
        CREATE TABLE perfis (
            usuario_id UUID PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
            atualizado_em TIMESTAMPTZ NOT NULL,
            sentimento SMALLINT CHECK (sentimento BETWEEN 1 AND 5),
            preocupacao TEXT,
            tipo_renda TEXT,
            renda_mensal_centavos BIGINT,
            gasto_essencial_centavos BIGINT,
            reserva_centavos BIGINT,
            saldo_atual_centavos BIGINT
        )
        """,
        """
        CREATE TABLE travas (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            tipo TEXT NOT NULL,
            resfriamento_horas SMALLINT NOT NULL CHECK (resfriamento_horas IN (24, 48)),
            criada_em TIMESTAMPTZ NOT NULL,
            inicio TIME,
            fim TIME,
            dia_da_semana SMALLINT,
            desligamento_pedido_em TIMESTAMPTZ,
            UNIQUE (usuario_id, tipo)
        )
        """,
        """
        CREATE TABLE metas (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            nome TEXT NOT NULL,
            alvo_centavos BIGINT NOT NULL,
            guardado_centavos BIGINT NOT NULL,
            prazo DATE,
            criada_em TIMESTAMPTZ NOT NULL
        )
        """,
        "CREATE INDEX metas_usuario ON metas (usuario_id)",
        """
        CREATE TABLE suitability (
            usuario_id UUID PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
            perfil TEXT NOT NULL,
            pontos SMALLINT NOT NULL,
            respostas JSONB NOT NULL,
            motivos TEXT[] NOT NULL DEFAULT '{}',
            versao TEXT NOT NULL,
            respondido_em TIMESTAMPTZ NOT NULL
        )
        """,
    ),
)

ESPERA_DE_COMPRAS = Migracao(
    4,
    "regra das 48 horas: compras em espera",
    (
        """
        CREATE TABLE compras_em_espera (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            descricao TEXT NOT NULL,
            valor_centavos BIGINT NOT NULL CHECK (valor_centavos > 0),
            criada_em TIMESTAMPTZ NOT NULL,
            decisao TEXT,
            decidida_em TIMESTAMPTZ
        )
        """,
        "CREATE INDEX compras_em_espera_usuario ON compras_em_espera (usuario_id)",
    ),
)

CONTATO_DE_CONFIANCA = Migracao(
    5,
    "contato de confiança: vínculos e avisos no app",
    (
        """
        CREATE TABLE vinculos (
            id UUID PRIMARY KEY,
            titular_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            nome_do_titular TEXT NOT NULL,
            nome_do_contato TEXT NOT NULL,
            avisos TEXT[] NOT NULL DEFAULT '{}',
            codigo_hash TEXT NOT NULL UNIQUE,
            criado_em TIMESTAMPTZ NOT NULL,
            expira_em TIMESTAMPTZ NOT NULL,
            contato_id UUID REFERENCES usuarios(id) ON DELETE SET NULL,
            aceito_em TIMESTAMPTZ,
            encerrado_em TIMESTAMPTZ
        )
        """,
        "CREATE INDEX vinculos_titular ON vinculos (titular_id)",
        "CREATE INDEX vinculos_contato ON vinculos (contato_id)",
        """
        CREATE TABLE avisos_de_contato (
            id UUID PRIMARY KEY,
            vinculo_id UUID NOT NULL REFERENCES vinculos(id) ON DELETE CASCADE,
            titular_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            destinatario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            tipo TEXT NOT NULL,
            nome_do_titular TEXT NOT NULL,
            criado_em TIMESTAMPTZ NOT NULL,
            lido_em TIMESTAMPTZ
        )
        """,
        "CREATE INDEX avisos_de_contato_destinatario ON avisos_de_contato (destinatario_id)",
        "CREATE INDEX avisos_de_contato_vinculo ON avisos_de_contato (vinculo_id)",
    ),
)

DIARIO_DE_HUMOR = Migracao(
    6,
    "diário de humor",
    (
        """
        CREATE TABLE diario_de_humor (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            humor SMALLINT NOT NULL CHECK (humor BETWEEN 1 AND 5),
            registrado_em TIMESTAMPTZ NOT NULL,
            origem TEXT NOT NULL,
            causa TEXT
        )
        """,
        "CREATE INDEX diario_de_humor_usuario ON diario_de_humor (usuario_id)",
    ),
)

ENVELOPES = Migracao(
    7,
    "envelopes do orçamento no perfil",
    ("ALTER TABLE perfis ADD COLUMN envelopes JSONB",),
)

ESPERA_DE_CREDITO = Migracao(
    8,
    "oferta de crédito na espera",
    (
        "ALTER TABLE compras_em_espera ADD COLUMN tipo TEXT NOT NULL DEFAULT 'compra'",
        "ALTER TABLE compras_em_espera ADD COLUMN parcela_centavos BIGINT",
        "ALTER TABLE compras_em_espera ADD COLUMN meses INTEGER",
        "ALTER TABLE compras_em_espera ADD COLUMN quita UUID[] NOT NULL DEFAULT '{}'",
    ),
)

PAINEL_DO_CASAL = Migracao(
    9,
    "painel do casal",
    (
        """
        CREATE TABLE paineis_do_casal (
            id UUID PRIMARY KEY,
            convidante_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            nome_do_convidante TEXT NOT NULL,
            nome_do_convidado TEXT NOT NULL,
            codigo_hash TEXT NOT NULL UNIQUE,
            criado_em TIMESTAMPTZ NOT NULL,
            expira_em TIMESTAMPTZ NOT NULL,
            convidado_id UUID REFERENCES usuarios(id) ON DELETE CASCADE,
            aceito_em TIMESTAMPTZ,
            metas UUID[] NOT NULL DEFAULT '{}'
        )
        """,
        "CREATE INDEX paineis_do_casal_convidante ON paineis_do_casal (convidante_id)",
        "CREATE INDEX paineis_do_casal_convidado ON paineis_do_casal (convidado_id)",
    ),
)

CUIDADO_DE_PESSOA_IDOSA = Migracao(
    10,
    "cuidado de pessoa idosa",
    (
        """
        CREATE TABLE delegacoes_de_cuidado (
            id UUID PRIMARY KEY,
            titular_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            nome_da_titular TEXT NOT NULL,
            nome_da_cuidadora TEXT NOT NULL,
            itens TEXT[] NOT NULL,
            codigo_hash TEXT NOT NULL UNIQUE,
            criado_em TIMESTAMPTZ NOT NULL,
            expira_em TIMESTAMPTZ NOT NULL,
            cuidadora_id UUID REFERENCES usuarios(id) ON DELETE CASCADE,
            aceito_em TIMESTAMPTZ,
            palavra_combinada BOOLEAN NOT NULL DEFAULT FALSE,
            dica TEXT
        )
        """,
        "CREATE INDEX delegacoes_de_cuidado_titular ON delegacoes_de_cuidado (titular_id)",
        "CREATE INDEX delegacoes_de_cuidado_cuidadora ON delegacoes_de_cuidado (cuidadora_id)",
        """
        CREATE TABLE custos_do_cuidado (
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            transacao_id UUID NOT NULL REFERENCES transacoes(id) ON DELETE CASCADE,
            PRIMARY KEY (usuario_id, transacao_id)
        )
        """,
    ),
)

CARTOES_DE_CREDITO = Migracao(
    11,
    "fechamento e vencimento dos cartões",
    (
        """
        CREATE TABLE cartoes (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            apelido TEXT NOT NULL,
            conta_id TEXT NOT NULL,
            dia_fechamento SMALLINT NOT NULL CHECK (dia_fechamento BETWEEN 1 AND 31),
            dia_vencimento SMALLINT NOT NULL CHECK (dia_vencimento BETWEEN 1 AND 31),
            criado_em TIMESTAMPTZ NOT NULL,
            UNIQUE (usuario_id, conta_id)
        )
        """,
        "CREATE INDEX cartoes_usuario ON cartoes (usuario_id)",
    ),
)

CREDENCIAIS_OPEN_FINANCE = Migracao(
    12,
    "credenciais pessoais do Open Finance por usuário",
    (
        """
        CREATE TABLE credenciais_open_finance (
            usuario_id UUID PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
            client_id_cifrado TEXT NOT NULL,
            client_secret_cifrado TEXT NOT NULL,
            client_id_dica TEXT NOT NULL,
            atualizada_em TIMESTAMPTZ NOT NULL
        )
        """,
    ),
)

CICLOS_DE_TRILHA = Migracao(
    13,
    "ciclos de lições do Aprender mais",
    (
        """
        CREATE TABLE ciclos_de_trilha (
            id UUID PRIMARY KEY,
            usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            numero INTEGER NOT NULL CHECK (numero >= 2),
            criado_em TIMESTAMPTZ NOT NULL,
            etapas JSONB NOT NULL,
            UNIQUE (usuario_id, numero)
        )
        """,
    ),
)

INDICE_TRANSACOES_MODELO = Migracao(
    14,
    "índice parcial de transações classificadas pelo modelo",
    (
        "CREATE INDEX IF NOT EXISTS transacoes_usuario_modelo "
        "ON transacoes (usuario_id, data_hora DESC, id DESC) WHERE origem_categoria = 'modelo'",
    ),
)

CONTRAPARTE_DAS_TRANSACOES = Migracao(
    15,
    "pseudônimo da contraparte das transações",
    ("ALTER TABLE transacoes ADD COLUMN IF NOT EXISTS contraparte text",),
)

ACERVO_DE_CONSULTA = Migracao(
    16,
    "cópia do acervo oficial para responder sem o modelo",
    (
        """
        CREATE TABLE acervo_trecho (
            id TEXT PRIMARY KEY,
            norma TEXT NOT NULL,
            artigo TEXT,
            link TEXT NOT NULL,
            pagina INTEGER,
            ressalva TEXT,
            data_coleta TEXT,
            texto TEXT NOT NULL,
            busca TEXT NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (to_tsvector('portuguese', busca)) STORED
        )
        """,
        "CREATE INDEX acervo_trecho_tsv ON acervo_trecho USING GIN (tsv)",
    ),
)

MIGRACOES: tuple[Migracao, ...] = (
    ESQUEMA_INICIAL,
    CONEXOES_OPEN_FINANCE,
    MOTORES_FINANCEIROS,
    ESPERA_DE_COMPRAS,
    CONTATO_DE_CONFIANCA,
    DIARIO_DE_HUMOR,
    ENVELOPES,
    ESPERA_DE_CREDITO,
    PAINEL_DO_CASAL,
    CUIDADO_DE_PESSOA_IDOSA,
    CARTOES_DE_CREDITO,
    CREDENCIAIS_OPEN_FINANCE,
    CICLOS_DE_TRILHA,
    INDICE_TRANSACOES_MODELO,
    CONTRAPARTE_DAS_TRANSACOES,
    ACERVO_DE_CONSULTA,
)
