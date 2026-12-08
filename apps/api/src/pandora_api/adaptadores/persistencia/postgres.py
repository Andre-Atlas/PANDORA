"""Repositórios em Postgres (psycopg 3). O mesmo banco pgvector do RAG."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import fields
from enum import Enum
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from pandora_api.adaptadores.dados.trilha_json import etapa_de_dados, etapa_para_dados
from pandora_api.adaptadores.persistencia.migracoes import MIGRACOES, Migracao
from pandora_api.dominio.cartoes import Cartao
from pandora_api.dominio.casal import Casal
from pandora_api.dominio.consentimento import Consentimento, Finalidade
from pandora_api.dominio.cuidado import Delegacao, Item
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida
from pandora_api.dominio.espera import CompraEmEspera, Decisao, TipoDeEspera
from pandora_api.dominio.extrato import Extrato, StatusExtrato
from pandora_api.dominio.humor import CausaDoHumor, OrigemDoRegistro, RegistroDeHumor
from pandora_api.dominio.meta import Meta
from pandora_api.dominio.open_finance import ConexaoOpenFinance, CredencialOpenFinance, StatusConexao
from pandora_api.dominio.perfil import Envelope, Perfil, Preocupacao, TipoRenda
from pandora_api.dominio.suitability import PerfilDeInvestidor, ResultadoSuitability
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Parcela,
    Transacao,
)
from pandora_api.dominio.travas import TipoTrava, Trava
from pandora_api.dominio.trilha import CicloDeTrilha
from pandora_api.dominio.usuario import Sessao, Usuario
from pandora_api.dominio.vinculo import Aviso, TipoAviso, Vinculo

# Chave da trava que impede duas instâncias de migrarem ao mesmo tempo.
_TRAVA_MIGRACAO = 7_261_903


class BancoPostgres:
    def __init__(self, url: str) -> None:
        # Sessão sempre em UTC: datas saem do banco no mesmo fuso em que entram.
        self.pool = ConnectionPool(url, kwargs={"row_factory": dict_row, "options": "-c TimeZone=UTC"}, open=True)

    def migrar(self, migracoes: tuple[Migracao, ...] = MIGRACOES) -> list[int]:
        """Aplica o que falta, numa transação só. Devolve as versões aplicadas agora."""
        aplicadas = []
        with self.conexao() as con:
            con.execute("SELECT pg_advisory_xact_lock(%s)", (_TRAVA_MIGRACAO,))
            con.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                    versao INTEGER PRIMARY KEY,
                    nome TEXT NOT NULL,
                    aplicada_em TIMESTAMPTZ NOT NULL DEFAULT now()
                )"""
            )
            feitas = {linha["versao"] for linha in con.execute("SELECT versao FROM schema_migrations")}
            for migracao in sorted(migracoes, key=lambda m: m.versao):
                if migracao.versao in feitas:
                    continue
                for comando in migracao.comandos:
                    con.execute(comando)
                con.execute(
                    "INSERT INTO schema_migrations (versao, nome) VALUES (%s, %s)", (migracao.versao, migracao.nome)
                )
                aplicadas.append(migracao.versao)
        return aplicadas

    @contextmanager
    def conexao(self) -> Iterator[psycopg.Connection]:
        with self.pool.connection() as con:
            yield con

    def fechar(self) -> None:
        self.pool.close()


class UsuariosPostgres:
    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def adicionar(self, u: Usuario) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "INSERT INTO usuarios (id, email, senha_hash, criado_em) VALUES (%s, %s, %s, %s)",
                (u.id, u.email, u.senha_hash, u.criado_em),
            )

    def _um(self, sql: str, parametro: object) -> Usuario | None:
        with self._banco.conexao() as con:
            linha = con.execute(sql, (parametro,)).fetchone()
        return Usuario(**linha) if linha else None

    def por_email(self, email: str) -> Usuario | None:
        return self._um("SELECT id, email, senha_hash, criado_em FROM usuarios WHERE email = %s", email)

    def por_id(self, usuario_id: UUID) -> Usuario | None:
        return self._um("SELECT id, email, senha_hash, criado_em FROM usuarios WHERE id = %s", usuario_id)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM usuarios WHERE id = %s", (usuario_id,))


class SessoesPostgres:
    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def adicionar(self, s: Sessao) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "INSERT INTO sessoes (token_hash, usuario_id, criada_em, expira_em) VALUES (%s, %s, %s, %s)",
                (s.token_hash, s.usuario_id, s.criada_em, s.expira_em),
            )

    def por_token_hash(self, token_hash: str) -> Sessao | None:
        with self._banco.conexao() as con:
            linha = con.execute(
                "SELECT token_hash, usuario_id, criada_em, expira_em FROM sessoes WHERE token_hash = %s",
                (token_hash,),
            ).fetchone()
        return Sessao(**linha) if linha else None

    def remover(self, token_hash: str) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM sessoes WHERE token_hash = %s", (token_hash,))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM sessoes WHERE usuario_id = %s", (usuario_id,))


class ConsentimentosPostgres:
    _COLUNAS = "id, usuario_id, finalidade, versao_termo, aceito_em, revogado_em"

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    @staticmethod
    def _de_linha(linha: dict) -> Consentimento:
        return Consentimento(**{**linha, "finalidade": Finalidade(linha["finalidade"])})

    def adicionar(self, c: Consentimento) -> None:
        with self._banco.conexao() as con:
            con.execute(
                f"INSERT INTO consentimentos ({self._COLUNAS}) VALUES (%s, %s, %s, %s, %s, %s)",
                (c.id, c.usuario_id, c.finalidade.value, c.versao_termo, c.aceito_em, c.revogado_em),
            )

    def atualizar(self, c: Consentimento) -> None:
        with self._banco.conexao() as con:
            con.execute("UPDATE consentimentos SET revogado_em = %s WHERE id = %s", (c.revogado_em, c.id))

    def por_id(self, consentimento_id: UUID) -> Consentimento | None:
        with self._banco.conexao() as con:
            linha = con.execute(
                f"SELECT {self._COLUNAS} FROM consentimentos WHERE id = %s", (consentimento_id,)
            ).fetchone()
        return self._de_linha(linha) if linha else None

    def do_usuario(self, usuario_id: UUID) -> list[Consentimento]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM consentimentos WHERE usuario_id = %s", (usuario_id,)
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM consentimentos WHERE usuario_id = %s", (usuario_id,))


class ExtratosPostgres:
    _COLUNAS = "id, usuario_id, nome_arquivo, status, recebido_em, transacoes_importadas, avisos"

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def salvar(self, e: Extrato) -> None:
        with self._banco.conexao() as con:
            con.execute(
                f"""INSERT INTO extratos ({self._COLUNAS}) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status,
                    transacoes_importadas = EXCLUDED.transacoes_importadas, avisos = EXCLUDED.avisos""",
                (
                    e.id,
                    e.usuario_id,
                    e.nome_arquivo,
                    e.status.value,
                    e.recebido_em,
                    e.transacoes_importadas,
                    list(e.avisos),
                ),
            )

    def por_id(self, usuario_id: UUID, extrato_id: UUID) -> Extrato | None:
        with self._banco.conexao() as con:
            linha = con.execute(
                f"SELECT {self._COLUNAS} FROM extratos WHERE id = %s AND usuario_id = %s", (extrato_id, usuario_id)
            ).fetchone()
        if linha is None:
            return None
        return Extrato(**{**linha, "status": StatusExtrato(linha["status"]), "avisos": tuple(linha["avisos"])})

    def interromper_pendentes(self, aviso: str) -> int:
        with self._banco.conexao() as con:
            return con.execute(
                "UPDATE extratos SET status = %s, transacoes_importadas = 0, avisos = %s WHERE status = %s",
                (StatusExtrato.FALHOU.value, [aviso], StatusExtrato.PROCESSANDO.value),
            ).rowcount

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM extratos WHERE usuario_id = %s", (usuario_id,))


class TransacoesPostgres:
    _COLUNAS = (
        "id, conta_id, data_hora, valor_centavos, forma_pagamento, descricao_mascarada, mcc, categoria, "
        "origem_categoria, confianca_categoria, versao_modelo, essencial, parcela_numero, parcela_total, contraparte"
    )

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    @staticmethod
    def _de_linha(linha: dict) -> Transacao:
        numero, total = linha.pop("parcela_numero"), linha.pop("parcela_total")
        return Transacao(
            **{
                **linha,
                "data_hora": linha["data_hora"].astimezone(FUSO_DA_PESSOA),
                "forma_pagamento": FormaPagamento(linha["forma_pagamento"]),
                "categoria": Categoria(linha["categoria"]),
                "origem_categoria": OrigemCategoria(linha["origem_categoria"]),
                "parcela": Parcela(numero, total) if numero else None,
            }
        )

    @staticmethod
    def _valores(usuario_id: UUID, t: Transacao) -> tuple:
        return (
            t.id,
            usuario_id,
            t.conta_id,
            t.data_hora,
            t.mes,
            t.valor_centavos,
            t.forma_pagamento.value,
            t.descricao_mascarada,
            t.mcc,
            t.categoria.value,
            t.origem_categoria.value,
            t.confianca_categoria,
            t.versao_modelo,
            t.essencial,
            t.parcela.numero if t.parcela else None,
            t.parcela.total if t.parcela else None,
            t.contraparte,
        )

    def adicionar(self, usuario_id: UUID, transacoes: list[Transacao]) -> None:
        if not transacoes:
            return
        with self._banco.conexao() as con, con.cursor() as cur:
            cur.executemany(
                """INSERT INTO transacoes (id, usuario_id, conta_id, data_hora, mes, valor_centavos, forma_pagamento,
                    descricao_mascarada, mcc, categoria, origem_categoria, confianca_categoria, versao_modelo,
                    essencial, parcela_numero, parcela_total, contraparte)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [self._valores(usuario_id, t) for t in transacoes],
            )

    def atualizar(self, usuario_id: UUID, t: Transacao) -> None:
        self.atualizar_em_lote(usuario_id, [t])

    def atualizar_em_lote(self, usuario_id: UUID, transacoes: Sequence[Transacao]) -> None:
        if not transacoes:
            return
        with self._banco.conexao() as con, con.cursor() as cur:
            # Os dois primeiros valores são id e usuario_id, que não mudam.
            cur.executemany(
                """UPDATE transacoes SET conta_id = %s, data_hora = %s, mes = %s, valor_centavos = %s,
                    forma_pagamento = %s, descricao_mascarada = %s, mcc = %s, categoria = %s, origem_categoria = %s,
                    confianca_categoria = %s, versao_modelo = %s, essencial = %s, parcela_numero = %s,
                    parcela_total = %s, contraparte = %s WHERE id = %s AND usuario_id = %s""",
                [(*self._valores(usuario_id, t)[2:], t.id, usuario_id) for t in transacoes],
            )

    def por_ids(self, usuario_id: UUID, ids: Sequence[UUID]) -> list[Transacao]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE usuario_id = %s AND id = ANY(%s)",
                (usuario_id, list(ids)),
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def corrigidas_pela_pessoa(self, usuario_id: UUID) -> list[Transacao]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE usuario_id = %s AND origem_categoria = %s "
                "ORDER BY data_hora, id",
                (usuario_id, OrigemCategoria.PESSOA.value),
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def de_origem_modelo(self, usuario_id: UUID) -> list[Transacao]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE usuario_id = %s AND origem_categoria = %s "
                "ORDER BY data_hora, id",
                (usuario_id, OrigemCategoria.MODELO.value),
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def remover_das_contas(self, usuario_id: UUID, prefixo: str) -> int:
        with self._banco.conexao() as con:
            return con.execute(
                "DELETE FROM transacoes WHERE usuario_id = %s AND starts_with(conta_id, %s)", (usuario_id, prefixo)
            ).rowcount

    def por_id(self, usuario_id: UUID, transacao_id: UUID) -> Transacao | None:
        with self._banco.conexao() as con:
            linha = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE id = %s AND usuario_id = %s", (transacao_id, usuario_id)
            ).fetchone()
        return self._de_linha(linha) if linha else None

    # Sem a extensão unaccent: tira os acentos do português na própria consulta.
    _SEM_ACENTO = (
        "upper(translate(descricao_mascarada, "
        "'áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', "
        "'aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC'))"
    )

    def listar(
        self,
        usuario_id: UUID,
        mes: str | None,
        categoria: Categoria | None,
        deslocamento: int,
        limite: int,
        busca: str | None = None,
        confianca_abaixo_de: float | None = None,
    ) -> tuple[list[Transacao], int]:
        filtro = (
            "usuario_id = %(u)s AND (%(m)s::text IS NULL OR mes = %(m)s) "
            "AND (%(c)s::text IS NULL OR categoria = %(c)s) "
            f"AND (%(b)s::text IS NULL OR {self._SEM_ACENTO} LIKE %(b)s ESCAPE '\\') "
            "AND (%(limiar)s::double precision IS NULL OR "
            "(origem_categoria = %(origem_modelo)s AND confianca_categoria IS NOT NULL "
            "AND confianca_categoria < %(limiar)s))"
        )
        trecho = None
        if busca:
            escapado = busca.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            trecho = f"%{escapado}%"
        p = {
            "u": usuario_id,
            "m": mes,
            "c": categoria.value if categoria else None,
            "b": trecho,
            "limiar": confianca_abaixo_de,
            "origem_modelo": OrigemCategoria.MODELO.value,
            "o": deslocamento,
            "l": limite,
        }
        with self._banco.conexao() as con:
            total = con.execute(f"SELECT count(*) AS n FROM transacoes WHERE {filtro}", p).fetchone()["n"]
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE {filtro} "
                "ORDER BY data_hora DESC, id DESC OFFSET %(o)s LIMIT %(l)s",
                p,
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas], total

    def do_mes(self, usuario_id: UUID, mes: str) -> list[Transacao]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE usuario_id = %s AND mes = %s", (usuario_id, mes)
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def dos_meses(self, usuario_id: UUID, meses: Sequence[str]) -> list[Transacao]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM transacoes WHERE usuario_id = %s AND mes = ANY(%s) "
                "ORDER BY data_hora, id",
                (usuario_id, list(meses)),
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM transacoes WHERE usuario_id = %s", (usuario_id,))


class ConexoesPostgres:
    _COLUNAS = (
        "id, usuario_id, item_id, instituicao, ambiente_de_testes, status, criada_em, sincronizada_em, "
        "transacoes_importadas, avisos"
    )

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def salvar(self, c: ConexaoOpenFinance) -> None:
        with self._banco.conexao() as con:
            con.execute(
                f"""INSERT INTO conexoes_open_finance ({self._COLUNAS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status, sincronizada_em = EXCLUDED.sincronizada_em,
                    transacoes_importadas = EXCLUDED.transacoes_importadas, avisos = EXCLUDED.avisos""",
                (
                    c.id,
                    c.usuario_id,
                    c.item_id,
                    c.instituicao,
                    c.ambiente_de_testes,
                    c.status.value,
                    c.criada_em,
                    c.sincronizada_em,
                    c.transacoes_importadas,
                    list(c.avisos),
                ),
            )

    def _buscar(self, filtro: str, parametros: tuple) -> list[ConexaoOpenFinance]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {self._COLUNAS} FROM conexoes_open_finance WHERE {filtro}", parametros
            ).fetchall()
        return [
            ConexaoOpenFinance(**{**x, "status": StatusConexao(x["status"]), "avisos": tuple(x["avisos"])})
            for x in linhas
        ]

    def por_id(self, usuario_id: UUID, conexao_id: UUID) -> ConexaoOpenFinance | None:
        return next(iter(self._buscar("id = %s AND usuario_id = %s", (conexao_id, usuario_id))), None)

    def por_item(self, item_id: UUID) -> ConexaoOpenFinance | None:
        return next(iter(self._buscar("item_id = %s", (item_id,))), None)

    def do_usuario(self, usuario_id: UUID) -> list[ConexaoOpenFinance]:
        return self._buscar("usuario_id = %s", (usuario_id,))

    def todas(self) -> list[ConexaoOpenFinance]:
        return self._buscar("TRUE", ())

    def remover(self, usuario_id: UUID, conexao_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "DELETE FROM conexoes_open_finance WHERE id = %s AND usuario_id = %s", (conexao_id, usuario_id)
            )

    def interromper_pendentes(self, aviso: str) -> int:
        with self._banco.conexao() as con:
            return con.execute(
                "UPDATE conexoes_open_finance SET status = %s, avisos = %s WHERE status = %s",
                (StatusConexao.FALHOU.value, [aviso], StatusConexao.SINCRONIZANDO.value),
            ).rowcount

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM conexoes_open_finance WHERE usuario_id = %s", (usuario_id,))


class _TabelaDaPessoa:
    """Tabela cujas colunas têm o mesmo nome dos campos do objeto de domínio."""

    tabela: str
    colunas: tuple[str, ...]
    chave: str = "id"
    tipo: type

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def _para_o_banco(self, campo: str, valor):
        return valor.value if isinstance(valor, Enum) else valor

    def _de_linha(self, linha: dict):
        return self.tipo(**linha)

    def salvar(self, item) -> None:
        nomes = ", ".join(self.colunas)
        marcas = ", ".join(["%s"] * len(self.colunas))
        mudam = ", ".join(f"{c} = EXCLUDED.{c}" for c in self.colunas if c not in (self.chave, "usuario_id"))
        with self._banco.conexao() as con:
            con.execute(
                f"INSERT INTO {self.tabela} ({nomes}) VALUES ({marcas}) "
                f"ON CONFLICT ({self.chave}) DO UPDATE SET {mudam}",
                [self._para_o_banco(c, getattr(item, c)) for c in self.colunas],
            )

    def _buscar(self, filtro: str, parametros: tuple) -> list:
        with self._banco.conexao() as con:
            linhas = con.execute(
                f"SELECT {', '.join(self.colunas)} FROM {self.tabela} WHERE {filtro}", parametros
            ).fetchall()
        return [self._de_linha(linha) for linha in linhas]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(f"DELETE FROM {self.tabela} WHERE usuario_id = %s", (usuario_id,))


class _VariosPorPessoa(_TabelaDaPessoa):
    def por_id(self, usuario_id: UUID, item_id: UUID):
        return next(iter(self._buscar("id = %s AND usuario_id = %s", (item_id, usuario_id))), None)

    def do_usuario(self, usuario_id: UUID) -> list:
        return self._buscar("usuario_id = %s", (usuario_id,))

    def remover(self, usuario_id: UUID, item_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(f"DELETE FROM {self.tabela} WHERE id = %s AND usuario_id = %s", (item_id, usuario_id))


class _UmPorPessoa(_TabelaDaPessoa):
    chave = "usuario_id"

    def do_usuario(self, usuario_id: UUID):
        return next(iter(self._buscar("usuario_id = %s", (usuario_id,))), None)


def _colunas(tipo: type) -> tuple[str, ...]:
    return tuple(c.name for c in fields(tipo))


class CredenciaisOpenFinancePostgres(_UmPorPessoa):
    tabela = "credenciais_open_finance"
    tipo = CredencialOpenFinance
    colunas = _colunas(CredencialOpenFinance)

    def remover(self, usuario_id: UUID) -> None:
        self.apagar_do_usuario(usuario_id)


class DividasPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "dividas", Divida, _colunas(Divida)

    def _de_linha(self, linha: dict) -> Divida:
        return Divida(
            **{**linha, "modalidade": Modalidade(linha["modalidade"]), "origem": OrigemDivida(linha["origem"])}
        )


class TravasPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "travas", Trava, _colunas(Trava)

    def _de_linha(self, linha: dict) -> Trava:
        return Trava(**{**linha, "tipo": TipoTrava(linha["tipo"])})


class MetasPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "metas", Meta, _colunas(Meta)


class CartoesPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "cartoes", Cartao, _colunas(Cartao)


class EsperasPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "compras_em_espera", CompraEmEspera, _colunas(CompraEmEspera)

    def _para_o_banco(self, campo: str, valor):
        return list(valor) if campo == "quita" else super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> CompraEmEspera:
        decisao = linha["decisao"]
        return CompraEmEspera(
            **{
                **linha,
                "decisao": Decisao(decisao) if decisao else None,
                "tipo": TipoDeEspera(linha["tipo"]),
                "quita": tuple(linha["quita"]),
            }
        )


class DiarioPostgres(_VariosPorPessoa):
    tabela, tipo, colunas = "diario_de_humor", RegistroDeHumor, _colunas(RegistroDeHumor)

    def _de_linha(self, linha: dict) -> RegistroDeHumor:
        causa = linha["causa"]
        return RegistroDeHumor(
            **{
                **linha,
                "origem": OrigemDoRegistro(linha["origem"]),
                "causa": CausaDoHumor(causa) if causa else None,
            }
        )


class PerfisPostgres(_UmPorPessoa):
    tabela, tipo, colunas = "perfis", Perfil, _colunas(Perfil)

    def _para_o_banco(self, campo: str, valor):
        if campo == "envelopes":
            return None if valor is None else Jsonb({str(k): v for k, v in valor.items()})
        return super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> Perfil:
        preocupacao, tipo_renda, envelopes = linha["preocupacao"], linha["tipo_renda"], linha["envelopes"]
        return Perfil(
            **{
                **linha,
                "envelopes": None if envelopes is None else {Envelope(k): v for k, v in envelopes.items()},
                "preocupacao": Preocupacao(preocupacao) if preocupacao else None,
                "tipo_renda": TipoRenda(tipo_renda) if tipo_renda else None,
            }
        )


class SuitabilityPostgres(_UmPorPessoa):
    tabela, tipo, colunas = "suitability", ResultadoSuitability, _colunas(ResultadoSuitability)

    def _para_o_banco(self, campo: str, valor):
        if campo == "respostas":
            return Jsonb(dict(valor))
        if campo == "motivos":
            return list(valor)
        return super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> ResultadoSuitability:
        return ResultadoSuitability(
            **{**linha, "perfil": PerfilDeInvestidor(linha["perfil"]), "motivos": tuple(linha["motivos"])}
        )


class CasaisPostgres(_TabelaDaPessoa):
    tabela, tipo, colunas = "paineis_do_casal", Casal, _colunas(Casal)

    def _para_o_banco(self, campo: str, valor):
        return list(valor) if campo == "metas" else super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> Casal:
        return Casal(**{**linha, "metas": tuple(linha["metas"])})

    def por_codigo(self, codigo_hash: str) -> Casal | None:
        return next(iter(self._buscar("codigo_hash = %s", (codigo_hash,))), None)

    def da_pessoa(self, usuario_id: UUID) -> list[Casal]:
        return self._buscar("convidante_id = %s OR convidado_id = %s", (usuario_id, usuario_id))

    def remover(self, casal_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM paineis_do_casal WHERE id = %s", (casal_id,))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "DELETE FROM paineis_do_casal WHERE convidante_id = %s OR convidado_id = %s", (usuario_id, usuario_id)
            )


class DelegacoesPostgres(_TabelaDaPessoa):
    tabela, tipo, colunas = "delegacoes_de_cuidado", Delegacao, _colunas(Delegacao)

    def _para_o_banco(self, campo: str, valor):
        return [str(i) for i in valor] if campo == "itens" else super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> Delegacao:
        return Delegacao(**{**linha, "itens": tuple(Item(i) for i in linha["itens"])})

    def por_id(self, delegacao_id: UUID) -> Delegacao | None:
        return next(iter(self._buscar("id = %s", (delegacao_id,))), None)

    def por_codigo(self, codigo_hash: str) -> Delegacao | None:
        return next(iter(self._buscar("codigo_hash = %s", (codigo_hash,))), None)

    def da_titular(self, usuario_id: UUID) -> list[Delegacao]:
        return self._buscar("titular_id = %s", (usuario_id,))

    def da_cuidadora(self, usuario_id: UUID) -> list[Delegacao]:
        return self._buscar("cuidadora_id = %s", (usuario_id,))

    def remover(self, delegacao_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM delegacoes_de_cuidado WHERE id = %s", (delegacao_id,))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "DELETE FROM delegacoes_de_cuidado WHERE titular_id = %s OR cuidadora_id = %s",
                (usuario_id, usuario_id),
            )


class CustosDoCuidadoPostgres(_TabelaDaPessoa):
    tabela = "custos_do_cuidado"

    def marcar(self, usuario_id: UUID, transacao_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "INSERT INTO custos_do_cuidado (usuario_id, transacao_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (usuario_id, transacao_id),
            )

    def desmarcar(self, usuario_id: UUID, transacao_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "DELETE FROM custos_do_cuidado WHERE usuario_id = %s AND transacao_id = %s", (usuario_id, transacao_id)
            )

    def marcadas(self, usuario_id: UUID) -> set[UUID]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                "SELECT transacao_id FROM custos_do_cuidado WHERE usuario_id = %s", (usuario_id,)
            ).fetchall()
        return {linha["transacao_id"] for linha in linhas}


class VinculosPostgres(_TabelaDaPessoa):
    tabela, tipo, colunas = "vinculos", Vinculo, _colunas(Vinculo)

    def _para_o_banco(self, campo: str, valor):
        if campo == "avisos":
            return [str(t) for t in valor]
        return super()._para_o_banco(campo, valor)

    def _de_linha(self, linha: dict) -> Vinculo:
        return Vinculo(**{**linha, "avisos": tuple(TipoAviso(t) for t in linha["avisos"])})

    def por_id(self, vinculo_id: UUID) -> Vinculo | None:
        return next(iter(self._buscar("id = %s", (vinculo_id,))), None)

    def por_codigo(self, codigo_hash: str) -> Vinculo | None:
        return next(iter(self._buscar("codigo_hash = %s", (codigo_hash,))), None)

    def do_titular(self, titular_id: UUID) -> list[Vinculo]:
        return self._buscar("titular_id = %s", (titular_id,))

    def do_contato(self, contato_id: UUID) -> list[Vinculo]:
        return self._buscar("contato_id = %s", (contato_id,))

    def remover(self, vinculo_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM vinculos WHERE id = %s", (vinculo_id,))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM vinculos WHERE titular_id = %s", (usuario_id,))


class AvisosPostgres(_TabelaDaPessoa):
    tabela, tipo, colunas = "avisos_de_contato", Aviso, _colunas(Aviso)

    def _de_linha(self, linha: dict) -> Aviso:
        return Aviso(**{**linha, "tipo": TipoAviso(linha["tipo"])})

    def por_id(self, destinatario_id: UUID, aviso_id: UUID) -> Aviso | None:
        return next(iter(self._buscar("id = %s AND destinatario_id = %s", (aviso_id, destinatario_id))), None)

    def recebidos(self, destinatario_id: UUID) -> list[Aviso]:
        return self._buscar("destinatario_id = %s", (destinatario_id,))

    def do_vinculo(self, vinculo_id: UUID) -> list[Aviso]:
        return self._buscar("vinculo_id = %s", (vinculo_id,))

    def remover_do_vinculo(self, vinculo_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM avisos_de_contato WHERE vinculo_id = %s", (vinculo_id,))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "DELETE FROM avisos_de_contato WHERE titular_id = %s OR destinatario_id = %s",
                (usuario_id, usuario_id),
            )


class CiclosDeTrilhaPostgres:
    """Cada ciclo é uma linha nova; nada aqui atualiza ou apaga um ciclo, exceto a exclusão da conta."""

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def acrescentar(self, ciclo: CicloDeTrilha) -> None:
        with self._banco.conexao() as con:
            con.execute(
                "INSERT INTO ciclos_de_trilha (id, usuario_id, numero, criado_em, etapas) VALUES (%s, %s, %s, %s, %s)",
                (
                    ciclo.id,
                    ciclo.usuario_id,
                    ciclo.numero,
                    ciclo.criado_em,
                    Jsonb([etapa_para_dados(e) for e in ciclo.etapas]),
                ),
            )

    def do_usuario(self, usuario_id: UUID) -> list[CicloDeTrilha]:
        with self._banco.conexao() as con:
            linhas = con.execute(
                "SELECT id, usuario_id, numero, criado_em, etapas FROM ciclos_de_trilha "
                "WHERE usuario_id = %s ORDER BY numero",
                (usuario_id,),
            ).fetchall()
        return [
            CicloDeTrilha(
                linha["id"],
                linha["usuario_id"],
                linha["numero"],
                linha["criado_em"],
                tuple(etapa_de_dados(e) for e in linha["etapas"]),
            )
            for linha in linhas
        ]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        with self._banco.conexao() as con:
            con.execute("DELETE FROM ciclos_de_trilha WHERE usuario_id = %s", (usuario_id,))
