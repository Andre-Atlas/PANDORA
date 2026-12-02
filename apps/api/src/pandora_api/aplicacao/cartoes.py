"""Fechamento e vencimento dos cartões, para a previsão de caixa pôr cada fatura no dia certo (RF13)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from uuid import UUID, uuid4

from pandora_api.dominio.cartoes import Cartao
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import CartaoJaCadastrado, CartaoNaoEncontrado, RespostaInvalida
from pandora_api.dominio.transacao import FormaPagamento
from pandora_api.portas.repositorios import RepositorioCartoes, RepositorioTransacoes
from pandora_api.portas.servicos import Relogio

MESES_PARA_ACHAR_CARTOES = 6


@dataclass(frozen=True)
class ContaDeCartao:
    conta_id: str
    lancamentos: int


class Cartoes:
    def __init__(
        self, repositorio: RepositorioCartoes, transacoes: RepositorioTransacoes, consentimentos, relogio: Relogio
    ) -> None:
        self._repo = repositorio
        self._transacoes = transacoes
        self._consentimentos = consentimentos
        self._relogio = relogio

    def listar(self, usuario_id: UUID) -> list[Cartao]:
        return sorted(self._repo.do_usuario(usuario_id), key=lambda c: (c.criado_em, str(c.id)))

    def contas_de_cartao(self, usuario_id: UUID) -> list[ContaDeCartao]:
        """As contas de cartão que aparecem nos lançamentos e ainda não têm fechamento e vencimento informados."""
        hoje = self._relogio.agora().astimezone().date()
        meses = [
            f"{(hoje.year * 12 + hoje.month - 1 - k) // 12:04d}-{(hoje.year * 12 + hoje.month - 1 - k) % 12 + 1:02d}"
            for k in range(MESES_PARA_ACHAR_CARTOES)
        ]
        ja = {c.conta_id for c in self._repo.do_usuario(usuario_id)}
        contagem = Counter(
            t.conta_id
            for t in self._transacoes.dos_meses(usuario_id, meses)
            if t.forma_pagamento == FormaPagamento.CARTAO_CREDITO
        )
        return [ContaDeCartao(conta, n) for conta, n in sorted(contagem.items()) if conta not in ja]

    def criar(self, usuario_id: UUID, apelido: str, conta_id: str, dia_fechamento: int, dia_vencimento: int) -> Cartao:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        if dia_fechamento == dia_vencimento:
            raise RespostaInvalida("O dia de fechar e o de vencer são datas diferentes.")
        if any(c.conta_id == conta_id for c in self._repo.do_usuario(usuario_id)):
            raise CartaoJaCadastrado()
        cartao = Cartao(
            uuid4(), usuario_id, apelido, conta_id, dia_fechamento, dia_vencimento, self._relogio.agora()
        )
        self._repo.salvar(cartao)
        return cartao

    def remover(self, usuario_id: UUID, cartao_id: UUID) -> None:
        if self._repo.por_id(usuario_id, cartao_id) is None:
            raise CartaoNaoEncontrado()
        self._repo.remover(usuario_id, cartao_id)
