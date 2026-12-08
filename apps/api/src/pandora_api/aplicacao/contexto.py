"""Junta o que se sabe da pessoa para a conversa com a Elpis, com os mesmos motores das telas."""

from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import UUID

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.cuidado import AcessoDaCuidadora, CustosDoCuidadoDaPessoa
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.aplicacao.dividas import Dividas
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.conversa import ContextoDaPessoa, DescontosNaConversa
from pandora_api.dominio.cuidado import CustosDoCuidado, Item, SituacaoDoAcesso, descontos_recorrentes
from pandora_api.dominio.erros import ConsentimentoNecessario, DadosInsuficientes
from pandora_api.dominio.folego import Folego, calcular
from pandora_api.dominio.maiores_gastos import MaioresGastos
from pandora_api.dominio.plano import Metodo, montar_plano
from pandora_api.dominio.reserva import SERIE_CDI, SERIE_IPCA, SERIE_SELIC
from pandora_api.portas.motores import TaxasBCB

MESES_DE_APOSTAS = 3
"""O mesmo período que a tela de apostas mostra de início."""
SERIES_DA_CONVERSA = (SERIE_SELIC, SERIE_CDI, SERIE_IPCA, "22022", "25467")

_log = logging.getLogger(__name__)


class ContextoDaConversa:
    def __init__(
        self,
        diagnostico: Diagnostico,
        dividas: Dividas,
        taxas: TaxasBCB,
        consentimentos: Consentimentos,
        cuidadora: AcessoDaCuidadora,
        custos_do_cuidado: CustosDoCuidadoDaPessoa,
    ) -> None:
        self._diagnostico = diagnostico
        self._dividas = dividas
        self._taxas = taxas
        self._consentimentos = consentimentos
        self._cuidadora = cuidadora
        self._custos_do_cuidado = custos_do_cuidado

    def custos_do_cuidado(self, usuario_id: UUID) -> CustosDoCuidado | None:
        """O que a pessoa marcou como custo do cuidado, se leu o extrato e marcou algo."""
        if not self._consentimentos.ativo(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO):
            return None
        custos = _tentar("custos do cuidado", lambda: self._custos_do_cuidado.custos(usuario_id))
        return custos if custos and custos.linhas else None

    def maiores_gastos(self, usuario_id: UUID) -> MaioresGastos | None:
        """Para onde vai o dinheiro, na média dos meses do orçamento, se há consentimento e extrato."""
        if not self._consentimentos.ativo(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO):
            return None
        return _tentar("maiores gastos", lambda: self._diagnostico.maiores_gastos(usuario_id))

    def descontos_no_beneficio(self, usuario_id: UUID) -> DescontosNaConversa | None:
        """Os descontos da conta de quem pergunta; sem eles, os da conta de quem ela cuida, se a titular mostra."""
        if self._consentimentos.ativo(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO):
            historico = _tentar("descontos", lambda: self._diagnostico.historico(usuario_id)) or []
            proprios = descontos_recorrentes(historico)
            if proprios:
                return DescontosNaConversa(None, proprios)
        for delegacao in self._cuidadora.meus(usuario_id).como_cuidadora:
            if not delegacao.mostra(Item.DESCONTOS):
                continue
            painel = _tentar("descontos", lambda d=delegacao: self._cuidadora.painel(usuario_id, d.id))
            if painel and painel.situacao == SituacaoDoAcesso.ATIVO and painel.descontos:
                return DescontosNaConversa(delegacao.nome_da_titular, painel.descontos)
        return None

    def palavra_da_familia(self, usuario_id: UUID) -> tuple[bool, str | None]:
        """Se a família combinou uma palavra e a dica que a titular deixou. Vale para ela e para quem cuida."""
        delegacao = _tentar("palavra", lambda: self._cuidadora.palavra_da_familia(usuario_id))
        return (True, delegacao.dica) if delegacao else (False, None)

    def folego(self, usuario_id: UUID) -> Folego | None:
        """Quanto o dinheiro dura sem salário, quando já se sabe o bastante e há consentimento."""
        if not self._consentimentos.ativo(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO):
            return None
        partida = _tentar("fôlego", lambda: self._diagnostico.ponto_de_partida(usuario_id))
        situacao = partida.situacao() if partida else None
        return _tentar("fôlego", lambda: calcular(situacao)) if situacao else None

    def montar(self, usuario_id: UUID) -> ContextoDaPessoa:
        """Sem consentimento para o diagnóstico, nada sobre a pessoa sai daqui.

        Uma parte que falte ou falhe fica de fora: a conversa continua com o resto.
        """
        series = _tentar("taxas", lambda: self._taxas.ultimas(SERIES_DA_CONVERSA)) or {}
        taxas = tuple(series.values())
        try:
            self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        except ConsentimentoNecessario:
            return ContextoDaPessoa(taxas=taxas)

        orcamento = _tentar("orçamento", lambda: self._diagnostico.orcamento(usuario_id))
        dividas = tuple(_tentar("dívidas", lambda: self._dividas.mapa(usuario_id)) or ())
        apostas = _tentar("apostas", lambda: self._diagnostico.apostas_se_houver_dados(usuario_id, MESES_DE_APOSTAS))
        avalanche = bola_de_neve = None
        if orcamento and any(a.divida.saldo_centavos for a in dividas):
            avalanche = _tentar("plano", lambda: montar_plano(dividas, orcamento, Metodo.AVALANCHE))
            bola_de_neve = _tentar("plano", lambda: montar_plano(dividas, orcamento, Metodo.BOLA_DE_NEVE))
        return ContextoDaPessoa(orcamento, dividas, avalanche, bola_de_neve, apostas, taxas)


def _tentar[T](parte: str, calcular: Callable[[], T]) -> T | None:
    try:
        return calcular()
    except DadosInsuficientes:
        return None
    except Exception as erro:
        # Só o tipo: a mensagem de um erro pode carregar dado da pessoa.
        _log.warning("contexto da conversa sem %s (%s)", parte, type(erro).__name__)
        return None
