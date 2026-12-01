"""As parcelas do seguro-desemprego que aparecem no extrato (Lei 7.998/1990).

Só conta o que está escrito: sem o "n/total" na descrição, o app não adivinha quantas parcelas faltam.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Transacao

_SEGURO = re.compile(r"SEG(?:URO)?[\s.-]*DESEMPREGO")
_NUMERO = re.compile(r"(?<![\d/])(\d{1,2})\s*(?:/|DE)\s*(\d{1,2})(?![\d/])")
MAXIMO_DE_PARCELAS = 7


@dataclass(frozen=True)
class SeguroNoExtrato:
    parcela_centavos: int
    """A mais recente."""
    recebidas: int
    total: int | None
    restantes: int | None
    ultima: date


def _parcela(t: Transacao) -> tuple[int, int] | None:
    achada = None
    if t.parcela is not None:
        achada = (t.parcela.numero, t.parcela.total)
    elif (m := _NUMERO.search(t.descricao_mascarada.upper())) is not None:
        achada = (int(m[1]), int(m[2]))
    if achada is None or not 1 <= achada[0] <= achada[1] <= MAXIMO_DE_PARCELAS:
        return None
    return achada


def seguro_no_extrato(transacoes: Sequence[Transacao]) -> SeguroNoExtrato | None:
    creditos = [
        t
        for t in transacoes
        if t.valor_centavos > 0
        and _SEGURO.search(
            "".join(c for c in unicodedata.normalize("NFKD", t.descricao_mascarada.upper()) if c.isascii())
        )
    ]
    if not creditos:
        return None
    ultimo = max(creditos, key=lambda t: t.data_hora)
    numero = _parcela(ultimo)
    recebidas = numero[0] if numero else len(creditos)
    total = numero[1] if numero else None
    return SeguroNoExtrato(
        ultimo.valor_centavos,
        recebidas,
        total,
        total - recebidas if total is not None else None,
        ultimo.data_hora.astimezone(FUSO_DA_PESSOA).date(),
    )
