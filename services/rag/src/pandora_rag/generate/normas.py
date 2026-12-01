"""Pergunta sobre uma norma que as fontes não conhecem: o modelo nem é chamado (RNF04).

Perguntado sobre "a Lei 15.432" ou "a Súmula 888", que o acervo não traz, o modelo respondia a partir de
outras fontes, como se a norma existisse. Aqui o número citado precisa aparecer em algum trecho.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_RE_NORMA = re.compile(
    r"\b(lei(?:\s+(?:complementar|federal))?|decreto(?:-lei)?|resolucao(?:\s+(?:conjunta|cmn|bcb|cvm))?|"
    r"medida\s+provisoria|mp|sumula(?:\s+vinculante)?|tema)"
    r"\s*(?:n\s*[.°]?\s*o?s?\s*\.?\s*)?(\d+(?:\.\d{3})*)"
)
_RE_NUMERO = re.compile(r"\d+(?:\.\d{3})*")
_DECISOES = ("sumula", "tema")  # numeração curta: o número solto no texto não prova nada


def _normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.lower())


def normas_citadas(texto: str) -> list[tuple[str, int]]:
    """Pares (família, número) das normas e decisões que o texto cita pelo número."""
    achados = []
    for m in _RE_NORMA.finditer(_normalizar(texto)):
        familia = m.group(1).split()[0].split("-")[0]
        achados.append(("mp" if familia == "medida" else familia, int(m.group(2).replace(".", ""))))
    return achados


class NormasConhecidas:
    def __init__(self, registros: Iterable[object]) -> None:
        self.citadas: set[tuple[str, int]] = set()
        self.numeros: set[int] = set()
        for r in registros:
            texto = " ".join(str(getattr(r, campo, None) or "") for campo in ("norma", "titulo", "texto", "ressalva"))
            self.citadas.update(normas_citadas(texto))
            self.numeros.update(int(n.replace(".", "")) for n in _RE_NUMERO.findall(texto))

    def conhece(self, familia: str, numero: int) -> bool:
        if (familia, numero) in self.citadas:
            return True
        # Listas como "Leis 8.078 e 9.099" citam o número sem repetir o nome.
        return familia not in _DECISOES and numero >= 1000 and numero in self.numeros

    def desconhecidas(self, pergunta: str, extras: NormasConhecidas | None = None) -> list[tuple[str, int]]:
        return [
            (f, n) for f, n in normas_citadas(pergunta)
            if not (self.conhece(f, n) or (extras is not None and extras.conhece(f, n)))
        ]
