"""Reconhece, numa mensagem, o pedido de "quanto vai virar": valores e prazos para o simulador (RF14).

Só lê o que a pessoa escreveu ou falou. A conta é do simulador, com as séries do Banco Central (RNF03).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

PRAZOS_PADRAO = (12, 24)
MAXIMO_DE_PRAZOS = 3
MAXIMO_DE_MESES = 360
MAXIMO_EM_CENTAVOS = 100_000_000
"""O mesmo teto do aporte em `POST /reserva/simulacao`."""

_RE_FALA_DE_JUNTAR = re.compile(
    r"\b(?:simul\w+|vir(?:a|ar|am|ao|aria|arao)|rend(?:e|em|er|era|eria|erao|endo)|"
    r"(?:guard|junt|poup|aplic|econom|deposit)(?:o|a|ar|ando|ei|asse|arem)|"
    r"invest(?:o|e|ir|indo|isse)|acumul\w+)\b"
)
_RE_DIVIDA = re.compile(
    r"\b(?:dividas?|devo|devendo|parcel\w+|emprestimos?|cartao|cartoes|fatura\w*|financiamento\w*|rotativo|"
    r"consignado\w*|cheque especial|multa|atrasad\w+|boletos?)\b"
)
_NUMERO = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)(\s*mil\b)?"
_RE_VALOR = re.compile(rf"r\$\s*{_NUMERO}|{_NUMERO}\s*(?=reais\b|(?:por|ao|a cada|todo) mes\b|mensa)")
_RE_TODO_MES = re.compile(r"\b(?:por mes|ao mes|a cada mes|todo mes|todos os meses|mensal(?:mente)?|mensais)\b")
_RE_LOGO_TODO_MES = re.compile(rf"^\s*(?:reais\s+)?(?:{_RE_TODO_MES.pattern[2:-2]})")
_POR_EXTENSO = {"um": "1", "uma": "1", "dois": "2", "duas": "2", "tres": "3", "cinco": "5", "dez": "10"}
_RE_EXTENSO = re.compile(rf"\b({'|'.join(_POR_EXTENSO)})\b(?=(?:\s*(?:,|e|ou)\s*\w+)*\s+(?:anos?|mes(?:es)?)\b)")
_RE_ANOS_E_MESES = re.compile(r"\b(\d{1,2}) anos? e (\d{1,2}) mes(?:es)?\b")
_RE_PRAZOS = re.compile(r"\b(\d{1,3}(?:\s*(?:,|e|ou)\s*\d{1,3})*)\s*(anos?|mes(?:es)?)\b")


@dataclass(frozen=True)
class PedidoDeSimulacao:
    aporte_mensal_centavos: int
    valor_inicial_centavos: int
    prazos_em_meses: tuple[int, ...]


def pedido_de_simulacao(mensagem: str) -> PedidoDeSimulacao | None:
    """`None` quando a mensagem não pede uma projeção de dinheiro guardado."""
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", mensagem) if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", sem_acentos.lower())
    if not _RE_FALA_DE_JUNTAR.search(texto) or _RE_DIVIDA.search(texto):
        return None

    valores: list[tuple[int, bool]] = []  # (centavos, é por mês)
    for achado in _RE_VALOR.finditer(texto):
        numero, mil = (achado[1], achado[2]) if achado[1] else (achado[3], achado[4])
        centavos = round(float(numero.replace(".", "").replace(",", ".")) * (1000 if mil else 1) * 100)
        if 0 < centavos <= MAXIMO_EM_CENTAVOS:
            valores.append((centavos, bool(_RE_LOGO_TODO_MES.match(texto[achado.end() :]))))
    if not valores:
        return None
    # Um valor só, com "todo mês" em outro ponto da frase, é o aporte.
    if len(valores) == 1 and _RE_TODO_MES.search(texto):
        valores = [(valores[0][0], True)]
    aporte = next((v for v, por_mes in valores if por_mes), 0)
    inicial = next((v for v, por_mes in valores if not por_mes), 0)
    return PedidoDeSimulacao(aporte, inicial, _prazos(texto))


def _prazos(texto: str) -> tuple[int, ...]:
    texto = _RE_EXTENSO.sub(lambda m: _POR_EXTENSO[m[1]], texto)
    achados = [int(m[1]) * 12 + int(m[2]) for m in _RE_ANOS_E_MESES.finditer(texto)]
    texto = _RE_ANOS_E_MESES.sub(" ", texto)
    for m in _RE_PRAZOS.finditer(texto):
        vezes = 12 if m[2].startswith("ano") else 1
        achados += [int(n) * vezes for n in re.findall(r"\d+", m[1])]
    validos = sorted({n for n in achados if 1 <= n <= MAXIMO_DE_MESES})
    return tuple(validos[:MAXIMO_DE_PRAZOS]) or PRAZOS_PADRAO
