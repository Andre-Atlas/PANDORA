"""Checagem depois da geração: cada frase que cita `[n]` precisa estar apoiada no trecho `n`.

O juiz é o reranker que a busca já carregou (bge-reranker-v2-m3): ele dá a chance de o trecho responder à
frase, de 0 a 1. Frase com citação cuja melhor nota entre os trechos citados fica abaixo do limiar sai da
resposta; frase sem citação (abertura, encaminhamento ao Procon) fica como está. Se não sobra nenhuma frase
com fonte, a resposta vira abstenção.

O limiar foi escolhido no dev (`evals/homologacao/checagem_limiar.py`), não no golden.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from pandora_rag.generate.answer import RE_CITACAO

LIMIAR_APOIO = 0.05
# Fim de frase: ponto, exclamação ou interrogação seguidos de espaço, depois das citações que fecham a frase.
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])(?:\s*(?:\[\d+\])+)?\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ\"“(])")
_NUMERO_DE_ARTIGO = re.compile(r"(?:art|n|inc|§)\.\s*$", re.IGNORECASE)

Pontuar = Callable[[str, list[str]], list[float]]


@dataclass
class Checagem:
    texto: str
    retiradas: list[str] = field(default_factory=list)
    notas: list[float] = field(default_factory=list)


def frases(texto: str) -> list[str]:
    """Divide sem quebrar "Art. 49" nem "R$ 1.000,00", e mantém as citações com a frase que fecham."""
    partes: list[str] = []
    inicio = 0
    for m in _FIM_DE_FRASE.finditer(texto):
        trecho = texto[inicio : m.end()].rstrip()
        if _NUMERO_DE_ARTIGO.search(texto[inicio : m.start()]):
            continue  # "Art. 49": o ponto é de abreviação
        if trecho:
            partes.append(trecho)
        inicio = m.end()
    resto = texto[inicio:].strip()
    if resto:
        partes.append(resto)
    # citação solta no começo da frase seguinte pertence à anterior
    for i in range(1, len(partes)):
        m = re.match(r"^((?:\[\d+\])+)\s*", partes[i])
        if m:
            partes[i - 1] += m.group(1)
            partes[i] = partes[i][m.end():]
    return [p for p in partes if p.strip()]


def conferir(texto: str, trechos: list[str], pontuar: Pontuar, limiar: float = LIMIAR_APOIO) -> Checagem:
    """`trechos[n-1]` é o texto da fonte `[n]`; `pontuar(frase, textos)` devolve uma nota por texto."""
    mantidas: list[str] = []
    retiradas: list[str] = []
    notas: list[float] = []
    for frase in frases(texto):
        numeros = sorted({int(n) for n in RE_CITACAO.findall(frase) if 1 <= int(n) <= len(trechos)})
        if not numeros:
            mantidas.append(frase)
            continue
        limpa = RE_CITACAO.sub("", frase).strip()
        nota = max(pontuar(limpa, [trechos[n - 1] for n in numeros]))
        notas.append(nota)
        (mantidas if nota >= limiar else retiradas).append(frase)
    return Checagem(" ".join(mantidas).strip(), retiradas, notas)
