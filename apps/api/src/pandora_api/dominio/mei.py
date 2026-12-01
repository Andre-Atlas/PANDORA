"""Separar o dinheiro do negócio (MEI) do dinheiro da pessoa (RF02).

Reconhecimento por regra: guia do MEI e do Simples na descrição, insumo do negócio (categoria que a
pessoa pode corrigir) e recebimento de cliente. O que não se reconhece fica como pessoal.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from pandora_api.dominio.transacao import Categoria, Transacao

_GUIA = re.compile(r"\b(PGMEI|SIMPLES NACIONAL)\b|\bDAS\b.*\b(MEI|SIMEI)\b")
_DE_CLIENTE = re.compile(r"\b(MEI|CLIENTE|NOTA FISCAL|NFS-?E)\b")


@dataclass(frozen=True)
class NegocioDoMes:
    entradas_centavos: int
    """Recebido de clientes."""
    saidas_centavos: int
    """Guia do MEI e insumos."""
    guia_centavos: int
    entradas_pessoais_centavos: int
    gastos_pessoais_centavos: int

    @property
    def resultado_centavos(self) -> int:
        return self.entradas_centavos - self.saidas_centavos


def _texto(t: Transacao) -> str:
    return unicodedata.normalize("NFKD", t.descricao_mascarada).encode("ascii", "ignore").decode().upper()


def e_guia_do_mei(t: Transacao) -> bool:
    return t.valor_centavos < 0 and bool(_GUIA.search(_texto(t)))


def do_negocio(t: Transacao) -> bool:
    if t.categoria == Categoria.INSUMO_MEI or e_guia_do_mei(t):
        return True
    return t.valor_centavos > 0 and t.categoria == Categoria.RENDA and bool(_DE_CLIENTE.search(_texto(t)))


def separar(do_mes: Sequence[Transacao], fora_dos_gastos: frozenset[Categoria]) -> NegocioDoMes | None:
    """`None` quando o mês não tem sinal de MEI: guia paga ou recebimento de cliente."""
    negocio = [t for t in do_mes if do_negocio(t)]
    if not any(e_guia_do_mei(t) or t.valor_centavos > 0 for t in negocio):
        return None
    ids = {t.id for t in negocio}
    pessoais = [t for t in do_mes if t.id not in ids]
    return NegocioDoMes(
        entradas_centavos=sum(t.valor_centavos for t in negocio if t.valor_centavos > 0),
        saidas_centavos=-sum(t.valor_centavos for t in negocio if t.valor_centavos < 0),
        guia_centavos=-sum(t.valor_centavos for t in negocio if e_guia_do_mei(t)),
        entradas_pessoais_centavos=sum(
            t.valor_centavos for t in pessoais if t.categoria == Categoria.RENDA and t.valor_centavos > 0
        ),
        gastos_pessoais_centavos=-sum(
            t.valor_centavos for t in pessoais if t.categoria not in fora_dos_gastos and t.valor_centavos < 0
        ),
    )
