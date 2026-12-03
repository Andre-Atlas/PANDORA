"""Conexão com um banco pelo Open Finance (RF01). Só leitura: o PANDORA não inicia pagamentos."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID


class StatusConexao(StrEnum):
    SINCRONIZANDO = "sincronizando"
    ATUALIZADA = "atualizada"
    AGUARDANDO_PESSOA = "aguardando_pessoa"
    """O banco pediu mais um passo (um código, uma autorização): a pessoa precisa voltar à conexão."""
    FALHOU = "falhou"


@dataclass(frozen=True)
class ConexaoOpenFinance:
    id: UUID
    usuario_id: UUID
    item_id: UUID
    """Identificador da conexão no agregador."""
    instituicao: str
    ambiente_de_testes: bool
    status: StatusConexao
    criada_em: datetime
    sincronizada_em: datetime | None = None
    """Última vez em que a importação terminou bem."""
    transacoes_importadas: int | None = None
    """Quantas entraram na última importação."""
    avisos: tuple[str, ...] = ()

    @property
    def prefixo_das_contas(self) -> str:
        """Começo do `conta_id` de tudo o que veio por esta conexão."""
        return f"openfinance:{self.item_id}:"

    def sincronizando(self) -> ConexaoOpenFinance:
        return replace(self, status=StatusConexao.SINCRONIZANDO, avisos=())

    def atualizada(self, quando: datetime, importadas: int, avisos: tuple[str, ...]) -> ConexaoOpenFinance:
        return replace(
            self,
            status=StatusConexao.ATUALIZADA,
            sincronizada_em=quando,
            transacoes_importadas=importadas,
            avisos=avisos,
        )

    def aguardando_pessoa(self, aviso: str) -> ConexaoOpenFinance:
        return replace(self, status=StatusConexao.AGUARDANDO_PESSOA, avisos=(aviso,))

    def falhou(self, motivo: str) -> ConexaoOpenFinance:
        return replace(self, status=StatusConexao.FALHOU, avisos=(motivo,))


@dataclass(frozen=True)
class CredencialOpenFinance:
    usuario_id: UUID
    client_id_cifrado: str
    client_secret_cifrado: str
    client_id_dica: str
    atualizada_em: datetime


@dataclass(frozen=True)
class ResumoCredencialOpenFinance:
    configurada: bool
    origem: Literal["pessoal", "servidor", "nenhuma"]
    client_id_dica: str | None = None
    atualizada_em: datetime | None = None
