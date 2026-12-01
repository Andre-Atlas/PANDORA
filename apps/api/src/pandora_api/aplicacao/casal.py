"""Painel do Casal (RF16). Opt-in das duas pessoas: quem convida autoriza antes de gerar o código, quem aceita
autoriza antes de aceitar, e qualquer uma sai quando quiser."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import timedelta
from threading import Lock
from uuid import UUID, uuid4

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.aplicacao.pessoa import Metas
from pandora_api.dominio.casal import (
    MAXIMO_DE_METAS,
    Casal,
    MetaDoCasal,
    SaldoDoCasal,
    SituacaoDoPainel,
    somar_saldos,
)
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    ConviteInvalido,
    DadosInsuficientes,
    JaHaPainel,
    PainelNaoEncontrado,
    RespostaInvalida,
)
from pandora_api.dominio.meta import Meta
from pandora_api.dominio.vinculo import DIAS_DO_CONVITE, hash_do_codigo, limpar_nome, novo_codigo
from pandora_api.portas.repositorios import RepositorioCasais
from pandora_api.portas.servicos import Relogio


@dataclass(frozen=True)
class Painel:
    situacao: SituacaoDoPainel
    consentido: bool
    casal: Casal | None = None
    minhas_metas: tuple[Meta, ...] = ()
    metas: tuple[MetaDoCasal, ...] = ()
    saldo: SaldoDoCasal | None = None
    sem_saldo: tuple[UUID, ...] = ()
    """Quem ainda não tem saldo informado ou extrato suficiente: com uma pessoa faltando, não há soma."""


class PainelDoCasal:
    def __init__(
        self,
        repositorio: RepositorioCasais,
        metas: Metas,
        diagnostico: Diagnostico,
        consentimentos: Consentimentos,
        relogio: Relogio,
    ) -> None:
        self._repo = repositorio
        self._metas = metas
        self._diagnostico = diagnostico
        self._consentimentos = consentimentos
        self._relogio = relogio
        # Uma instância da API: a trava impede dois aceites do mesmo código.
        self._trava = Lock()

    def painel(self, usuario_id: UUID) -> Painel:
        consentido = self._consentimentos.ativo(usuario_id, Finalidade.PAINEL_DO_CASAL)
        casal = self._atual(usuario_id)
        if casal is None:
            return Painel(SituacaoDoPainel.SEM_PAINEL, consentido)
        if not casal.aceito:
            return Painel(SituacaoDoPainel.CONVITE_ENVIADO, consentido, casal)
        minhas = tuple(self._metas.listar(usuario_id))
        if not all(self._consentimentos.ativo(p, Finalidade.PAINEL_DO_CASAL) for p in casal.pessoas()):
            return Painel(SituacaoDoPainel.PAUSADO, consentido, casal, minhas)
        # Quem retirou a autorização de ler os extratos não tem nada processado para a outra pessoa.
        leem = [p for p in casal.pessoas() if self._consentimentos.ativo(p, Finalidade.DIAGNOSTICO_FINANCEIRO)]
        metas = tuple(
            MetaDoCasal(pessoa, meta)
            for pessoa in leem
            for meta in self._metas.listar(pessoa)
            if meta.id in casal.metas
        )
        calendarios, sem_saldo = [], []
        for pessoa in casal.pessoas():
            calendario = self._calendario(pessoa) if pessoa in leem else None
            if calendario is None:
                sem_saldo.append(pessoa)
            else:
                calendarios.append(calendario)
        saldo = None if sem_saldo else somar_saldos(calendarios, self._diagnostico.hoje())
        return Painel(SituacaoDoPainel.ATIVO, consentido, casal, minhas, metas, saldo, tuple(sem_saldo))

    def convidar(self, usuario_id: UUID, seu_nome: str, nome_da_outra: str) -> tuple[Casal, str]:
        """Devolve o painel pendente e o código, que só aparece agora. Um convite novo troca o anterior."""
        self._consentimentos.exigir(usuario_id, Finalidade.PAINEL_DO_CASAL)
        meu = limpar_nome(seu_nome, "Seu nome")
        outro = limpar_nome(nome_da_outra, "Nome da outra pessoa")
        agora = self._relogio.agora()
        codigo = novo_codigo()
        with self._trava:
            self._sem_painel_aceito(usuario_id)
            self._descartar_pendentes(usuario_id)
            casal = Casal(
                uuid4(),
                usuario_id,
                meu,
                outro,
                hash_do_codigo(codigo),
                agora,
                agora + timedelta(days=DIAS_DO_CONVITE),
            )
            self._repo.salvar(casal)
        return casal, codigo

    def ver_convite(self, usuario_id: UUID, codigo: str) -> Casal:
        """Código errado, vencido ou usado dá a mesma resposta."""
        casal = self._repo.por_codigo(hash_do_codigo(codigo))
        if casal is None or not casal.pendente(self._relogio.agora()):
            raise ConviteInvalido()
        if casal.convidante_id == usuario_id:
            raise RespostaInvalida("Este convite é seu: envie o código para a outra pessoa.")
        if not self._consentimentos.ativo(casal.convidante_id, Finalidade.PAINEL_DO_CASAL):
            raise ConviteInvalido()
        return casal

    def aceitar(self, usuario_id: UUID, codigo: str) -> None:
        self._consentimentos.exigir(usuario_id, Finalidade.PAINEL_DO_CASAL)
        with self._trava:
            casal = self.ver_convite(usuario_id, codigo)
            self._sem_painel_aceito(usuario_id)
            self._descartar_pendentes(usuario_id)
            self._repo.salvar(casal.aceitar(usuario_id, self._relogio.agora()))

    def mostrar_metas(self, usuario_id: UUID, escolhidas: Iterable[UUID]) -> None:
        """Substitui só as metas desta pessoa; as da outra ficam como ela deixou."""
        self._consentimentos.exigir(usuario_id, Finalidade.PAINEL_DO_CASAL)
        pedidas = tuple(dict.fromkeys(escolhidas))
        minhas = {m.id for m in self._metas.listar(usuario_id)}
        if not set(pedidas) <= minhas:
            raise RespostaInvalida("Escolha entre as suas metas. Atualize a tela.")
        if len(pedidas) > MAXIMO_DE_METAS:
            raise RespostaInvalida(f"Dá para mostrar até {MAXIMO_DE_METAS} metas.")
        with self._trava:
            casal = self._atual(usuario_id)
            if casal is None or not casal.aceito:
                raise PainelNaoEncontrado()
            outra = casal.outra_pessoa(usuario_id)
            dela = {m.id for m in self._metas.listar(outra)}
            mantidas = tuple(i for i in casal.metas if i in dela)
            self._repo.salvar(replace(casal, metas=mantidas + pedidas))

    def sair(self, usuario_id: UUID) -> None:
        """Qualquer uma das duas pessoas encerra: o painel some para as duas."""
        with self._trava:
            casais = self._repo.da_pessoa(usuario_id)
            if not casais:
                raise PainelNaoEncontrado()
            for casal in casais:
                self._repo.remover(casal.id)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        """Exclusão total (RNF01)."""
        with self._trava:
            for casal in self._repo.da_pessoa(usuario_id):
                self._repo.remover(casal.id)

    def _atual(self, usuario_id: UUID) -> Casal | None:
        agora = self._relogio.agora()
        casais = self._repo.da_pessoa(usuario_id)
        return next((c for c in casais if c.aceito), None) or next((c for c in casais if c.pendente(agora)), None)

    def _sem_painel_aceito(self, usuario_id: UUID) -> None:
        if any(c.aceito for c in self._repo.da_pessoa(usuario_id)):
            raise JaHaPainel()

    def _descartar_pendentes(self, usuario_id: UUID) -> None:
        for casal in self._repo.da_pessoa(usuario_id):
            if not casal.aceito:
                self._repo.remover(casal.id)

    def _calendario(self, usuario_id: UUID):
        """A previsão da própria pessoa, com o saldo que ela guardou no perfil."""
        try:
            return self._diagnostico.calendario(usuario_id, None, None).calendario
        except DadosInsuficientes:
            return None
