"""Portas da ingestão de extratos (RF01) e do classificador (RF02)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from pandora_api.dominio.transacao import Categoria, Transacao, TransacaoLida


@dataclass(frozen=True)
class LeituraExtrato:
    transacoes: tuple[TransacaoLida, ...]
    avisos: tuple[str, ...] = field(default_factory=tuple)
    """Linhas que não deu para ler e por quê. Nada é inventado para tapar buraco."""


class LeitorExtrato(Protocol):
    def ler(self, nome_arquivo: str, conteudo: bytes) -> LeituraExtrato:
        """Lê o arquivo, já com a descrição mascarada (RNF01).

        Levanta `FormatoNaoSuportado`, `ArquivoIlegivel` ou `PrecisaDeOcr`.
        """
        ...


class LeitorDeDocumento(Protocol):
    def texto(self, conteudo: bytes) -> str:
        """O texto de um PDF que não é extrato. Quem chama não guarda nem registra o que veio.

        Levanta `ArquivoIlegivel` ou `PrecisaDeOcr`.
        """
        ...


class LeitorOcr(Protocol):
    def ler(self, conteudo: bytes) -> LeituraExtrato:
        """Lê um PDF escaneado. Demora minutos: não chamar dentro da requisição.

        Levanta `ArquivoIlegivel` ou `OcrIndisponivel`.
        """
        ...


@dataclass(frozen=True)
class Classificacao:
    categoria: Categoria
    confianca: float | None
    versao_modelo: str
    essencial: bool


class ClassificadorTransacoes(Protocol):
    def classificar(self, transacoes: Sequence[TransacaoLida]) -> list[Classificacao]:
        """Uma classificação por transação, na mesma ordem."""
        ...

    def essencial(self, transacao: Transacao, categoria: Categoria) -> bool:
        """Reavalia o Mínimo Existencial quando a pessoa corrige a categoria (RF10)."""
        ...
