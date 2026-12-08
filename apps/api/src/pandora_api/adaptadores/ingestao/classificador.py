"""Classificador de transações (RF02): o LightGBM de `services/ml`, treinado no build da imagem."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pandora_ml.classificador.modelo import Classificador

from pandora_api.dominio.transacao import Categoria, Transacao, TransacaoLida
from pandora_api.portas.ingestao import Classificacao

FORA_DO_MODELO = frozenset({Categoria.PET})
"""Categorias que o modelo não aprendeu: não há o que reavaliar, e elas nunca são essenciais."""


class ClassificadorLightGBM:
    def __init__(self, modelo: Classificador) -> None:
        self._modelo = modelo

    @classmethod
    def carregar(cls, caminho: Path) -> ClassificadorLightGBM:
        return cls(Classificador.carregar(caminho))

    def classificar(self, transacoes: Sequence[TransacaoLida]) -> list[Classificacao]:
        # O modelo roda aqui mesmo e lê o texto original, em memória: a máscara esconderia nomes de lojas.
        previsoes = self._modelo.classificar(
            [_entrada(t, t.descricao_original or t.descricao_mascarada) for t in transacoes]
        )
        return [Classificacao(Categoria(p.categoria), p.confianca, p.versao, p.essencial) for p in previsoes]

    def essencial(self, transacao: Transacao, categoria: Categoria) -> bool:
        if categoria in FORA_DO_MODELO:
            return False
        return self._modelo.essencial(_entrada(transacao, transacao.descricao_mascarada), categoria.value)


def _entrada(t: Transacao | TransacaoLida, descricao: str) -> dict:
    """O formato que o modelo aprendeu: o do dataset sintético, com o valor em reais."""
    return {
        "description_masked": descricao,
        "mcc": t.mcc,
        "payment_method": t.forma_pagamento.value,
        "amount": t.valor_centavos / 100,  # só entrada do modelo; nenhum cálculo usa este número
        "posted_at": t.data_hora,
    }
