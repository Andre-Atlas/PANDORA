"""Mapa de dívidas (RF03): cadastro manual, o que vem do Open Finance e a comparação com o BCB."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from uuid import UUID, uuid4

from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.divida import (
    SERIES_DA_MODALIDADE,
    Divida,
    DividaAnalisada,
    OrigemDivida,
    Serie,
    analisar,
)
from pandora_api.dominio.erros import DividaNaoEncontrada, RespostaInvalida
from pandora_api.dominio.juros_pagos import JurosPagos, juros_pagos
from pandora_api.dominio.renovacao import Proposta, Renovacao, simular
from pandora_api.dominio.troca import PedidoDeTroca, Troca, simular_troca
from pandora_api.portas.motores import TaxasBCB
from pandora_api.portas.open_finance import DividaNoBanco
from pandora_api.portas.repositorios import RepositorioDividas
from pandora_api.portas.servicos import Relogio

CAMPOS_DO_BANCO = frozenset({"credor", "modalidade", "saldo_centavos", "saldo_original_centavos"})
"""Numa dívida que veio do banco, estes são relidos a cada sincronização: não adianta editar."""

SERIES_USADAS = tuple(dict.fromkeys(c for codigos in SERIES_DA_MODALIDADE.values() for c in codigos))


class Dividas:
    def __init__(self, repositorio: RepositorioDividas, taxas: TaxasBCB, consentimentos, relogio: Relogio) -> None:
        """`consentimentos` é o `ExigeConsentimento` de `raio_x`."""
        self._repo = repositorio
        self._taxas = taxas
        self._consentimentos = consentimentos
        self._relogio = relogio

    def mapa(self, usuario_id: UUID) -> list[DividaAnalisada]:
        """Da maior para a menor, sem as que a pessoa mandou ignorar."""
        visiveis = [d for d in self._repo.do_usuario(usuario_id) if not d.ignorada]
        return self._analisar(sorted(visiveis, key=lambda d: (-d.saldo_centavos, d.credor, str(d.id))))

    def serie_do_bcb(self, codigo: str) -> Serie | None:
        return self._taxas.ultimas([codigo]).get(codigo)

    def criar(self, usuario_id: UUID, dados: Mapping[str, object]) -> DividaAnalisada:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        agora = self._relogio.agora()
        divida = Divida(
            id=uuid4(),
            usuario_id=usuario_id,
            origem=OrigemDivida.MANUAL,
            criada_em=agora,
            atualizada_em=agora,
            **dados,
        )
        self._repo.salvar(divida)
        return self._analisar([divida])[0]

    def alterar(self, usuario_id: UUID, divida_id: UUID, mudancas: Mapping[str, object]) -> DividaAnalisada:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        atual = self._da_pessoa(usuario_id, divida_id)
        if atual.origem == OrigemDivida.OPEN_FINANCE and CAMPOS_DO_BANCO & mudancas.keys():
            raise RespostaInvalida(
                "Esta dívida vem do banco: credor, tipo e saldo são atualizados por ele. "
                "Dá para completar a taxa, a parcela e os dias de atraso."
            )
        nova = replace(atual, atualizada_em=self._relogio.agora(), **mudancas)
        self._repo.salvar(nova)
        return self._analisar([nova])[0]

    def remover(self, usuario_id: UUID, divida_id: UUID) -> None:
        """A manual é apagada. A do banco fica marcada como ignorada, para não voltar na sincronização."""
        divida = self._da_pessoa(usuario_id, divida_id)
        if divida.origem == OrigemDivida.MANUAL:
            self._repo.remover(usuario_id, divida.id)
        else:
            self._repo.salvar(replace(divida, ignorada=True, atualizada_em=self._relogio.agora()))

    def simular_renovacao(self, usuario_id: UUID, divida_id: UUID, proposta: Proposta) -> Renovacao:
        """Só faz a conta: nada é gravado."""
        return simular(self._analisar([self._da_pessoa(usuario_id, divida_id)])[0], proposta)

    def simular_troca(self, usuario_id: UUID, pedido: PedidoDeTroca) -> Troca:
        """Só faz a conta: nada é gravado."""
        return simular_troca(self.mapa(usuario_id), pedido)

    def juros_pagos(self, usuario_id: UUID, divida_id: UUID, meses: int) -> JurosPagos:
        return juros_pagos(self._da_pessoa(usuario_id, divida_id), meses)

    def sincronizar_do_banco(self, usuario_id: UUID, prefixo: str, lidas: Sequence[DividaNoBanco]) -> None:
        agora = self._relogio.agora()
        existentes = {d.id_externo: d for d in self._do_banco(usuario_id, prefixo)}
        for lida in lidas:
            atual = existentes.pop(lida.id_externo, None)
            # O que o banco não informa continua como a pessoa completou.
            self._repo.salvar(
                Divida(
                    id=atual.id if atual else uuid4(),
                    usuario_id=usuario_id,
                    credor=lida.credor,
                    modalidade=lida.modalidade,
                    saldo_centavos=lida.saldo_centavos,
                    cet_anual=lida.cet_anual if lida.cet_anual is not None else _de(atual, "cet_anual"),
                    parcela_mensal_centavos=lida.parcela_mensal_centavos or _de(atual, "parcela_mensal_centavos"),
                    parcelas_restantes=(
                        lida.parcelas_restantes
                        if lida.parcelas_restantes is not None
                        else _de(atual, "parcelas_restantes")
                    ),
                    saldo_original_centavos=lida.saldo_original_centavos,
                    dias_atraso=lida.dias_atraso,
                    origem=OrigemDivida.OPEN_FINANCE,
                    criada_em=atual.criada_em if atual else agora,
                    atualizada_em=agora,
                    id_externo=lida.id_externo,
                    nota=lida.nota,
                    ignorada=atual.ignorada if atual else False,
                )
            )
        for quitada in existentes.values():
            self._repo.remover(usuario_id, quitada.id)

    def esquecer_do_banco(self, usuario_id: UUID, prefixo: str) -> None:
        for divida in self._do_banco(usuario_id, prefixo):
            self._repo.remover(usuario_id, divida.id)

    def _do_banco(self, usuario_id: UUID, prefixo: str) -> list[Divida]:
        return [d for d in self._repo.do_usuario(usuario_id) if (d.id_externo or "").startswith(prefixo)]

    def _da_pessoa(self, usuario_id: UUID, divida_id: UUID) -> Divida:
        divida = self._repo.por_id(usuario_id, divida_id)
        if divida is None or divida.ignorada:
            raise DividaNaoEncontrada()
        return divida

    def _analisar(self, dividas: Sequence[Divida]) -> list[DividaAnalisada]:
        codigos = {c for d in dividas for c in SERIES_DA_MODALIDADE.get(d.modalidade, ())}
        series = self._taxas.ultimas([c for c in SERIES_USADAS if c in codigos]) if codigos else {}
        return [analisar(d, series) for d in dividas]


def _de(divida: Divida | None, campo: str):
    return None if divida is None else getattr(divida, campo)
