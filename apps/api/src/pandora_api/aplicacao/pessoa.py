"""O que a pessoa decide sobre si: perfil, metas, travas, reserva e perfil de investidor."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import time, timedelta
from threading import Lock
from uuid import UUID, uuid4

from pandora_api.aplicacao.contatos import Contatos
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.aplicacao.dividas import Dividas
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    AindaEsperando,
    CompraEmEsperaNaoEncontrada,
    CompraJaDecidida,
    DadosInsuficientes,
    MetaNaoEncontrada,
    RespostaInvalida,
    SuitabilityNaoRespondida,
    TaxasIndisponiveis,
    TravaAindaAtiva,
    TravaJaExiste,
    TravaNaoEncontrada,
)
from pandora_api.dominio.espera import (
    CompraEmEspera,
    Decisao,
    ImpactoDoCredito,
    SobraDoMes,
    TipoDeEspera,
    impacto_do_credito,
)
from pandora_api.dominio.med import PRAZO_DO_MED_DIAS, PixParaContestar, pix_para_contestar
from pandora_api.dominio.meta import Meta
from pandora_api.dominio.perfil import Perfil
from pandora_api.dominio.reserva import (
    SERIE_CDI,
    SERIE_IPCA,
    SERIE_SELIC,
    Degrau,
    SimulacaoDeReserva,
    degraus,
    dias_protegidos,
    simular_reserva,
)
from pandora_api.dominio.suitability import ResultadoSuitability, avaliar
from pandora_api.dominio.transacao import FUSO_DA_PESSOA
from pandora_api.dominio.travas import HORAS_DE_RESFRIAMENTO, SituacaoTrava, TipoTrava, Trava
from pandora_api.dominio.vinculo import TipoAviso
from pandora_api.portas.motores import TaxasBCB
from pandora_api.portas.repositorios import (
    RepositorioEsperas,
    RepositorioMetas,
    RepositorioPerfis,
    RepositorioSuitability,
    RepositorioTransacoes,
    RepositorioTravas,
)
from pandora_api.portas.servicos import Relogio


class Perfis:
    def __init__(self, repositorio: RepositorioPerfis, consentimentos, relogio: Relogio) -> None:
        self._repo = repositorio
        self._consentimentos = consentimentos
        self._relogio = relogio

    def obter(self, usuario_id: UUID) -> Perfil | None:
        return self._repo.do_usuario(usuario_id)

    def atualizar(self, usuario_id: UUID, mudancas: Mapping[str, object]) -> Perfil:
        """Só mexe no que veio; mandar `null` apaga o campo."""
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        agora = self._relogio.agora()
        atual = self._repo.do_usuario(usuario_id) or Perfil(usuario_id, agora)
        novo = replace(atual, atualizado_em=agora, **mudancas)
        self._repo.salvar(novo)
        return novo


class Metas:
    def __init__(self, repositorio: RepositorioMetas, consentimentos, relogio: Relogio) -> None:
        self._repo = repositorio
        self._consentimentos = consentimentos
        self._relogio = relogio

    def listar(self, usuario_id: UUID) -> list[Meta]:
        return sorted(self._repo.do_usuario(usuario_id), key=lambda m: (m.criada_em, str(m.id)))

    def criar(self, usuario_id: UUID, dados: Mapping[str, object]) -> Meta:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        meta = Meta(id=uuid4(), usuario_id=usuario_id, criada_em=self._relogio.agora(), **dados)
        self._repo.salvar(meta)
        return meta

    def alterar(self, usuario_id: UUID, meta_id: UUID, mudancas: Mapping[str, object]) -> Meta:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        nova = replace(self._da_pessoa(usuario_id, meta_id), **mudancas)
        self._repo.salvar(nova)
        return nova

    def remover(self, usuario_id: UUID, meta_id: UUID) -> None:
        self._repo.remover(usuario_id, self._da_pessoa(usuario_id, meta_id).id)

    def _da_pessoa(self, usuario_id: UUID, meta_id: UUID) -> Meta:
        meta = self._repo.por_id(usuario_id, meta_id)
        if meta is None:
            raise MetaNaoEncontrada()
        return meta


class Esperas:
    """A Regra das 48 Horas (RF11). O que sobra no mês vem do orçamento, das dívidas e das metas."""

    def __init__(
        self,
        repositorio: RepositorioEsperas,
        diagnostico: Diagnostico,
        dividas: Dividas,
        metas: Metas,
        consentimentos,
        relogio: Relogio,
    ) -> None:
        self._repo = repositorio
        self._diagnostico = diagnostico
        self._dividas = dividas
        self._metas = metas
        self._consentimentos = consentimentos
        self._relogio = relogio
        self._trava = Lock()

    def listar(self, usuario_id: UUID) -> list[CompraEmEspera]:
        """Sem decisão primeiro, da mais antiga para a mais nova; depois as decididas, da mais recente."""
        todas = sorted(self._repo.do_usuario(usuario_id), key=lambda c: (c.criada_em, str(c.id)))
        decididas = [c for c in todas if c.decisao]
        return [c for c in todas if not c.decisao] + sorted(decididas, key=lambda c: c.decidida_em, reverse=True)

    def anotar(
        self,
        usuario_id: UUID,
        descricao: str,
        valor_centavos: int,
        tipo: TipoDeEspera = TipoDeEspera.COMPRA,
        parcela_centavos: int | None = None,
        meses: int | None = None,
        quita: tuple[UUID, ...] = (),
    ) -> CompraEmEspera:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        if quita:
            saldos = {a.divida.id: a.divida.saldo_centavos for a in self._dividas.mapa(usuario_id)}
            if not set(quita) <= saldos.keys():
                raise RespostaInvalida("Uma das dívidas marcadas não está mais no seu mapa. Atualize a tela.")
            if sum(saldos[i] for i in set(quita)) > valor_centavos:
                raise RespostaInvalida("O dinheiro desse crédito não cobre as dívidas que você marcou.")
        compra = CompraEmEspera(
            uuid4(),
            usuario_id,
            descricao,
            valor_centavos,
            self._relogio.agora(),
            tipo=tipo,
            parcela_centavos=parcela_centavos,
            meses=meses,
            quita=tuple(dict.fromkeys(quita)),
        )
        self._repo.salvar(compra)
        return compra

    def decidir(self, usuario_id: UUID, compra_id: UUID, decisao: Decisao) -> CompraEmEspera:
        """Desistir vale a qualquer hora; marcar como comprada, só depois da espera."""
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        with self._trava:
            compra = self._da_pessoa(usuario_id, compra_id)
            if compra.decisao:
                raise CompraJaDecidida()
            agora = self._relogio.agora()
            if decisao == Decisao.COMPROU and agora < compra.libera_em:
                raise AindaEsperando()
            nova = replace(compra, decisao=decisao, decidida_em=agora)
            self._repo.salvar(nova)
            return nova

    def remover(self, usuario_id: UUID, compra_id: UUID) -> None:
        self._repo.remover(usuario_id, self._da_pessoa(usuario_id, compra_id).id)

    def impactos(
        self, usuario_id: UUID, itens: list[CompraEmEspera], sobra: SobraDoMes | None
    ) -> dict[UUID, ImpactoDoCredito]:
        """O efeito de cada oferta de crédito sem decisão sobre a dívida e o mês de hoje."""
        ofertas = [c for c in itens if c.tipo == TipoDeEspera.CREDITO and c.decisao is None]
        if not ofertas:
            return {}
        dividas = [a.divida for a in self._dividas.mapa(usuario_id) if a.divida.saldo_centavos]
        return {c.id: impacto_do_credito(c, dividas, sobra) for c in ofertas}

    def sobra_do_mes(self, usuario_id: UUID) -> SobraDoMes | None:
        """Renda menos essenciais, parcelas das dívidas e o que as metas com prazo pedem por mês."""
        orcamento = self._diagnostico.orcamento(usuario_id)
        if orcamento is None:
            return None
        parcelas = sum(
            a.divida.parcela_mensal_centavos or 0 for a in self._dividas.mapa(usuario_id) if a.divida.saldo_centavos
        )
        hoje = self._diagnostico.hoje()
        metas = sum(m.aporte_mensal_necessario(hoje) or 0 for m in self._metas.listar(usuario_id))
        return SobraDoMes(orcamento.folga_centavos, parcelas, metas)

    def _da_pessoa(self, usuario_id: UUID, compra_id: UUID) -> CompraEmEspera:
        compra = self._repo.por_id(usuario_id, compra_id)
        if compra is None:
            raise CompraEmEsperaNaoEncontrada()
        return compra


class Travas:
    """Não exige consentimento: proteger-se não depende de compartilhar dados."""

    def __init__(self, repositorio: RepositorioTravas, relogio: Relogio, contatos: Contatos) -> None:
        self._repo = repositorio
        self._relogio = relogio
        self._contatos = contatos
        self._trava = Lock()

    def listar(self, usuario_id: UUID) -> list[Trava]:
        return sorted(self._repo.do_usuario(usuario_id), key=lambda t: (t.criada_em, str(t.id)))

    def ligar(
        self,
        usuario_id: UUID,
        tipo: TipoTrava,
        resfriamento_horas: int,
        inicio: time | None = None,
        fim: time | None = None,
        dia_da_semana: int | None = None,
    ) -> Trava:
        """Uma trava por tipo. Uma já desligada é substituída; uma valendo não pode ser trocada por fora."""
        if resfriamento_horas not in HORAS_DE_RESFRIAMENTO:
            raise RespostaInvalida("A espera para desligar é de 24 ou 48 horas.")
        if tipo == TipoTrava.PAUSA_NOTURNA:
            inicio, fim, dia_da_semana = inicio or time(23), fim or time(3), None
            if inicio == fim:
                raise RespostaInvalida("O começo e o fim da pausa precisam ser diferentes.")
        elif tipo == TipoTrava.AVISO_POS_RENDA:
            if dia_da_semana is None or not 0 <= dia_da_semana <= 6:
                raise RespostaInvalida("Escolha o dia da semana em que o dinheiro costuma entrar.")
            inicio = fim = None
        else:
            inicio = fim = dia_da_semana = None
        agora = self._relogio.agora()
        with self._trava:
            for existente in self._repo.do_usuario(usuario_id):
                if existente.tipo != tipo:
                    continue
                if existente.situacao(agora) != SituacaoTrava.DESLIGADA:
                    raise TravaJaExiste()
                self._repo.remover(usuario_id, existente.id)
            trava = Trava(uuid4(), usuario_id, tipo, resfriamento_horas, agora, inicio, fim, dia_da_semana)
            self._repo.salvar(trava)
        return trava

    def pedir_desligamento(self, usuario_id: UUID, trava_id: UUID) -> tuple[Trava, int]:
        """A trava e quantos contatos de confiança ficaram sabendo (só o pedido da pausa noturna avisa)."""
        antes = self._da_pessoa(usuario_id, trava_id)
        trava = antes.pedir_desligamento(self._relogio.agora())
        self._repo.salvar(trava)
        # Repetir o pedido não muda a espera nem gera aviso novo.
        avisar = trava.tipo == TipoTrava.PAUSA_NOTURNA and trava != antes
        return trava, self._contatos.avisar_sem_falhar(usuario_id, TipoAviso.TRAVA) if avisar else 0

    def manter(self, usuario_id: UUID, trava_id: UUID) -> Trava:
        """Desiste de desligar. Depois que a espera acabou, é preciso ligar de novo."""
        trava = self._da_pessoa(usuario_id, trava_id)
        if trava.situacao(self._relogio.agora()) == SituacaoTrava.DESLIGADA:
            raise TravaNaoEncontrada()
        trava = trava.manter()
        self._repo.salvar(trava)
        return trava

    def apagar(self, usuario_id: UUID, trava_id: UUID) -> None:
        trava = self._da_pessoa(usuario_id, trava_id)
        if trava.situacao(self._relogio.agora()) != SituacaoTrava.DESLIGADA:
            raise TravaAindaAtiva()
        self._repo.remover(usuario_id, trava.id)

    def _da_pessoa(self, usuario_id: UUID, trava_id: UUID) -> Trava:
        trava = self._repo.por_id(usuario_id, trava_id)
        if trava is None:
            raise TravaNaoEncontrada()
        return trava


@dataclass(frozen=True)
class SituacaoDaReserva:
    guardado_centavos: int
    guardado_informado: bool
    essencial_centavos: int
    degraus: tuple[Degrau, ...]

    @property
    def dias_protegidos(self) -> int:
        return dias_protegidos(self.essencial_centavos, self.guardado_centavos)


class Reserva:
    def __init__(
        self, diagnostico: Diagnostico, perfis: RepositorioPerfis, taxas: TaxasBCB
    ) -> None:
        self._diagnostico = diagnostico
        self._perfis = perfis
        self._taxas = taxas

    def situacao(self, usuario_id: UUID, aporte_mensal_centavos: int | None) -> SituacaoDaReserva:
        orcamento = self._diagnostico.orcamento(usuario_id)
        perfil = self._perfis.do_usuario(usuario_id)
        essencial = orcamento.minimo_existencial_centavos if orcamento else 0
        if not essencial and perfil and perfil.gasto_essencial_centavos:
            essencial = perfil.gasto_essencial_centavos
        if not essencial:
            raise DadosInsuficientes("Envie um extrato ou informe no perfil seus gastos essenciais do mês.")
        informado = perfil is not None and perfil.reserva_centavos is not None
        guardado = perfil.reserva_centavos if informado else 0
        return SituacaoDaReserva(
            guardado, informado, essencial, degraus(essencial, guardado, aporte_mensal_centavos)
        )

    def simular(self, aporte_mensal: int, meses: int, valor_inicial: int) -> SimulacaoDeReserva:
        series = self._taxas.ultimas([SERIE_SELIC, SERIE_CDI])
        if not series:
            raise TaxasIndisponiveis()
        return simular_reserva(
            aporte_mensal,
            meses,
            valor_inicial,
            series.get(SERIE_SELIC),
            series.get(SERIE_CDI),
            self._taxas.historico(SERIE_IPCA, 12),
        )


class Suitability:
    def __init__(self, repositorio: RepositorioSuitability, consentimentos, relogio: Relogio) -> None:
        self._repo = repositorio
        self._consentimentos = consentimentos
        self._relogio = relogio

    def responder(self, usuario_id: UUID, respostas: Mapping[str, str]) -> ResultadoSuitability:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        try:
            resultado = avaliar(usuario_id, respostas, self._relogio.agora())
        except ValueError as erro:
            raise RespostaInvalida(str(erro)) from None
        self._repo.salvar(resultado)
        return resultado

    def ultimo(self, usuario_id: UUID) -> ResultadoSuitability:
        resultado = self._repo.do_usuario(usuario_id)
        if resultado is None:
            raise SuitabilityNaoRespondida()
        return resultado


class ContestacaoDePix:
    """Os dados dos Pix recentes, para a pessoa copiar no pedido de devolução ao banco (MED)."""

    def __init__(self, transacoes: RepositorioTransacoes, consentimentos, relogio: Relogio) -> None:
        self._transacoes = transacoes
        self._consentimentos = consentimentos
        self._relogio = relogio

    def pix_no_prazo(self, usuario_id: UUID) -> tuple[PixParaContestar, ...]:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        hoje = self._relogio.agora().astimezone(FUSO_DA_PESSOA).date()
        inicio = hoje - timedelta(days=PRAZO_DO_MED_DIAS)
        primeiro = inicio.year * 12 + inicio.month - 1
        ultimo = hoje.year * 12 + hoje.month - 1
        meses = [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(primeiro, ultimo + 1)]
        return pix_para_contestar(self._transacoes.dos_meses(usuario_id, meses), hoje)
