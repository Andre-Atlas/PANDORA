"""Antecipar parcelas (RF06, ficha da Patrícia): quanto de juros sai e quantos meses se ganham pagando a mais.

Duas partes: reconhecer o pedido e os valores que a pessoa citou, e a conta, que é dos motores (RNF03).
Só lê o que a pessoa escreveu. O que ela não disse, a conta não inventa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.divida import DividaAnalisada

MESES_NO_MAXIMO = 360
MAXIMO_EM_CENTAVOS = 100_000_000
POR_MES_A_MAIS_CENTAVOS = 10_000
"""A régua que mostra o efeito de cada R$ 100,00 a mais por mês, sem a pessoa ter de dizer um valor."""

_RE_ANTECIPAR = re.compile(
    r"\b(?:antecip\w+|adiant\w+)\s+(?:\w+\s+){0,3}?parcel\w+|"
    r"\bsa(?:io|ir|iria|ido)\s+d[oa]s?\s+parcelamentos?\b|\b(?:quit\w+|acab\w+\s+com)\s+(?:o\s+|d[oa]\s+)?parcelamento\b"
)
_NUMERO = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)(\s*mil\b)?"
_RE_VALOR = re.compile(rf"r\$\s*{_NUMERO}")
_RE_DE_UMA_VEZ = re.compile(
    r"\b(?:de volta|ressarc\w+|devol\w+|restitu\w+|reembols\w+|de uma (?:so )?vez|a vista|estorn\w+)\b"
)
_RE_JA_PAGA = re.compile(
    r"\b(?:pago|pagando|pagar|parcelas?|saldo|devo|devendo|fatura|limite|valor da)\s*(?:de\s+|em\s+)?$"
)


@dataclass(frozen=True)
class PedidoDeAntecipacao:
    extra_mensal_centavos: int | None
    """O que passa a sobrar por mês e iria para a parcela."""
    valor_unico_centavos: int | None
    """Um dinheiro que entra de uma vez, como um ressarcimento."""
    citados_centavos: tuple[int, ...] = ()
    """Todos os valores da mensagem, para a conta saber quais são da própria parcela."""


def pergunta_de_antecipacao(mensagem: str) -> bool:
    return bool(_RE_ANTECIPAR.search(_normalizar(mensagem)))


def pedido_de_antecipacao(mensagem: str) -> PedidoDeAntecipacao | None:
    """`None` quando a mensagem não fala em antecipar parcelas ou sair do parcelamento."""
    texto = _normalizar(mensagem)
    if not _RE_ANTECIPAR.search(texto):
        return None
    mensal: int | None = None
    unico: int | None = None
    citados: list[int] = []
    for achado in _RE_VALOR.finditer(texto):
        centavos = round(float(achado[1].replace(".", "").replace(",", ".")) * (1000 if achado[2] else 1) * 100)
        if not 0 < centavos <= MAXIMO_EM_CENTAVOS:
            continue
        citados.append(centavos)
        antes = texto[max(0, achado.start() - 30) : achado.start()]
        if _RE_JA_PAGA.search(antes):
            continue
        depois = texto[achado.end() : achado.end() + 20]
        if _RE_DE_UMA_VEZ.search(antes[-25:] + " | " + depois):
            unico = unico or centavos
        else:
            mensal = mensal or centavos
    return PedidoDeAntecipacao(mensal, unico, tuple(citados))


@dataclass(frozen=True)
class Cenario:
    meses: int | None
    """`None` quando a parcela não cobre nem os juros."""
    juros_centavos: int
    pago_centavos: int


@dataclass(frozen=True)
class Antecipacao:
    credor: str
    saldo_centavos: int
    parcela_centavos: int
    taxa_mensal_percentual: Decimal
    taxa_informada: bool
    como_esta: Cenario
    com_antecipacao: Cenario | None
    extra_mensal_centavos: int
    valor_unico_centavos: int
    a_cada_100: Cenario
    entradas: tuple[Entrada, ...]

    @property
    def juros_economizados_centavos(self) -> int | None:
        if self.com_antecipacao is None or self.como_esta.meses is None or self.com_antecipacao.meses is None:
            return None
        return self.como_esta.juros_centavos - self.com_antecipacao.juros_centavos

    @property
    def meses_a_menos(self) -> int | None:
        if self.com_antecipacao is None or self.como_esta.meses is None or self.com_antecipacao.meses is None:
            return None
        return self.como_esta.meses - self.com_antecipacao.meses


def _correr(saldo: int, taxa_mensal: Decimal, parcela: int, extra: int, unico: int) -> Cenario:
    pago = min(unico, saldo)
    saldo -= pago
    juros_total = 0
    for mes in range(1, MESES_NO_MAXIMO + 1):
        if saldo <= 0:
            return Cenario(mes - 1, juros_total, pago)
        juros = arredondar_centavos(Decimal(saldo) * taxa_mensal)
        saldo += juros
        juros_total += juros
        quanto = min(saldo, parcela + extra)
        saldo -= quanto
        pago += quanto
        if saldo <= 0:
            return Cenario(mes, juros_total, pago)
    return Cenario(None, juros_total, pago)


def escolher_divida(dividas: tuple[DividaAnalisada, ...]) -> DividaAnalisada | None:
    """A dívida parcelada mais cara: é a que mais vale antecipar."""
    candidatas = [a for a in dividas if a.divida.saldo_centavos > 0 and a.divida.parcela_mensal_centavos]
    return max(candidatas, key=lambda a: (a.taxa_mensal, a.divida.saldo_centavos), default=None)


def simular_antecipacao(analisada: DividaAnalisada, pedido: PedidoDeAntecipacao) -> Antecipacao:
    d = analisada.divida
    parcela = d.parcela_mensal_centavos or 0
    taxa_mensal = analisada.taxa_mensal
    # Um valor igual à parcela ou ao saldo é a dívida que a pessoa descreveu, não dinheiro novo.
    ja_dela = {parcela, d.saldo_centavos}
    extra = pedido.extra_mensal_centavos if pedido.extra_mensal_centavos not in ja_dela else None
    unico = pedido.valor_unico_centavos if pedido.valor_unico_centavos not in ja_dela else None
    como_esta = _correr(d.saldo_centavos, taxa_mensal, parcela, 0, 0)
    com = _correr(d.saldo_centavos, taxa_mensal, parcela, extra or 0, unico or 0) if (extra or unico) else None
    entradas = [
        Entrada("Saldo devedor", reais(d.saldo_centavos)),
        Entrada("Parcela", reais(parcela)),
        Entrada("Juros ao mês", taxa(taxa_mensal * 100, "a.m.")),
    ]
    if extra:
        entradas.append(Entrada("A mais por mês", reais(extra)))
    if unico:
        entradas.append(Entrada("Pago de uma vez", reais(unico)))
    return Antecipacao(
        credor=d.credor,
        saldo_centavos=d.saldo_centavos,
        parcela_centavos=parcela,
        taxa_mensal_percentual=(taxa_mensal * 100).quantize(Decimal("0.01")),
        taxa_informada=d.cet_anual is not None,
        como_esta=como_esta,
        com_antecipacao=com,
        extra_mensal_centavos=extra or 0,
        valor_unico_centavos=unico or 0,
        a_cada_100=_correr(d.saldo_centavos, taxa_mensal, parcela, POR_MES_A_MAIS_CENTAVOS, 0),
        entradas=tuple(entradas),
    )


def _normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.lower())
