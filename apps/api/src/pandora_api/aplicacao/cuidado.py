"""Cuidar do dinheiro de uma pessoa idosa (RF16, ficha da Patrícia).

Duas partes: o acesso delegado só de leitura (a titular convida e escolhe o que mostrar, a cuidadora aceita, as
duas desfazem quando quiserem) e os custos do cuidado que quem paga marca no próprio extrato.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from threading import Lock
from uuid import UUID, uuid4

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.cuidado import (
    MAXIMO_DE_CUIDADORAS,
    AlertaDePix,
    CustosDoCuidado,
    Delegacao,
    DescontoRecorrente,
    Item,
    RelatorioDeCustos,
    SituacaoDoAcesso,
    alertas_de_pix,
    descontos_recorrentes,
    escolher_itens,
    limpar_dica,
    montar_relatorio,
    somar_custos,
)
from pandora_api.dominio.erros import ConviteInvalido, DelegacaoNaoEncontrada, RespostaInvalida, TransacaoNaoEncontrada
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Transacao
from pandora_api.dominio.vinculo import DIAS_DO_CONVITE, hash_do_codigo, limpar_nome, novo_codigo
from pandora_api.portas.repositorios import RepositorioCustosDoCuidado, RepositorioDelegacoes, RepositorioTransacoes
from pandora_api.portas.servicos import Relogio


@dataclass(frozen=True)
class MeusAcessos:
    consentido: bool
    como_titular: tuple[Delegacao, ...]
    """Convites pendentes e acessos aceitos que a pessoa deu."""
    como_cuidadora: tuple[Delegacao, ...]


@dataclass(frozen=True)
class PainelDoCuidado:
    situacao: SituacaoDoAcesso
    delegacao: Delegacao
    mes: str | None = None
    renda_centavos: int | None = None
    gastos_centavos: int | None = None
    essencial_centavos: int | None = None
    descontos: tuple[DescontoRecorrente, ...] = ()
    alertas: tuple[AlertaDePix, ...] = ()
    sem_dados: bool = False


DIAS_PARA_MARCAR = 92
"""Os lançamentos que aparecem para marcar: cerca de três meses."""


class AcessoDaCuidadora:
    def __init__(
        self,
        repositorio: RepositorioDelegacoes,
        diagnostico: Diagnostico,
        consentimentos: Consentimentos,
        relogio: Relogio,
    ) -> None:
        self._repo = repositorio
        self._diagnostico = diagnostico
        self._consentimentos = consentimentos
        self._relogio = relogio
        # Uma instância da API: a trava impede dois aceites do mesmo código.
        self._trava = Lock()

    def meus(self, usuario_id: UUID) -> MeusAcessos:
        agora = self._relogio.agora()
        dadas = tuple(d for d in self._repo.da_titular(usuario_id) if d.aceito or d.pendente(agora))
        return MeusAcessos(
            self._consentimentos.ativo(usuario_id, Finalidade.CUIDADO_DELEGADO),
            dadas,
            tuple(self._repo.da_cuidadora(usuario_id)),
        )

    def convidar(
        self, titular_id: UUID, seu_nome: str, nome_da_cuidadora: str, itens: list[Item]
    ) -> tuple[Delegacao, str]:
        """Devolve o convite e o código, que só aparece agora."""
        self._consentimentos.exigir(titular_id, Finalidade.CUIDADO_DELEGADO)
        titular = limpar_nome(seu_nome, "Seu nome")
        cuidadora = limpar_nome(nome_da_cuidadora, "Nome da cuidadora")
        escolhidos = escolher_itens(itens)
        agora = self._relogio.agora()
        codigo = novo_codigo()
        with self._trava:
            for d in self._repo.da_titular(titular_id):
                if not d.aceito:
                    self._repo.remover(d.id)
            if len(self._repo.da_titular(titular_id)) >= MAXIMO_DE_CUIDADORAS:
                raise RespostaInvalida(f"Dá para ter até {MAXIMO_DE_CUIDADORAS} cuidadoras. Encerre um acesso antes.")
            delegacao = Delegacao(
                uuid4(),
                titular_id,
                titular,
                cuidadora,
                escolhidos,
                hash_do_codigo(codigo),
                agora,
                agora + timedelta(days=DIAS_DO_CONVITE),
            )
            self._repo.salvar(delegacao)
        return delegacao, codigo

    def ver_convite(self, usuario_id: UUID, codigo: str) -> Delegacao:
        """Código errado, vencido ou usado dá a mesma resposta."""
        d = self._repo.por_codigo(hash_do_codigo(codigo))
        if d is None or not d.pendente(self._relogio.agora()):
            raise ConviteInvalido()
        if d.titular_id == usuario_id:
            raise RespostaInvalida("Este convite é seu: envie o código para a cuidadora.")
        if not self._consentimentos.ativo(d.titular_id, Finalidade.CUIDADO_DELEGADO):
            raise ConviteInvalido()
        return d

    def aceitar(self, cuidadora_id: UUID, codigo: str) -> Delegacao:
        self._consentimentos.exigir(cuidadora_id, Finalidade.CUIDADO_DELEGADO)
        with self._trava:
            d = self.ver_convite(cuidadora_id, codigo)
            aceita = d.aceitar(cuidadora_id, self._relogio.agora())
            self._repo.salvar(aceita)
        return aceita

    def mudar_itens(self, titular_id: UUID, delegacao_id: UUID, itens: list[Item]) -> Delegacao:
        d = self._da_titular(titular_id, delegacao_id)
        mudada = replace(d, itens=escolher_itens(itens))
        self._repo.salvar(mudada)
        return mudada

    def combinar_palavra(self, titular_id: UUID, combinada: bool, dica: str | None) -> None:
        """A família combinou uma palavra contra pedidos de dinheiro. Vale para todos os acessos da titular."""
        self._consentimentos.exigir(titular_id, Finalidade.CUIDADO_DELEGADO)
        dica_limpa = limpar_dica(dica) if combinada else None
        delegacoes = self._repo.da_titular(titular_id)
        if not delegacoes:
            raise DelegacaoNaoEncontrada()
        for d in delegacoes:
            self._repo.salvar(replace(d, palavra_combinada=combinada, dica=dica_limpa))

    def palavra_da_familia(self, usuario_id: UUID) -> Delegacao | None:
        """O acesso que registra a palavra combinada, se houver. É da família: vale para a titular e a cuidadora."""
        delegacoes = (*self._repo.da_titular(usuario_id), *self._repo.da_cuidadora(usuario_id))
        return next((d for d in delegacoes if d.aceito and d.palavra_combinada), None)

    def painel(self, cuidadora_id: UUID, delegacao_id: UUID) -> PainelDoCuidado:
        d = self._repo.por_id(delegacao_id)
        if d is None or d.cuidadora_id != cuidadora_id:
            raise DelegacaoNaoEncontrada()
        consentimentos = (
            self._consentimentos.ativo(d.titular_id, Finalidade.CUIDADO_DELEGADO),
            self._consentimentos.ativo(cuidadora_id, Finalidade.CUIDADO_DELEGADO),
            self._consentimentos.ativo(d.titular_id, Finalidade.DIAGNOSTICO_FINANCEIRO),
        )
        if not all(consentimentos):
            return PainelDoCuidado(SituacaoDoAcesso.PAUSADO, d)
        historico = self._diagnostico.historico(d.titular_id)
        if not historico:
            return PainelDoCuidado(SituacaoDoAcesso.ATIVO, d, sem_dados=True)
        hoje = self._diagnostico.hoje()
        mes = self._ultimo_mes_fechado(historico, hoje)
        raio = montar_raio_x(mes, historico) if mes else None
        return PainelDoCuidado(
            SituacaoDoAcesso.ATIVO,
            d,
            mes,
            raio.renda_centavos if raio and d.mostra(Item.RENDA) else None,
            sum(g.total_centavos for g in raio.gastos) if raio and d.mostra(Item.GASTOS) else None,
            sum(g.essencial_centavos for g in raio.gastos) if raio and d.mostra(Item.GASTOS) else None,
            descontos_recorrentes(historico) if d.mostra(Item.DESCONTOS) else (),
            alertas_de_pix(historico, hoje) if d.mostra(Item.PIX) else (),
        )

    def sair(self, usuario_id: UUID, delegacao_id: UUID) -> None:
        """A titular ou a cuidadora encerra: o acesso some para as duas."""
        d = self._repo.por_id(delegacao_id)
        if d is None or usuario_id not in d.pessoas():
            raise DelegacaoNaoEncontrada()
        self._repo.remover(d.id)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        """Exclusão total (RNF01)."""
        self._repo.apagar_do_usuario(usuario_id)

    def _da_titular(self, titular_id: UUID, delegacao_id: UUID) -> Delegacao:
        d = self._repo.por_id(delegacao_id)
        if d is None or d.titular_id != titular_id:
            raise DelegacaoNaoEncontrada()
        return d

    @staticmethod
    def _ultimo_mes_fechado(historico: list[Transacao], hoje: date) -> str | None:
        atual = f"{hoje:%Y-%m}"
        meses = sorted({t.mes for t in historico if t.mes < atual})
        return meses[-1] if meses else None


@dataclass(frozen=True)
class LancamentoDoCuidado:
    transacao: Transacao
    do_cuidado: bool


class CustosDoCuidadoDaPessoa:
    """Os lançamentos que quem paga marca como custo do cuidado, para dividir com a família."""

    def __init__(
        self,
        repositorio: RepositorioCustosDoCuidado,
        transacoes: RepositorioTransacoes,
        diagnostico: Diagnostico,
        consentimentos: Consentimentos,
    ) -> None:
        self._repo = repositorio
        self._transacoes = transacoes
        self._diagnostico = diagnostico
        self._consentimentos = consentimentos

    def lancamentos(self, usuario_id: UUID) -> list[LancamentoDoCuidado]:
        """As saídas recentes, da mais nova para a mais antiga, com a marca de cada uma."""
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        marcadas = self._repo.marcadas(usuario_id)
        desde = self._diagnostico.hoje() - timedelta(days=DIAS_PARA_MARCAR)
        saidas = [
            t
            for t in self._diagnostico.historico(usuario_id)
            if t.valor_centavos < 0 and t.data_hora.astimezone(FUSO_DA_PESSOA).date() >= desde
        ]
        saidas.sort(key=lambda t: t.data_hora, reverse=True)
        return [LancamentoDoCuidado(t, t.id in marcadas) for t in saidas]

    def marcar(self, usuario_id: UUID, transacao_id: UUID, do_cuidado: bool) -> None:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        t = self._transacoes.por_id(usuario_id, transacao_id)
        if t is None:
            raise TransacaoNaoEncontrada()
        if do_cuidado and t.valor_centavos >= 0:
            raise RespostaInvalida("Só dá para marcar uma saída de dinheiro.")
        if do_cuidado:
            self._repo.marcar(usuario_id, transacao_id)
        else:
            self._repo.desmarcar(usuario_id, transacao_id)

    def custos(self, usuario_id: UUID) -> CustosDoCuidado:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        marcadas = self._transacoes.por_ids(usuario_id, sorted(self._repo.marcadas(usuario_id)))
        return somar_custos(marcadas, self._diagnostico.hoje())

    def relatorio(self, usuario_id: UUID, pessoas: int, cuidado_de: str | None) -> RelatorioDeCustos:
        nome = limpar_nome(cuidado_de, "Nome de quem recebe o cuidado") if cuidado_de else None
        return montar_relatorio(self.custos(usuario_id), pessoas, nome)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self._repo.apagar_do_usuario(usuario_id)
