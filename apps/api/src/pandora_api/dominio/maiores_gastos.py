"""Para onde vai o dinheiro: os maiores gastos por categoria, na média dos meses do orçamento.

A conta é do Raio-X de cada mês (renda, transferências e investimentos ficam de fora). A fatura do cartão paga
sem o detalhe das compras entra como uma linha própria: é gasto, mas não dá para saber de quê.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from pandora_api.dominio.raio_x import RaioX
from pandora_api.dominio.transacao import NOMES_DAS_CATEGORIAS

FATURA_SEM_DETALHE = "Fatura do cartão, sem o detalhe das compras"
QUANTAS_CATEGORIAS = 5

_GASTO = r"(?:gast\w*|despesas?|dinheiro)"
_PERGUNTA = re.compile(
    # "qual o meu principal gasto?", "maiores despesas", com erro de digitação no adjetivo
    rf"\b(?:maior(?:es)?|principa\w*|pricinpa\w*|prinicpa\w*)\s+(?:\w+\s+)?{_GASTO}\b|"
    rf"\b{_GASTO}\s+(?:\w+\s+)?(?:maior(?:es)?|principa\w*)\b|"
    # "onde eu mais gasto?", "com o que eu gasto mais?", "em que gasto mais"
    r"\b(?:onde|com\s+o\s+que|com\s+que|em\s+que|no\s+que)\s+(?:\w+\s+){0,2}?(?:mais\s+gast\w*|gast\w*\s+mais)\b|"
    r"\bgasto\s+mais\s+com\b|"
    # "para onde vai o meu dinheiro?"
    r"\b(?:pra|para)\s+onde\s+(?:vai|foi|vao|foram)\s+(?:o\s+)?(?:meu\s+)?(?:dinheiro|salario)\b|"
    # "em que categoria...", "quais são os meus gastos?"
    r"\b(?:quais|qual)\s+(?:\w+\s+){0,2}(?:meus|minhas)\s+(?:gastos|despesas)\b"
)


@dataclass(frozen=True)
class GastoMedio:
    nome: str
    media_mensal_centavos: int
    essencial_centavos: int


@dataclass(frozen=True)
class MaioresGastos:
    meses: tuple[str, ...]
    gastos: tuple[GastoMedio, ...]
    """Do maior para o menor, já com a fatura sem detalhe no lugar dela."""
    total_medio_centavos: int
    """A média mensal de todos os gastos, não só os listados."""


def pergunta_de_maiores_gastos(mensagem: str) -> bool:
    """ "Qual o meu principal gasto?", "Onde eu mais gasto?" """
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", mensagem.lower()) if not unicodedata.combining(c)
    )
    return bool(_PERGUNTA.search(sem_acento))


def maiores_gastos(raios: Iterable[RaioX], quantos: int = QUANTAS_CATEGORIAS) -> MaioresGastos | None:
    """A média por mês de cada categoria nos meses dados. `None` sem gasto nenhum para mostrar."""
    raios = list(raios)
    if not raios:
        return None
    total: dict[str, int] = {}
    essencial: dict[str, int] = {}
    for raio in raios:
        for g in raio.gastos:
            nome = NOMES_DAS_CATEGORIAS.get(g.categoria, g.categoria.value)
            total[nome] = total.get(nome, 0) + g.total_centavos
            essencial[nome] = essencial.get(nome, 0) + g.essencial_centavos
        if raio.fatura_sem_detalhe_centavos:
            total[FATURA_SEM_DETALHE] = total.get(FATURA_SEM_DETALHE, 0) + raio.fatura_sem_detalhe_centavos
    meses = len(raios)
    medias = (
        GastoMedio(nome, round(v / meses), round(essencial.get(nome, 0) / meses)) for nome, v in total.items() if v > 0
    )
    gastos = sorted(
        medias,
        key=lambda g: (-g.media_mensal_centavos, g.nome),
    )
    if not gastos:
        return None
    return MaioresGastos(
        tuple(r.mes for r in raios),
        tuple(gastos[:quantos]),
        round(sum(total.values()) / meses),
    )
