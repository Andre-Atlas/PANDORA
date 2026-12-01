"""Máscara de dados pessoais antes de qualquer chamada a modelo externo (RNF01)."""
from __future__ import annotations

import re

PADROES: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("CHAVE_PIX_UUID", re.compile(r"\b[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\b")),
    ("CNPJ", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")),
    ("CPF", re.compile(r"\b\d{3}[\s.]?\d{3}[\s.]?\d{3}[\s-]?\d{2}\b")),
    ("CARTAO", re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b")),
    ("TELEFONE", re.compile(r"(?<!\d)(?:\+?55\s?)?\(?0?\d{2}\)?\s?9?\d{4}[-.\s]?\d{4}(?!\d)")),
]


def mascarar_menos_cnpj(texto: str) -> str:
    """Máscara para anúncio de loja: o CNPJ é de empresa, público, e precisa chegar a quem vai conferi-lo."""
    cnpj = dict(PADROES)["CNPJ"]
    guardados = cnpj.findall(texto)
    # O marcador não é dígito nem espaço: nenhum outro padrão o alcança nem junta o que está em volta.
    partes = mascarar(cnpj.sub("\x00", texto.replace("\x00", " ")))[0].split("\x00")
    return partes[0] + "".join(numero + resto for numero, resto in zip(guardados, partes[1:], strict=True))


def mascarar(texto: str) -> tuple[str, dict[str, int]]:
    """Devolve o texto mascarado e a contagem por tipo."""
    contagem: dict[str, int] = {}
    for nome, padrao in PADROES:
        texto, n = padrao.subn(f"[{nome}]", texto)
        if n:
            contagem[nome] = n
    return texto, contagem
