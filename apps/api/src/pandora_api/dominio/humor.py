"""Diário de humor (RF15): como a pessoa se sentiu, sem texto livre, e a comparação com os gastos da noite.

A comparação é uma conta sobre os próprios lançamentos. Ela mostra o que aconteceu junto, não o que causou o quê.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.apostas import horario_conhecido
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.impulso import NOITE_COMECA, NOITE_TERMINA, e_compra_nao_essencial
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Transacao

MUITO_MAL, MAL, NEUTRO, BEM, MUITO_BEM = 1, 2, 3, 4, 5
NIVEIS = (MUITO_MAL, MAL, NEUTRO, BEM, MUITO_BEM)
DIA_DIFICIL = MAL
"""Um dia é difícil quando o registro mais baixo dele é "mal" ou "muito mal"."""
DIAS_MINIMOS = 3
"""Com menos dias de cada lado a comparação seria acaso."""
VIRADA_DO_DIA = 4
"""Um registro feito antes das 4h fala do dia que está acabando."""


class CausaDoHumor(StrEnum):
    TRABALHO = "trabalho"
    DINHEIRO = "dinheiro"
    FAMILIA = "familia"
    SAUDE = "saude"
    OUTRO = "outro"


class OrigemDoRegistro(StrEnum):
    TOQUE = "toque"
    VOZ = "voz"


@dataclass(frozen=True)
class RegistroDeHumor:
    id: UUID
    usuario_id: UUID
    humor: int
    registrado_em: datetime
    origem: OrigemDoRegistro = OrigemDoRegistro.TOQUE
    causa: CausaDoHumor | None = None

    @property
    def dia(self) -> date:
        return (self.registrado_em.astimezone(FUSO_DA_PESSOA) - timedelta(hours=VIRADA_DO_DIA)).date()


# --- Comparação com a noite ---------------------------------------------------


@dataclass(frozen=True)
class LadoDaComparacao:
    dias: int
    dias_com_gasto: int
    total_centavos: int
    media_centavos: int


@dataclass(frozen=True)
class ComparacaoDaNoite:
    desde: date
    ate: date
    dificeis: LadoDaComparacao
    outros: LadoDaComparacao
    causas: tuple[tuple[CausaDoHumor, int], ...]
    """O que a pessoa marcou nos dias difíceis, da mais frequente para a menos."""

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        periodo = f"{self.desde:%d/%m} a {self.ate:%d/%m}"
        return (
            Entrada("Período com registro e com hora no extrato", periodo),
            Entrada("Conta", f"compras não essenciais e apostas das {NOITE_COMECA}h à {NOITE_TERMINA}h"),
            Entrada(
                f"Dias difíceis ({self.dificeis.dias})",
                f"{reais(self.dificeis.total_centavos)} no total, em {self.dificeis.dias_com_gasto} noite(s)",
            ),
            Entrada(
                f"Outros dias ({self.outros.dias})",
                f"{reais(self.outros.total_centavos)} no total, em {self.outros.dias_com_gasto} noite(s)",
            ),
        )


@dataclass(frozen=True)
class SituacaoDaComparacao:
    comparacao: ComparacaoDaNoite | None
    dias_dificeis: int = 0
    outros_dias: int = 0
    """Quantos dias de cada tipo já dá para comparar."""


def _noite(transacao: Transacao) -> date | None:
    """O dia em que a noite começou, ou `None` fora da janela."""
    if not horario_conhecido(transacao.data_hora):
        return None
    local = transacao.data_hora.astimezone(FUSO_DA_PESSOA)
    if NOITE_TERMINA <= local.hour < NOITE_COMECA:
        return None
    return (local - timedelta(hours=NOITE_TERMINA)).date()


def comparar(
    registros: Sequence[RegistroDeHumor],
    transacoes: Sequence[Transacao],
    e_aposta: Callable[[Transacao], bool],
) -> SituacaoDaComparacao:
    """Só entram dias com registro e dentro do período em que o extrato tem hora: fora dele, "não gastou"
    seria inventado. O último dia do extrato fica de fora porque a noite dele pode não ter chegado."""
    com_hora = [t.data_hora.astimezone(FUSO_DA_PESSOA).date() for t in transacoes if horario_conhecido(t.data_hora)]
    if not com_hora:
        return SituacaoDaComparacao(None)
    desde, ate = min(com_hora), max(com_hora) - timedelta(days=1)

    pior: dict[date, int] = {}
    for r in registros:
        if desde <= r.dia <= ate:
            pior[r.dia] = min(r.humor, pior.get(r.dia, MUITO_BEM))
    gasto: dict[date, int] = {}
    for t in transacoes:
        dia = _noite(t)
        if dia in pior and t.valor_centavos < 0 and (e_compra_nao_essencial(t) or e_aposta(t)):
            gasto[dia] = gasto.get(dia, 0) - t.valor_centavos

    def lado(dias: list[date]) -> LadoDaComparacao:
        total = sum(gasto.get(d, 0) for d in dias)
        media = arredondar_centavos(Decimal(total) / len(dias)) if dias else 0
        return LadoDaComparacao(len(dias), sum(d in gasto for d in dias), total, media)

    dificeis = [d for d, humor in pior.items() if humor <= DIA_DIFICIL]
    outros = [d for d, humor in pior.items() if humor > DIA_DIFICIL]
    if len(dificeis) < DIAS_MINIMOS or len(outros) < DIAS_MINIMOS:
        return SituacaoDaComparacao(None, len(dificeis), len(outros))

    contagem: dict[CausaDoHumor, set[date]] = {}
    for r in registros:
        if r.causa and r.dia in dificeis and r.humor <= DIA_DIFICIL:
            contagem.setdefault(r.causa, set()).add(r.dia)
    causas = tuple(sorted(((c, len(d)) for c, d in contagem.items()), key=lambda i: (-i[1], i[0])))
    comparacao = ComparacaoDaNoite(min(pior), max(pior), lado(dificeis), lado(outros), causas)
    return SituacaoDaComparacao(comparacao, len(dificeis), len(outros))


# --- Sugestão a partir da fala -------------------------------------------------

_NEGACOES = {"nao", "nunca", "nem", "sem"}
_INTENSIFICADORES = {"muito", "muita", "super", "bem", "tao", "extremamente", "bastante", "demais"}
_ENTRE_A_NEGACAO = _INTENSIFICADORES | set(
    "estou to tou estava tava estive fiquei fico ando foi e era esta ta me sinto senti sentindo um uma o a "
    "dia semana noite pouco nada mais la assim tudo hoje".split()
)
"""Palavras que podem ficar entre a negação e o sentimento ("não foi um dia ruim")."""
_PALAVRAS = {
    MUITO_MAL: "pessimo pessima horrivel arrasado arrasada desesperado desesperada esgotado esgotada no_limite "
    "um_lixo acabado acabada",
    MAL: "mal ruim triste estressado estressada estresse estressante ansioso ansiosa ansiedade cansado cansada "
    "irritado irritada nervoso nervosa preocupado preocupada pesado dificil frustrado frustrada chateado "
    "chateada com_raiva sobrecarregado sobrecarregada puxado",
    NEUTRO: "mais_ou_menos normal ok regular",
    BEM: "bem bom boa tranquilo tranquila calmo calma aliviado aliviada de_boa melhor leve",
    MUITO_BEM: "otimo otima feliz maravilhoso maravilhosa excelente animado animada",
}
_LEXICO = {palavra: nivel for nivel, texto in _PALAVRAS.items() for palavra in texto.split()}
_EXPRESSOES = ("mais ou menos", "no limite", "um lixo", "com raiva", "de boa")
_IGNORADAS = re.compile(r"\b(?:bom dia|boa tarde|boa noite|por conta d[aeo]s?)\b")
_CAUSAS = {
    CausaDoHumor.TRABALHO: "trabalho chefe emprego servico cliente clientes expediente plantao",
    CausaDoHumor.DINHEIRO: "dinheiro conta contas divida dividas boleto cartao aluguel salario grana",
    CausaDoHumor.FAMILIA: "familia filho filha filhos mae pai marido esposa casamento namorado namorada",
    CausaDoHumor.SAUDE: "saude doente dor medico hospital insonia remedio",
}
_CAUSA_DA_PALAVRA = {palavra: causa for causa, texto in _CAUSAS.items() for palavra in texto.split()}


def _frases(texto: str) -> list[list[str]]:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    limpo = _IGNORADAS.sub(" ", sem_acento.lower())
    for expressao in _EXPRESSOES:
        limpo = re.sub(rf"\b{expressao}\b", expressao.replace(" ", "_"), limpo)
    return [re.findall(r"[a-z_]+", parte) for parte in re.split(r"[.,;!?]|\bmas\b|\bporem\b", limpo)]


def _negada(antes: list[str]) -> bool:
    """Há negação antes, sem outra ideia no meio: em "não dormi e estou cansado", o cansaço não é negado."""
    for palavra in reversed(antes):
        if palavra in _NEGACOES:
            return True
        if palavra not in _ENTRE_A_NEGACAO:
            return False
    return False


def _niveis(palavras: list[str]) -> list[int]:
    achados = []
    for i, palavra in enumerate(palavras):
        nivel = _LEXICO.get(palavra)
        seguinte = palavras[i + 1] if i + 1 < len(palavras) else None
        # Em "bem cansado" o "bem" só reforça o que vem depois.
        if nivel is None or (palavra in _INTENSIFICADORES and seguinte in _LEXICO):
            continue
        antes = palavras[:i]
        if _negada(antes):
            if nivel == NEUTRO:
                continue
            nivel = MAL if nivel > NEUTRO else NEUTRO
        # "Bem melhor" compara com antes: continua "bem", não vira "muito bem".
        elif palavra != "melhor" and ((antes and antes[-1] in _INTENSIFICADORES) or seguinte == "demais"):
            nivel = {MAL: MUITO_MAL, BEM: MUITO_BEM}.get(nivel, nivel)
        achados.append(nivel)
    return achados


def sugerir_humor(texto: str) -> tuple[int | None, CausaDoHumor | None]:
    """Um palpite para a pessoa confirmar. Com sinais mistos, fica o mais baixo; sem sinal, `None`."""
    frases = _frases(texto)
    niveis = [n for palavras in frases for n in _niveis(palavras)]
    causa = next((_CAUSA_DA_PALAVRA[p] for palavras in frases for p in palavras if p in _CAUSA_DA_PALAVRA), None)
    return (min(niveis) if niveis else None), causa
