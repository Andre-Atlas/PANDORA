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

_MORADIA = r"(?:casa(?!\s+(?:de|das|loterica)\b)|imovel|apartamento|moradia)"
_ARTIGOS = r"(?:(?:o|a|meu|minha|nosso|nossa|do|da|ate)\s+){0,3}"
# Com "penhorar", só a moradia da própria pessoa: perguntas de estudo sobre a lei seguem para a busca.
_DA_PESSOA = (
    rf"(?:(?:minha|meu|nossa|nosso)\s+(?:propri[oa]\s+)?{_MORADIA}\b|"
    rf"\b{_MORADIA}\s+(?:propri[oa]\b|onde\s+(?:\w+\s+)?mor\w+))"
)
_RE_PENHORA_DE_CASA = re.compile(
    rf"\b(?:im)?penhor\w*\b[^.?!]{{0,60}}?{_DA_PESSOA}|{_DA_PESSOA}[^.?!]{{0,60}}?\b(?:im)?penhor\w*|"
    # "tomar", "perder" e "leiloar" só quando o objeto é a própria moradia (ou ela vem depois da renda)
    r"\b(?:tomar|tomam|toma|tomaram|pegar|pegam|pega|pegaram|perder|perco|leiloar|leiloam|leiloaram)\s+"
    rf"(?:{_ARTIGOS}{_PROTEGIDO}\s+(?:ou|e|nem)\s+)?{_ARTIGOS}{_MORADIA}\b|"
    rf"\b{_MORADIA}\b[^.?!]{{0,40}}?\b(?:tomad[oa]|leiload[oa]|a\s+leilao)\b"
)
# Despejo é outra regra, e quem tem mais de um imóvel precisa de outro artigo da lei.
_RE_OUTRO_CASO_DE_CASA = re.compile(
    r"\balug\w+|\bdespej\w+|\binquilin\w+|\bmais\s+de\s+uma?\b|\b(?:dois|varios)\s+imoveis\b|\bduas\s+casas\b"
)
_FRASES = re.compile(r"[.?!;]+")
# "Súmula 123", "Tema nº 1.230": o texto fixo não confere a decisão citada, então não responde por ela.
_RE_DECISAO_CITADA = re.compile(r"\b(sumula|enunciado|tema)(?:\s+vinculante)?\s*(?:n\s*\.?\s*o?\s*\.?\s*)?(\d+(?:\.\d{3})*)")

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
_CASA = (
    "A casa própria onde a família mora {tambem}não pode ser penhorada para pagar dívida "
    "(Lei 8.009/1990, art. 1º) [{n}]."
)
_EXCECOES_DA_CASA = (
    "A lei abre exceções: o financiamento usado para comprar ou construir o imóvel; pensão alimentícia; "
    "impostos, taxas e contribuições do próprio imóvel; hipoteca da casa dada como garantia; fiança em contrato "
    "de aluguel; e imóvel comprado com dinheiro de crime ou cobrança de condenação criminal (art. 3º) [{n}]."
)
_ANTES_DA_GARANTIA = "Antes de dar a casa como garantia de um empréstimo, procure a Defensoria Pública."
_ORIENTACAO_COM_CASA = (
    "Isso trata de penhora pela Justiça. Desconto que você autorizou, como o consignado, segue outras regras. "
    f"{_ANTES_DA_GARANTIA}\n\n"
    "Se bloquearam seu dinheiro ou citaram a sua casa em um processo, procure a Defensoria Pública ou um advogado."
)
_ORIENTACAO_DA_CASA = (
    f"Isso trata de penhora pela Justiça. {_ANTES_DA_GARANTIA}\n\n"
    "Se citaram a sua casa em um processo, procure a Defensoria Pública ou um advogado."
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
    """Vale frase a frase: citar o consignado numa frase não esconde a pergunta feita em outra."""
    return any(
        _RE_PENHORA_DE_SALARIO.search(f) and (not _RE_OUTRO_ASSUNTO.search(f) or _pergunta_da_casa(f))
        for f in _FRASES.split(_normalizar(pergunta))
    )


def pergunta_sobre_penhora_de_casa(pergunta: str) -> bool:
    return any(_pergunta_da_casa(f) for f in _FRASES.split(_normalizar(pergunta)))


def _pergunta_da_casa(frase: str) -> bool:
    return bool(_RE_PENHORA_DE_CASA.search(frase)) and not _RE_OUTRO_CASO_DE_CASA.search(frase)


def _achar(registros: Iterable, fonte: str, marca: str):
    """O registro da fonte que contém a frase que sustenta a afirmação, e onde ela começa."""
    for r in registros:
        if getattr(r, "fonte_id", "").startswith(fonte):
            inicio = r.texto.find(marca)
            if inicio >= 0:
                return r, inicio
    return None


def _decisao_fora_do_acervo(registros: Iterable, pergunta: str) -> bool | None:
    """None se a pergunta não cita decisão numerada; True se cita uma que não está no acervo."""
    citadas = _RE_DECISAO_CITADA.findall(_normalizar(pergunta))
    if not citadas:
        return None
    textos = [_normalizar(getattr(r, "texto", "")) for r in registros]
    return not all(
        any(t == tipo and n == numero for texto in textos for t, n in _RE_DECISAO_CITADA.findall(texto))
        for tipo, numero in citadas
    )


def resposta_revisada(retriever, pergunta: str) -> Resposta | None:
    """A resposta fixa do tema, ou None quando a pergunta segue o caminho comum (busca e modelo)."""
    salario = pergunta_sobre_penhora_de_salario(pergunta)
    casa = pergunta_sobre_penhora_de_casa(pergunta)
    if not salario and not casa:
        return None
    registros = getattr(retriever, "registros", None) or []
    citada = _decisao_fora_do_acervo(registros, pergunta)
    if citada is not None:
        # Fora do acervo: não há como confirmar. No acervo: a busca responde sobre ela.
        return Resposta(MENSAGEM_ABSTENCAO, True, modelo=MODELO_REVISADO) if citada else None
    achados: list = []
    paragrafos: list[str] = []
    if salario:
        regra = _achar(registros, "cpc", "IV - os vencimentos")
        excecao = _achar(registros, "cpc", "§ 2º O disposto nos incisos IV")
        if regra is None or excecao is None:
            return Resposta(MENSAGEM_ABSTENCAO, True, modelo=MODELO_REVISADO)
        decisao = _achar(registros, "mj-produto-2", "tornou-se legal o bloqueio")
        achados += [a for a in (regra, excecao, decisao) if a is not None]
        paragrafos += [_REGRA, *([_DECISAO] if decisao else [])]
    if casa:
        protecao = _achar(registros, "lei-8009", "Art. 1º O imóvel residencial")
        ressalvas = _achar(registros, "lei-8009", "Art. 3º A impenhorabilidade")
        if protecao is None or ressalvas is None:
            return Resposta(MENSAGEM_ABSTENCAO, True, modelo=MODELO_REVISADO)
        n = len(achados) + 1
        achados += [protecao, ressalvas]
        paragrafos += [_CASA.format(tambem="também " if salario else "", n=n), _EXCECOES_DA_CASA.format(n=n + 1)]
    if salario:
        paragrafos.append(_ORIENTACAO_COM_CASA if casa else _ORIENTACAO)
    else:
        paragrafos.append(_ORIENTACAO_DA_CASA)
    citacoes = [
        Citacao(n, r.norma, r.artigo, r.link, r.texto[inicio : inicio + 400], r.pagina, r.ressalva)
        for n, (r, inicio) in enumerate(achados, start=1)
    ]
    hits = [Hit(r, 1.0, None, None, 1.0, None, None) for r, _ in achados]
    return Resposta("\n\n".join(paragrafos), False, citacoes, hits, MODELO_REVISADO, citacao_valida=True)
