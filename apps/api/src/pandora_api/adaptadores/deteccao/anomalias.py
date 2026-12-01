"""Lançamentos fora do padrão da pessoa (RF11): a Isolation Forest de `services/ml`."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pandora_ml.anomalias import Lancamento, avaliar

from pandora_api.dominio.anomalia import Atipica
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, Transacao


class AnomaliasIsolationForest:
    def avaliar(self, historico: Sequence[Transacao], novas: frozenset[UUID]) -> list[Atipica]:
        resultados = avaliar([_lancamento(t) for t in historico], frozenset(str(i) for i in novas))
        return [Atipica(UUID(r.id), r.pontuacao, r.motivos) for r in resultados]


def _lancamento(t: Transacao) -> Lancamento:
    return Lancamento(
        id=str(t.id),
        momento=t.data_hora.astimezone(FUSO_DA_PESSOA).replace(tzinfo=None),
        valor_centavos=t.valor_centavos,
        forma_pagamento=t.forma_pagamento.value,
        descricao=t.descricao_mascarada,
        renda=t.categoria == Categoria.RENDA and t.valor_centavos > 0,
    )
