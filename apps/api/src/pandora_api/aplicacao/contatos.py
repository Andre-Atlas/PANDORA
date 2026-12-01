"""Contato de confiança (RF16). Dois consentimentos: de quem convida (registrado e revogável) e de quem
aceita (o próprio aceite, que pode ser desfeito a qualquer hora)."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import timedelta
from threading import Lock
from uuid import UUID, uuid4

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    AvisoNaoEncontrado,
    ConsentimentoNecessario,
    ConviteInvalido,
    JaEContato,
    LimiteDeContatos,
    RespostaInvalida,
    VinculoNaoEncontrado,
)
from pandora_api.dominio.vinculo import (
    DIAS_DO_CONVITE,
    INTERVALO_ENTRE_AVISOS,
    MAXIMO_DE_CONTATOS,
    Aviso,
    SituacaoVinculo,
    TipoAviso,
    Vinculo,
    escolher_avisos,
    hash_do_codigo,
    limpar_nome,
    novo_codigo,
)
from pandora_api.portas.repositorios import RepositorioAvisos, RepositorioVinculos
from pandora_api.portas.servicos import Relogio

AVISOS_NA_LISTA = 50

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoDoAviso:
    novos: int = 0
    recentes: int = 0
    """Contatos que já tinham este aviso há menos de uma hora: não recebem outro."""

    @property
    def total(self) -> int:
        return self.novos + self.recentes


class Contatos:
    def __init__(
        self,
        vinculos: RepositorioVinculos,
        avisos: RepositorioAvisos,
        consentimentos: Consentimentos,
        relogio: Relogio,
    ) -> None:
        self._vinculos = vinculos
        self._avisos = avisos
        self._consentimentos = consentimentos
        self._relogio = relogio
        # Uma instância da API: a trava impede dois aceites do mesmo código e avisos em dobro.
        self._trava = Lock()

    # --- Quem convida -------------------------------------------------------

    def convidar(
        self, titular_id: UUID, nome_do_titular: str, nome_do_contato: str, avisos: Iterable[TipoAviso]
    ) -> tuple[Vinculo, str]:
        """Devolve o vínculo e o código, que só aparece agora."""
        self._consentimentos.exigir(titular_id, Finalidade.CONTATO_DE_CONFIANCA)
        titular = limpar_nome(nome_do_titular, "Seu nome")
        contato = limpar_nome(nome_do_contato, "Nome do contato")
        escolhidos = escolher_avisos(avisos)
        agora = self._relogio.agora()
        codigo = novo_codigo()
        with self._trava:
            if sum(v.ocupa_vaga(agora) for v in self._vinculos.do_titular(titular_id)) >= MAXIMO_DE_CONTATOS:
                raise LimiteDeContatos()
            vinculo = Vinculo(
                uuid4(),
                titular_id,
                titular,
                contato,
                escolhidos,
                hash_do_codigo(codigo),
                agora,
                agora + timedelta(days=DIAS_DO_CONVITE),
            )
            self._vinculos.salvar(vinculo)
        return vinculo, codigo

    def meus_contatos(self, titular_id: UUID) -> list[Vinculo]:
        return sorted(self._vinculos.do_titular(titular_id), key=lambda v: (v.criado_em, str(v.id)))

    def avisos_enviados(self, vinculo: Vinculo) -> list[Aviso]:
        return self._mais_novos(self._avisos.do_vinculo(vinculo.id))

    def alterar_avisos(self, titular_id: UUID, vinculo_id: UUID, avisos: Iterable[TipoAviso]) -> Vinculo:
        escolhidos = escolher_avisos(avisos)
        with self._trava:
            vinculo = self._vinculos.por_id(vinculo_id)
            if vinculo is None or vinculo.titular_id != titular_id:
                raise VinculoNaoEncontrado()
            vinculo = replace(vinculo, avisos=escolhidos)
            self._vinculos.salvar(vinculo)
        return vinculo

    def consentido(self, titular_id: UUID) -> bool:
        try:
            self._consentimentos.exigir(titular_id, Finalidade.CONTATO_DE_CONFIANCA)
        except ConsentimentoNecessario:
            return False
        return True

    # --- Quem é convidado ---------------------------------------------------

    def ver_convite(self, usuario_id: UUID, codigo: str) -> Vinculo:
        """O que a pessoa está prestes a aceitar. Código errado, vencido ou usado dá a mesma resposta."""
        vinculo = self._vinculos.por_codigo(hash_do_codigo(codigo))
        if vinculo is None or vinculo.situacao(self._relogio.agora()) != SituacaoVinculo.PENDENTE:
            raise ConviteInvalido()
        if vinculo.titular_id == usuario_id:
            raise RespostaInvalida("Este convite é seu: envie o código para a outra pessoa.")
        # Quem revogou o consentimento também cancelou os convites que estavam em aberto.
        if not self.consentido(vinculo.titular_id):
            raise ConviteInvalido()
        return vinculo

    def aceitar(self, usuario_id: UUID, codigo: str) -> Vinculo:
        with self._trava:
            vinculo = self.ver_convite(usuario_id, codigo)
            if any(
                v.contato_id == usuario_id and v.titular_id == vinculo.titular_id
                for v in self._vinculos.do_contato(usuario_id)
            ):
                raise JaEContato()
            vinculo = vinculo.aceitar(usuario_id, self._relogio.agora())
            self._vinculos.salvar(vinculo)
        return vinculo

    def sou_contato_de(self, usuario_id: UUID) -> list[Vinculo]:
        return sorted(self._vinculos.do_contato(usuario_id), key=lambda v: (v.criado_em, str(v.id)))

    def encerrar(self, usuario_id: UUID, vinculo_id: UUID) -> None:
        """Qualquer um dos dois encerra, e os avisos daquele vínculo são apagados."""
        with self._trava:
            vinculo = self._vinculos.por_id(vinculo_id)
            if vinculo is None or usuario_id not in (vinculo.titular_id, vinculo.contato_id):
                raise VinculoNaoEncontrado()
            self._avisos.remover_do_vinculo(vinculo.id)
            if vinculo.titular_id == usuario_id:
                self._vinculos.remover(vinculo.id)
            else:
                self._vinculos.salvar(vinculo.sair(self._relogio.agora()))

    # --- Avisos -------------------------------------------------------------

    def avisar(self, titular_id: UUID, tipo: TipoAviso) -> ResultadoDoAviso:
        """Avisa quem foi escolhido para este tipo. Sem consentimento ativo, não avisa ninguém."""
        if not self.consentido(titular_id):
            return ResultadoDoAviso()
        agora = self._relogio.agora()
        novos = recentes = 0
        with self._trava:
            for vinculo in self._vinculos.do_titular(titular_id):
                if vinculo.situacao(agora) != SituacaoVinculo.ATIVO or not vinculo.recebe(tipo):
                    continue
                if any(
                    a.tipo == tipo and a.criado_em > agora - INTERVALO_ENTRE_AVISOS
                    for a in self._avisos.do_vinculo(vinculo.id)
                ):
                    recentes += 1
                    continue
                self._avisos.salvar(
                    Aviso(uuid4(), vinculo.id, titular_id, vinculo.contato_id, tipo, vinculo.nome_do_titular, agora)
                )
                novos += 1
        return ResultadoDoAviso(novos, recentes)

    def avisar_sem_falhar(self, titular_id: UUID, tipo: TipoAviso) -> int:
        """Para avisos que acompanham outra ação (trava, conferência): ela não pode falhar por causa deles."""
        try:
            return self.avisar(titular_id, tipo).total
        except Exception:
            _log.exception("aviso ao contato de confiança não foi registrado")
            return 0

    def pedir_ajuda(self, titular_id: UUID) -> ResultadoDoAviso:
        self._consentimentos.exigir(titular_id, Finalidade.CONTATO_DE_CONFIANCA)
        return self.avisar(titular_id, TipoAviso.PEDIDO)

    def avisos_recebidos(self, usuario_id: UUID) -> list[Aviso]:
        return self._mais_novos(self._avisos.recebidos(usuario_id))[:AVISOS_NA_LISTA]

    def marcar_lido(self, usuario_id: UUID, aviso_id: UUID) -> Aviso:
        aviso = self._avisos.por_id(usuario_id, aviso_id)
        if aviso is None:
            raise AvisoNaoEncontrado()
        aviso = aviso.ler(self._relogio.agora())
        self._avisos.salvar(aviso)
        return aviso

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        """Exclusão total (RNF01): sai de onde é contato; o resto os repositórios apagam."""
        with self._trava:
            for vinculo in self._vinculos.do_contato(usuario_id):
                self._vinculos.salvar(vinculo.sair(self._relogio.agora()))

    @staticmethod
    def _mais_novos(avisos: list[Aviso]) -> list[Aviso]:
        return sorted(avisos, key=lambda a: (a.criado_em, str(a.id)), reverse=True)
