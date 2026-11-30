"""Porta do agregador de Open Finance (RF01). Só leitura, mais a desconexão pedida pela pessoa."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pandora_api.portas.ingestao import LeituraExtrato


class SituacaoNoBanco(StrEnum):
    ATUALIZANDO = "atualizando"
    """O agregador ainda está buscando os dados."""
    PRONTA = "pronta"
    DESATUALIZADA = "desatualizada"
    """A última busca falhou, mas pode haver dados de uma busca anterior."""
    AGUARDANDO_PESSOA = "aguardando_pessoa"
    RECUSADA = "recusada"
    """O banco não aceitou o acesso (senha, bloqueio ou autorização retirada)."""


@dataclass(frozen=True)
class ItemNoAgregador:
    id: UUID
    dono: str | None
    """Identificador que o PANDORA informou ao abrir a conexão: o id da conta da pessoa."""
    instituicao: str
    ambiente_de_testes: bool
    situacao: SituacaoNoBanco
    incompleto: bool = False
    """O agregador avisou que parte dos dados não veio."""


class BancoAberto(Protocol):
    """Todos os métodos levantam `OpenFinanceIndisponivel` quando o agregador falha."""

    def token_de_conexao(self, dono: str, item_id: UUID | None = None) -> str:
        """Chave de curta duração para o front abrir a tela de conexão. Com `item_id`, reabre uma que existe."""
        ...

    def item(self, item_id: UUID) -> ItemNoAgregador | None: ...

    def transacoes(self, item_id: UUID, desde: date) -> LeituraExtrato:
        """Lançamentos já ocorridos das contas e cartões da conexão, mascarados e com `id_externo`.

        O `conta_id` começa por `openfinance:<item_id>:`.
        """
        ...

    def apagar_item(self, item_id: UUID) -> None:
        """Encerra o compartilhamento no agregador. Não falha se a conexão já não existir."""
        ...
