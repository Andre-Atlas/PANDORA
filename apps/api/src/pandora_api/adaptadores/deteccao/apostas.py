"""Detector de apostas (RF04): MCC 7995 e a lista de operadoras da SPA/MF, de `services/ml`."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from pandora_ml.apostas.contrapartes import (
    chave_da_contraparte,
    contrapartes_com_rajada_noturna,
    depositos_fracionados,
    e_premio_recebido,
)
from pandora_ml.apostas.detector import detectar_aposta
from pandora_ml.apostas.operadoras import carregar_operadoras
from pandora_ml.apostas.versao import VERSAO_DETECTOR

from pandora_api.dominio.apostas import IndicioDeAposta, horario_conhecido
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, Transacao

_NUNCA_APOSTA = frozenset({Categoria.RENDA})
"""Salário e outras rendas não viram aposta por coincidência de nome."""


class DetectorSpa:
    versao_modelo: str = VERSAO_DETECTOR

    def __init__(self, operadoras: list[dict] | None = None) -> None:
        self._operadoras = operadoras if operadoras is not None else carregar_operadoras()

    def __call__(self, transacao: Transacao) -> IndicioDeAposta | None:
        if transacao.categoria in _NUNCA_APOSTA:
            return None
        resultado = detectar_aposta(transacao.mcc, transacao.descricao_mascarada, self._operadoras)
        if not resultado["is_bet"]:
            return None
        evidencias = resultado["evidencias"]
        operadora = next(
            (e["valor"] for e in evidencias if e["tipo"] == "operadora"),
            None,
        ) or next(
            (e.get("operadora") for e in evidencias if e["tipo"] == "apelido"),
            None,
        )
        return IndicioDeAposta(operadora, evidencias[0]["motivo"])


class DetectorDeContrapartes:
    """Intermediadoras sem nome de operadora, achadas pelo comportamento do Pix.

    - rajada de madrugada: envios fracionados à mesma contraparte, em mais de um dia;
    - depósito fracionado: Pix pequenos e redondos a empresas diferentes, em qualquer horário.
    """

    versao_modelo: str = VERSAO_DETECTOR

    def __call__(self, transacoes: Sequence[Transacao]) -> frozenset[UUID]:
        com_horario = [t for t in transacoes if horario_conhecido(t.data_hora)]
        lancamentos = [
            (t.data_hora.astimezone(FUSO_DA_PESSOA).replace(tzinfo=None), t.valor_centavos, t.descricao_mascarada)
            for t in com_horario
        ]
        fracionados = frozenset(com_horario[posicao].id for posicao in depositos_fracionados(lancamentos))
        return fracionados | self._rajadas_de_madrugada(transacoes, lancamentos)

    @staticmethod
    def _rajadas_de_madrugada(
        transacoes: Sequence[Transacao], lancamentos: Sequence[tuple[datetime, int, str]]
    ) -> frozenset[UUID]:
        suspeitas = contrapartes_com_rajada_noturna(lancamentos)
        if not suspeitas:
            return frozenset()
        return frozenset(
            t.id
            for t in transacoes
            if chave_da_contraparte(t.descricao_mascarada) in suspeitas
            and (
                (t.valor_centavos < 0 and horario_conhecido(t.data_hora))
                or e_premio_recebido(t.valor_centavos, t.descricao_mascarada)
            )
        )
