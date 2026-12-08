"""Lançamento fora do padrão da própria pessoa (RF11)."""

from __future__ import annotations

import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from pandora_api.dominio.transacao import Categoria, FormaPagamento, Transacao

LIMIAR = 0.80
"""A partir daqui o lançamento é tratado como atípico (docs/escopo/06, componente 3)."""


@dataclass(frozen=True)
class Atipica:
    transacao_id: UUID
    pontuacao: float
    motivos: tuple[str, ...]
    versao_modelo: str = "isolation-forest"


# --- Histórico curto: desvio do mesmo destino ---------------------------------------------------------

VERSAO_DESVIO = "desvio-do-destino-1"
ANTERIORES_DO_DESTINO = 2
"""Pelo menos duas saídas anteriores para o mesmo destino: com uma só não há "costume"."""
VEZES_O_COSTUME = 3
FOLGA_MINIMA_CENTAVOS = 5_000
"""R$ 50,00 acima do costume: sem isso, R$ 4 que viram R$ 12 já seriam "três vezes"."""
_PONTUACAO_DO_DESVIO = 0.85
_FORMAS_DA_PESSOA = frozenset(
    {
        FormaPagamento.PIX, FormaPagamento.BOLETO, FormaPagamento.CARTAO_DEBITO, FormaPagamento.CARTAO_CREDITO,
        FormaPagamento.DEBITO_AUTOMATICO,
    }
)  # fmt: skip
"""Fica de fora `OTHER` (pagamento de fatura, por exemplo), cujo valor varia por natureza."""
_FORA = frozenset({Categoria.INVESTIMENTO, Categoria.RENDA})


FOLGA_DA_COBRANCA_REPETIDA = 0.02


def repetidas_de_mes_anterior(historico: Sequence[Transacao], novas: frozenset[UUID]) -> frozenset[UUID]:
    """Saídas avaliadas que já são costume para o mesmo destino em meses anteriores: o mesmo valor (2% de
    folga), ou até o maior de pelo menos dois pagamentos anteriores (a fatura que varia mês a mês, o pagamento
    parcial). Pagar menos do que o costume ao mesmo destino não é sinal de golpe.

    A Isolation Forest só reconhece a conta fixa depois de dois meses iguais; com extrato curto, o segundo
    boleto mensal da previdência saía como "12 vezes o seu gasto típico"."""
    por_destino: dict[str, list[Transacao]] = {}
    for t in historico:
        if t.valor_centavos < 0:
            por_destino.setdefault(destino(t.descricao_mascarada), []).append(t)
    repetidas = set()
    for t in historico:
        if t.id not in novas or t.valor_centavos >= 0:
            continue
        valor = -t.valor_centavos
        antes = [-a.valor_centavos for a in por_destino[destino(t.descricao_mascarada)] if a.mes < t.mes]
        igual = any(abs(a - valor) <= valor * FOLGA_DA_COBRANCA_REPETIDA for a in antes)
        ate_o_maior = len(antes) >= ANTERIORES_DO_DESTINO and valor <= max(antes)
        if igual or ate_o_maior:
            repetidas.add(t.id)
    return frozenset(repetidas)


def destino(descricao: str) -> str:
    """A descrição sem números e marcas de máscara: aproxima "para quem foi"."""
    return " ".join(re.sub(r"[\d*/.\-•]+", " ", descricao.upper()).split())


def desvios_do_mesmo_destino(historico: Sequence[Transacao], novas: frozenset[UUID]) -> list[Atipica]:
    """Para extrato curto, em que a Isolation Forest não tem com o que comparar: uma saída muito acima do
    que a pessoa costuma mandar para o mesmo destino. É o padrão de golpe do "parente com número novo" e
    da cobrança inflada. Destino novo não conta: sem histórico, tudo seria novo."""
    vistos: dict[str, list[int]] = {}
    achadas = []
    for t in sorted(historico, key=lambda t: (t.data_hora, str(t.id))):
        if t.valor_centavos >= 0 or t.forma_pagamento not in _FORMAS_DA_PESSOA or t.categoria in _FORA:
            continue
        valor = -t.valor_centavos
        anteriores = vistos.setdefault(destino(t.descricao_mascarada), [])
        if t.id in novas and len(anteriores) >= ANTERIORES_DO_DESTINO:
            costume = statistics.median(anteriores)
            if valor >= costume * VEZES_O_COSTUME and valor - costume >= FOLGA_MINIMA_CENTAVOS:
                vezes = valor / costume
                motivo = f"Cerca de {vezes:.0f} vezes o que você costuma mandar para este destino"
                achadas.append(Atipica(t.id, _PONTUACAO_DO_DESVIO, (motivo,), VERSAO_DESVIO))
        anteriores.append(valor)
    return achadas
