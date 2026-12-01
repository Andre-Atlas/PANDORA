"""Reconhece, numa mensagem, a pergunta "vale a pena pegar um empréstimo para quitar as dívidas?" (RF06).

Só detecta o pedido. A conta é de `dominio/troca.py`, com a taxa do consignado que a pessoa já tem.
"""

from __future__ import annotations

import re
import unicodedata

_RE_CREDITO_NOVO = re.compile(
    r"\b(?:pegar|pego|pegue|fazer|faco|contratar|tomar|aceitar|aceito)\s+(?:(?:um|uma|o|esse|este|mais|outro|novo)\s+){0,3}"
    r"(?:consignad\w+|emprestimo\w*|credito)\b"
    r"|\btroc\w+\s+(?:\w+\s+){0,6}?por\s+(?:\w+\s+){0,2}?(?:consignad\w+|emprestimo\w*)\b"
    r"|\bconsignad\w+\s+(?:para|pra|pro)\s+(?:quit|pag|cobr|zer)\w+"
)
_RE_QUITAR = re.compile(r"\b(?:quit\w+|pagar|pago|cobrir|cubro|zerar|zero|troc\w+)\b")


def pede_troca(mensagem: str) -> bool:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", mensagem) if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", sem_acentos.lower())
    return bool(_RE_CREDITO_NOVO.search(texto) and _RE_QUITAR.search(texto))
