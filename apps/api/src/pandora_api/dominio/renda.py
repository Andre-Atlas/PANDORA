"""Salário e outras entradas (RF02): o que entra e com que parte dá para contar todo mês.

Salário é a entrada que se repete em meses diferentes, do mesmo pagador e com valor parecido, ou a que diz
na descrição que é salário. O resto (Pix da família, reembolso, venda avulsa) é outra entrada: entra na renda
do mês, mas não é certo que volte.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from pandora_api.dominio.transacao import Categoria, Transacao

FOLGA_DO_VALOR = Decimal("0.25")
"""Quanto o valor pode variar em torno da mediana do mesmo pagador: hora extra e desconto mudam o salário."""
MESES_PARA_REPETIR = 2

_PALAVRAS_DE_SALARIO = re.compile(
    r"\b(?:SALARIO|FOLHA(?: DE PAGAMENTO)?|PROVENTOS?|VENCIMENTOS?|REMUNERACAO|PRO ?LABORE|ADIANTAMENTO SALARIAL)\b"
)


def salarios(transacoes: Iterable[Transacao]) -> frozenset[UUID]:
    """Os ids das entradas que são salário. Precisa do histórico de mais de um mês para achar a repetição."""
    grupos: dict[str, list[Transacao]] = {}
    for t in transacoes:
        if t.categoria == Categoria.RENDA and t.valor_centavos > 0:
            grupos.setdefault(_pagador(t), []).append(t)

    ids: set[UUID] = set()
    for pagador, entradas in grupos.items():
        if _PALAVRAS_DE_SALARIO.search(pagador):
            ids.update(t.id for t in entradas)
            continue
        mediana = _mediana([t.valor_centavos for t in entradas])
        parecidas = [t for t in entradas if abs(t.valor_centavos - mediana) <= mediana * FOLGA_DO_VALOR]
        if len({t.mes for t in parecidas}) >= MESES_PARA_REPETIR:
            ids.update(t.id for t in parecidas)
    return frozenset(ids)


def _pagador(t: Transacao) -> str:
    """A descrição sem números nem acento: o mesmo pagador em meses diferentes vira o mesmo texto."""
    sem_acento = unicodedata.normalize("NFKD", t.descricao_mascarada).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z ]+", " ", sem_acento).split())


def _mediana(valores: list[int]) -> int:
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    return ordenados[meio] if len(ordenados) % 2 else (ordenados[meio - 1] + ordenados[meio]) // 2
