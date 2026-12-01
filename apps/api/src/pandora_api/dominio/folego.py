"""Quantos meses o dinheiro dura sem salário (RF13; ficha da Fernanda, caso 2).

Caixa, seguro-desemprego e despesas essenciais, mês a mês. Os cortes são os que a pessoa informa: o app
não inventa preço de plano de saúde nem de nada.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.seguro_desemprego import SeguroNoExtrato

TETO_DE_MESES = 120
MAXIMO_DE_PARCELAS = 12
MAXIMO_DE_AJUSTES = 12


@dataclass(frozen=True)
class PontoDePartida:
    """O que o app já sabe, para a pessoa confirmar. `None` é "não sei"."""

    caixa_centavos: int | None
    essencial_centavos: int | None
    seguro: SeguroNoExtrato | None

    def situacao(self) -> Situacao | None:
        """Só quando há o dinheiro e o custo do mês. Sem saber quantas parcelas faltam, o seguro fica de fora."""
        if self.caixa_centavos is None or not self.essencial_centavos:
            return None
        if self.seguro is None or not self.seguro.restantes:
            return Situacao(self.caixa_centavos, self.essencial_centavos)
        return Situacao(
            self.caixa_centavos, self.essencial_centavos, self.seguro.parcela_centavos, self.seguro.restantes
        )


@dataclass(frozen=True)
class Ajuste:
    descricao: str
    economia_centavos: int


@dataclass(frozen=True)
class Situacao:
    """O ponto de partida: o que há, o que ainda entra e o que sai por mês."""

    caixa_centavos: int
    essencial_centavos: int
    parcela_do_seguro_centavos: int = 0
    parcelas_do_seguro: int = 0

    def conferir(self) -> None:
        if self.essencial_centavos <= 0:
            raise RespostaInvalida("Informe quanto custa um mês das despesas essenciais.")
        if self.caixa_centavos < 0 or self.parcela_do_seguro_centavos < 0:
            raise RespostaInvalida("Os valores não podem ser negativos.")
        if not 0 <= self.parcelas_do_seguro <= MAXIMO_DE_PARCELAS:
            raise RespostaInvalida(f"As parcelas que faltam vão de 0 a {MAXIMO_DE_PARCELAS}.")


@dataclass(frozen=True)
class MesDoFolego:
    numero: int
    """1 é o primeiro mês a partir de agora."""
    entra_centavos: int
    sai_centavos: int
    sobra_no_fim_centavos: int
    """Zero no mês em que o dinheiro acaba."""


@dataclass(frozen=True)
class Folego:
    situacao: Situacao
    ajustes: tuple[Ajuste, ...]
    essencial_com_ajustes_centavos: int
    meses: Decimal
    """Sem cortes, com uma casa."""
    meses_com_ajustes: Decimal | None
    passa_do_teto: bool
    reavaliar_no_mes: int | None
    """O primeiro mês sem seguro-desemprego, se o dinheiro chegar até ele."""
    sai_do_guardado_antes_centavos: int
    """Por mês, enquanto há seguro."""
    sai_do_guardado_depois_centavos: int
    linha: tuple[MesDoFolego, ...]

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        s = self.situacao
        seguro = (
            f"{s.parcelas_do_seguro} de {reais(s.parcela_do_seguro_centavos)}"
            if s.parcelas_do_seguro and s.parcela_do_seguro_centavos
            else "nenhuma"
        )
        entradas = [
            Entrada("Dinheiro disponível hoje", reais(s.caixa_centavos)),
            Entrada("Parcelas de seguro-desemprego que faltam", seguro),
            Entrada("Despesas essenciais por mês", reais(s.essencial_centavos)),
        ]
        entradas += [Entrada(f"Ajuste: {a.descricao}", f"−{reais(a.economia_centavos)}") for a in self.ajustes]
        entradas.append(Entrada("Fôlego = mês a mês, o que há mais o que entra, menos o essencial", f"{self.meses}"))
        return tuple(entradas)


def meses_de_folego(s: Situacao) -> tuple[Decimal, bool]:
    """Quantos meses inteiros, mais a fração do último, o dinheiro paga o essencial."""
    saldo = s.caixa_centavos
    for mes in range(1, TETO_DE_MESES + 1):
        entra = s.parcela_do_seguro_centavos if mes <= s.parcelas_do_seguro else 0
        if saldo + entra < s.essencial_centavos:
            total = Decimal(mes - 1) + Decimal(saldo + entra) / s.essencial_centavos
            return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), False
        saldo += entra - s.essencial_centavos
    return Decimal(TETO_DE_MESES), True


def _linha(s: Situacao) -> tuple[MesDoFolego, ...]:
    linha, saldo = [], s.caixa_centavos
    for mes in range(1, TETO_DE_MESES + 1):
        entra = s.parcela_do_seguro_centavos if mes <= s.parcelas_do_seguro else 0
        saldo = saldo + entra - s.essencial_centavos
        linha.append(MesDoFolego(mes, entra, s.essencial_centavos, max(0, saldo)))
        if saldo < 0:
            break
    return tuple(linha[:36])


def calcular(situacao: Situacao, ajustes: Sequence[Ajuste] = ()) -> Folego:
    situacao.conferir()
    if len(ajustes) > MAXIMO_DE_AJUSTES:
        raise RespostaInvalida(f"Use até {MAXIMO_DE_AJUSTES} ajustes.")
    if any(a.economia_centavos <= 0 for a in ajustes):
        raise RespostaInvalida("Cada ajuste precisa economizar algum valor.")
    corte = sum(a.economia_centavos for a in ajustes)
    if corte >= situacao.essencial_centavos:
        raise RespostaInvalida("Os ajustes somam mais que a despesa essencial inteira. Confira os valores.")
    meses, passa = meses_de_folego(situacao)
    com_ajustes = None
    essencial = situacao.essencial_centavos - corte
    if ajustes:
        ajustada = Situacao(
            situacao.caixa_centavos, essencial, situacao.parcela_do_seguro_centavos, situacao.parcelas_do_seguro
        )
        com_ajustes, passa_com = meses_de_folego(ajustada)
        passa = passa or passa_com
    tem_seguro = situacao.parcelas_do_seguro > 0 and situacao.parcela_do_seguro_centavos > 0
    reavaliar = situacao.parcelas_do_seguro + 1 if tem_seguro and meses > situacao.parcelas_do_seguro else None
    durante = situacao.essencial_centavos - (situacao.parcela_do_seguro_centavos if tem_seguro else 0)
    return Folego(
        situacao,
        tuple(ajustes),
        essencial,
        meses,
        com_ajustes,
        passa,
        reavaliar,
        max(0, durante),
        situacao.essencial_centavos,
        _linha(situacao),
    )


_QUANTO_TEMPO = re.compile(
    r"\bquant[oa]s?\s+(?:meses|tempo)\b|\bate\s+quando\b|\bquanto\s+(?:meu\s+)?dinheiro\s+dura\b"
)
_SEM_SALARIO = re.compile(
    r"\bsem\s+(?:um\s+)?(?:emprego|trabalh\w+|salario|renda)\b|\bdesempregad[oa]\b|\bdemiti\w+|\bdemiss\w+|\brescisao\b"
)


def pergunta_de_folego(mensagem: str) -> bool:
    """ "Quantos meses eu aguento sem emprego?" """
    normalizada = "".join(
        c for c in unicodedata.normalize("NFD", mensagem.lower()) if not unicodedata.combining(c)
    )
    return bool(_QUANTO_TEMPO.search(normalizada) and _SEM_SALARIO.search(normalizada))
