"""Respostas revisadas por pessoas, para temas em que o modelo erra mesmo com a fonte certa à frente.

O texto é fixo e as fontes são trechos do acervo. Sem os trechos que sustentam a regra, o serviço se
abstém: nunca devolve o texto sem fonte nem deixa o modelo improvisar sobre o tema.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, Citacao, Resposta
from pandora_rag.retrieve.hybrid import Hit

MODELO_REVISADO = "revisada"

_PROTEGIDO = r"(?:salarios?\b(?![\s-]+minimos?)|aposentadoria|pensao|proventos|vencimentos|conta[\s-]+salario)"
_RE_PENHORA_DE_SALARIO = re.compile(
    # penhora, perto de qualquer renda protegida (inclui "benefício")
    rf"\b(?:im)?penhor\w*\b[^.?!]{{0,60}}?\b(?:{_PROTEGIDO}|beneficio)|\b(?:{_PROTEGIDO}|beneficio)[^.?!]{{0,60}}?\b(?:im)?penhor\w*|"
    # bloqueio ou retenção, perto de salário ou aposentadoria
    rf"\b(?:bloque\w+|confisc\w+|sequestr\w+|reter|retem|retiveram|retid[oa])\b[^.?!]{{0,60}}?\b{_PROTEGIDO}|"
    rf"\b{_PROTEGIDO}[^.?!]{{0,60}}?\b(?:bloque\w+|confisc\w+|sequestr\w+|retid[oa])\b|"
    # "tomar" e "pegar" só quando o objeto é a própria renda
    r"\b(?:tomar|tomam|toma|tomaram|pegar|pegam|pega|pegaram)\s+"
    rf"(?:(?:o|a|meu|minha|do|da|parte|todo|toda)\s+){{0,3}}{_PROTEGIDO}"
)
# Desconto autorizado e bloqueio do INSS por cadastro são outros assuntos.
_RE_OUTRO_ASSUNTO = re.compile(r"\bconsignad\w+|\bprova\s+de\s+vida\b")

_REGRA = (
    "A regra é que salário, aposentadoria e pensão não podem ser penhorados "
    "(Código de Processo Civil, art. 833, IV) [1].\n\n"
    "A própria lei abre duas exceções: dívida de pensão alimentícia e o que passar de 50 salários mínimos "
    "por mês (art. 833, § 2º) [2]."
)
_DECISAO = (
    "Há decisão judicial que autorizou bloquear parte do salário por outra dívida, preservando o sustento "
    "da pessoa, em um caso julgado ainda sob o código anterior [3]. Cada caso é analisado pela Justiça."
)
_ORIENTACAO = (
    "Isso trata de penhora pela Justiça. Desconto que você autorizou, como o consignado, segue outras regras.\n\n"
    "Se bloquearam seu dinheiro, procure a Defensoria Pública ou um advogado e leve os comprovantes de que "
    "é salário."
)


def _normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.lower())


def pergunta_sobre_penhora_de_salario(pergunta: str) -> bool:
    norm = _normalizar(pergunta)
    return bool(_RE_PENHORA_DE_SALARIO.search(norm)) and not _RE_OUTRO_ASSUNTO.search(norm)


def _achar(registros: Iterable, fonte: str, marca: str):
    """O registro da fonte que contém a frase que sustenta a afirmação, e onde ela começa."""
    for r in registros:
        if getattr(r, "fonte_id", "").startswith(fonte):
            inicio = r.texto.find(marca)
            if inicio >= 0:
                return r, inicio
    return None


def resposta_revisada(retriever, pergunta: str) -> Resposta | None:
    """A resposta fixa do tema, ou None quando a pergunta segue o caminho comum (busca e modelo)."""
    if not pergunta_sobre_penhora_de_salario(pergunta):
        return None
    registros = getattr(retriever, "registros", None) or []
    regra = _achar(registros, "cpc", "IV - os vencimentos")
    excecao = _achar(registros, "cpc", "§ 2º O disposto nos incisos IV")
    if regra is None or excecao is None:
        return Resposta(MENSAGEM_ABSTENCAO, True, modelo=MODELO_REVISADO)
    decisao = _achar(registros, "mj-produto-2", "tornou-se legal o bloqueio")
    achados = [a for a in (regra, excecao, decisao) if a is not None]
    paragrafos = [_REGRA, *([_DECISAO] if decisao else []), _ORIENTACAO]
    citacoes = [
        Citacao(n, r.norma, r.artigo, r.link, r.texto[inicio : inicio + 400], r.pagina, r.ressalva)
        for n, (r, inicio) in enumerate(achados, start=1)
    ]
    hits = [Hit(r, 1.0, None, None, 1.0, None, None) for r, _ in achados]
    return Resposta("\n\n".join(paragrafos), False, citacoes, hits, MODELO_REVISADO, citacao_valida=True)
