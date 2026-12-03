"""Porta do agregador de Open Finance (RF01). Só leitura, mais a desconexão pedida pela pessoa."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pandora_api.dominio.divida import Modalidade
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


@dataclass(frozen=True)
class DividaNoBanco:
    id_externo: str
    """Começa por `openfinance:<item_id>:`."""
    credor: str
    modalidade: Modalidade
    saldo_centavos: int
    cet_anual: Decimal | None = None
    """Em % ao ano."""
    parcela_mensal_centavos: int | None = None
    parcelas_restantes: int | None = None
    saldo_original_centavos: int | None = None
    dias_atraso: int = 0
    nota: str | None = None


@dataclass(frozen=True)
class LeituraDividas:
    dividas: tuple[DividaNoBanco, ...]
    avisos: tuple[str, ...] = ()


class Cifrador(Protocol):
    """Cifra e decifra segredos em repouso (ex.: chaves pessoais do agregador)."""

    def cifrar(self, texto: str, contexto: str = "") -> str: ...
    def decifrar(self, token: str, contexto: str = "") -> str: ...


class BancoAberto(Protocol):
    """Todos os métodos levantam `OpenFinanceIndisponivel` quando o agregador falha."""

    def validar(self) -> None:
        """Confere se as credenciais do agregador são aceitas antes de salvá-las."""
        ...

    def fechar(self) -> None:
        """Libera recursos HTTP associados ao cliente, quando houver."""
        ...

    def token_de_conexao(self, dono: str, item_id: UUID | None = None) -> str:
        """Chave de curta duração para o front abrir a tela de conexão. Com `item_id`, reabre uma que existe."""
        ...

    def item(self, item_id: UUID) -> ItemNoAgregador | None: ...

    def atualizar_item(self, item_id: UUID) -> bool:
        """Pede ao agregador que busque os dados de novo, sem a pessoa digitar nada.

        `False` quando o banco exige a pessoa (senha, código ou nova autorização): aí só a tela de conexão resolve.
        """
        ...

    def transacoes(self, item_id: UUID, desde: date) -> LeituraExtrato:
        """Lançamentos já ocorridos das contas e cartões da conexão, mascarados e com `id_externo`.

        O `conta_id` começa por `openfinance:<item_id>:`.
        """
        ...

    def dividas(self, item_id: UUID) -> LeituraDividas:
        """Empréstimos, financiamentos, cheque especial e fatura de cartão vencida."""
        ...

    def apagar_item(self, item_id: UUID) -> None:
        """Encerra o compartilhamento no agregador. Não falha se a conexão já não existir."""
        ...


class FabricaBancoAberto(Protocol):
    """Cria um cliente de `BancoAberto` para as credenciais pessoais de um usuário."""

    def __call__(self, client_id: str, client_secret: str) -> BancoAberto: ...
