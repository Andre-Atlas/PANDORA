"""Lançamentos fora do padrão da pessoa (RF11): a Isolation Forest de `services/ml`.

A regra do desvio do mesmo destino, do domínio, vale sempre: com histórico curto a floresta não roda, e
mesmo com histórico ela pode não isolar um Pix alto para quem costuma receber pouco. Fica a maior pontuação.
Destino e valor repetidos de um mês anterior ficam abaixo do limiar: é conta fixa."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pandora_ml.anomalias import VERSAO_MODELO, Lancamento, avaliar

from pandora_api.dominio.anomalia import LIMIAR, Atipica, desvios_do_mesmo_destino, repetidas_de_mes_anterior
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, Transacao


class AnomaliasIsolationForest:
    versao_modelo: str = VERSAO_MODELO

    def avaliar(self, historico: Sequence[Transacao], novas: frozenset[UUID]) -> list[Atipica]:
        resultados = avaliar([_lancamento(t) for t in historico], frozenset(str(i) for i in novas))
        repetidas = repetidas_de_mes_anterior(historico, novas)
        por_id = {}
        for r in resultados:
            pontuacao, motivos = r.pontuacao, r.motivos
            if UUID(r.id) in repetidas and pontuacao >= LIMIAR:
                pontuacao, motivos = round(LIMIAR - 0.01, 4), ()
            por_id[UUID(r.id)] = Atipica(UUID(r.id), pontuacao, motivos, r.versao_modelo)
        for desvio in desvios_do_mesmo_destino(historico, novas):
            atual = por_id.get(desvio.transacao_id)
            if atual is None or desvio.pontuacao >= atual.pontuacao:
                por_id[desvio.transacao_id] = desvio
        return list(por_id.values())


def _lancamento(t: Transacao) -> Lancamento:
    return Lancamento(
        id=str(t.id),
        momento=t.data_hora.astimezone(FUSO_DA_PESSOA).replace(tzinfo=None),
        valor_centavos=t.valor_centavos,
        forma_pagamento=t.forma_pagamento.value,
        descricao=t.descricao_mascarada,
        renda=t.categoria == Categoria.RENDA and t.valor_centavos > 0,
        aposta=t.categoria == Categoria.APOSTAS_BETS,
    )
