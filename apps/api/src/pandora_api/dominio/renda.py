"""Salário e outras entradas (RF02): o que entra e com que parte dá para contar todo mês.

Salário é a entrada que se repete em meses diferentes, do mesmo pagador identificado e com valor parecido, ou a
que diz na descrição que é salário. Pix de pessoa (nome mascarado) ou sem pagador no texto não vira salário pela
repetição: a mesada da família também se repete, e não dá para contar com ela como com o salário.
O resto (Pix da família, reembolso, venda avulsa) é outra entrada: entra na renda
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
    ids: set[UUID] = set()
    for t in transacoes:
        if t.categoria != Categoria.RENDA or t.valor_centavos <= 0:
            continue
        if _PALAVRAS_DE_SALARIO.search(_sem_acento(t.descricao_mascarada)):
            ids.add(t.id)
        elif pagador := _pagador(t.descricao_mascarada):
            grupos.setdefault(pagador, []).append(t)

    for entradas in grupos.values():
        mediana = _mediana([t.valor_centavos for t in entradas])
        parecidas = [t for t in entradas if abs(t.valor_centavos - mediana) <= mediana * FOLGA_DO_VALOR]
        if len({t.mes for t in parecidas}) >= MESES_PARA_REPETIR:
            ids.update(t.id for t in parecidas)
    return frozenset(ids)


_TIPO_DA_ENTRADA = re.compile(
    r"^\s*(?:TRANSFERENCIA|TRANSF|TED|DOC|PIX|CREDITO|CRED)\b"
    r"(?:\s+(?:RECEBIDA|RECEBIDO|DE|EM CONTA|PELO PIX|VIA PIX|PIX))*"
)
_DADOS_DO_BANCO = re.compile(r"\(\d+\)|\bAGENCIA\b|\bCONTA\b")
"""Daqui em diante vem o banco de origem, agência e conta, que a máscara escreve de jeitos diferentes."""


def _pagador(descricao: str) -> str | None:
    """Quem pagou, sem número, acento nem dados do banco. `None` quando o nome está mascarado ou não veio."""
    texto = _DADOS_DO_BANCO.split(_sem_acento(descricao), maxsplit=1)[0]
    texto = _TIPO_DA_ENTRADA.sub("", texto).strip(" -|")
    trecho = re.split(r"\s+-\s+|\|", texto, maxsplit=1)[0]
    nome = " ".join(re.sub(r"[^A-Z ]+", " ", trecho).split())
    return nome or None


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()


def _mediana(valores: list[int]) -> int:
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    return ordenados[meio] if len(ordenados) % 2 else (ordenados[meio - 1] + ordenados[meio]) // 2
