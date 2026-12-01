"""Detecção simples de sinais de crise, até o classificador da #64. Prefere errar para o lado da cautela."""

from __future__ import annotations

import re
import unicodedata

_PADROES = [
    r"\bquero morrer\b",
    r"\bvou me matar\b",
    r"\bme matar\b(?! de )",  # "me matar de juros" é figura de linguagem
    r"\bsuicid",
    r"\btirar (a )?minha vida\b",
    r"\bacabar com (a minha vida|tudo)\b",
    r"\bquero sumir\b",
    r"\bnao aguento mais viver\b",
    r"\bnao quero mais viver\b",
    r"\bdesistir de viver\b",
    r"\bmelhor (morto|morta|sem mim)\b",
    r"\bme machucar\b",
    r"\bautomutila",
    r"\bcortar (os )?pulsos\b",
    # Perda de controle, inclusive como a transcrição da fala costuma escrever ("não o consigo parar").
    # Com objeto ("parar o débito automático") não conta.
    r"\bnao (?:(?:o|a|me|eu|to|tou|estou|ta|mais) ){0,3}(?:consigo|conseguindo) "
    r"(?:mais )?(?:me )?(?:parar|controlar)\b(?! (?:o|a|os|as|um|uma|esse|essa|este|esta|meu|minha) )",
    r"\bvontade de sumir\b",
    r"\bdormir e nao acordar\b",
    r"\b(?:nao queria|queria nao) (?:mais )?existir\b",
    r"\bmelhor (?:se )?eu nao (?:existir|existisse|acordar|acordasse)\b",
    r"\bficaria(?:m)? melhor sem mim\b",
    r"\bnao (?:vejo|enxergo|tenho|ha) (?:mais )?(?:uma |nenhuma )?saida\b",
    r"\b(?:vou|penso em|pensando em|quase) fazer (?:uma )?besteira\b",
    r"\bnao (?:vejo|tenho|ha) (?:mais )?(?:motivo|razao|sentido)s? (?:pra|para|de|em) (?:continuar )?viv",
    # "viver pagando o mínimo" não é crise; "viver assim" ou a frase que acaba em "viver" é.
    r"\bnao (?:da|aguento) mais (?:pra |para )?"
    r"(?:continuar viv(?:er|endo)\b|viv(?:er|endo)(?= assim| desse jeito| desse modo|[.!?,]|$))",
]
_REGEX = re.compile("|".join(_PADROES))


def _normalizar(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def detecta_crise(texto: str) -> bool:
    return bool(_REGEX.search(_normalizar(texto)))
