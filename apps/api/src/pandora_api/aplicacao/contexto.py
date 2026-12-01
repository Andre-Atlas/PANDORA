"""Junta o que se sabe da pessoa para a conversa com a Elpis, com os mesmos motores das telas."""

from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import UUID

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.aplicacao.dividas import Dividas
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.conversa import ContextoDaPessoa
from pandora_api.dominio.erros import ConsentimentoNecessario, DadosInsuficientes
from pandora_api.dominio.folego import Folego, calcular
from pandora_api.dominio.plano import Metodo, montar_plano
from pandora_api.dominio.reserva import SERIE_CDI, SERIE_IPCA, SERIE_SELIC
from pandora_api.portas.motores import TaxasBCB

MESES_DE_APOSTAS = 3
"""O mesmo período que a tela de apostas mostra de início."""
SERIES_DA_CONVERSA = (SERIE_SELIC, SERIE_CDI, SERIE_IPCA, "22022", "25467")

_log = logging.getLogger(__name__)


class ContextoDaConversa:
    def __init__(
        self, diagnostico: Diagnostico, dividas: Dividas, taxas: TaxasBCB, consentimentos: Consentimentos
    ) -> None:
        self._diagnostico = diagnostico
        self._dividas = dividas
        self._taxas = taxas
        self._consentimentos = consentimentos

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
        apostas = _tentar(
            "apostas", lambda: self._diagnostico.apostas_se_houver_dados(usuario_id, MESES_DE_APOSTAS)
        )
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
