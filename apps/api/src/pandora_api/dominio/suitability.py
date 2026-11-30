"""Perfil de investidor educacional (RF14), inspirado nos critérios da Res. CVM 30/2021:
objetivos, situação financeira e conhecimento. Serve para a pessoa aprender; não recomenda produto.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.reserva import AVISO_EDUCATIVO

VERSAO = "2026-11"


@dataclass(frozen=True)
class Opcao:
    id: str
    texto: str
    pontos: int
    trava: str | None = None
    """Se escolhida, o perfil fica conservador por este motivo, qualquer que seja a soma."""


@dataclass(frozen=True)
class Pergunta:
    id: str
    dimensao: str
    enunciado: str
    opcoes: tuple[Opcao, ...]


SEM_RESERVA = "Ainda não há reserva de emergência: antes de pensar em risco, o passo é montar a reserva."
DIVIDA_CARA = "Há dívida em aberto com juros altos: quitar costuma render mais do que qualquer aplicação."
PRAZO_CURTO = "O dinheiro pode ser preciso em menos de um ano."

PERGUNTAS = (
    Pergunta(
        "objetivo",
        "objetivos",
        "Para que é este dinheiro?",
        (
            Opcao("emergencia", "Para imprevistos", 0),
            Opcao("meta", "Uma meta com data marcada", 1),
            Opcao("longo_prazo", "O futuro distante, como a aposentadoria", 3),
        ),
    ),
    Pergunta(
        "prazo",
        "objetivos",
        "Quando você pode precisar dele?",
        (
            Opcao("menos_1_ano", "Em menos de 1 ano", 0, PRAZO_CURTO),
            Opcao("1_a_5_anos", "Entre 1 e 5 anos", 2),
            Opcao("mais_5_anos", "Daqui a mais de 5 anos", 3),
        ),
    ),
    Pergunta(
        "reserva",
        "situação financeira",
        "Quanto dos seus gastos essenciais você já tem guardado?",
        (
            Opcao("nada", "Menos de 1 mês", 0, SEM_RESERVA),
            Opcao("parcial", "De 1 a 6 meses", 1),
            Opcao("completa", "6 meses ou mais", 3),
        ),
    ),
    Pergunta(
        "dividas",
        "situação financeira",
        "Como estão suas dívidas?",
        (
            Opcao("caras", "Tenho cartão, cheque especial ou atraso", 0, DIVIDA_CARA),
            Opcao("controladas", "Só parcelas em dia que cabem no mês", 1),
            Opcao("nenhuma", "Não tenho dívidas", 2),
        ),
    ),
    Pergunta(
        "conhecimento",
        "conhecimento",
        "O que você já conhece de investimentos?",
        (
            Opcao("nada", "Quase nada", 0),
            Opcao("renda_fixa", "Poupança, CDB ou Tesouro", 1),
            Opcao("variado", "Também ações e fundos, e entendo que podem cair", 3),
        ),
    ),
    Pergunta(
        "oscilacao",
        "tolerância a risco",
        "Se o valor caísse 10% em um mês, o que você faria?",
        (
            Opcao("sairia", "Tiraria tudo", 0),
            Opcao("esperaria", "Esperaria se recuperar", 2),
            Opcao("aportaria", "Colocaria mais, sabendo do risco", 3),
        ),
    ),
)


class PerfilDeInvestidor(StrEnum):
    CONSERVADOR = "conservador"
    MODERADO = "moderado"
    ARROJADO = "arrojado"


EXPLICACOES = {
    PerfilDeInvestidor.CONSERVADOR: (
        "Prioridade para segurança e acesso rápido ao dinheiro. Vale estudar reserva de emergência, "
        "liquidez, Tesouro Nacional e a cobertura do FGC."
    ),
    PerfilDeInvestidor.MODERADO: (
        "Aceita alguma oscilação em parte do dinheiro de prazo mais longo. Vale estudar a diferença entre "
        "renda fixa e variável, prazos e diversificação."
    ),
    PerfilDeInvestidor.ARROJADO: (
        "Aceita oscilações maiores pensando no longo prazo, com a reserva já montada. Vale estudar risco, "
        "diversificação e custos antes de qualquer decisão."
    ),
}


@dataclass(frozen=True)
class ResultadoSuitability:
    usuario_id: UUID
    perfil: PerfilDeInvestidor
    pontos: int
    respostas: Mapping[str, str]
    motivos: tuple[str, ...]
    versao: str
    respondido_em: datetime

    @property
    def explicacao(self) -> str:
        return EXPLICACOES[self.perfil]

    @property
    def aviso(self) -> str:
        return AVISO_EDUCATIVO


def avaliar(usuario_id: UUID, respostas: Mapping[str, str], agora: datetime) -> ResultadoSuitability:
    """Exige uma resposta válida para cada pergunta. Levanta `ValueError` explicando o que faltou."""
    desconhecidas = set(respostas) - {p.id for p in PERGUNTAS}
    if desconhecidas:
        raise ValueError(f"Pergunta desconhecida: {', '.join(sorted(desconhecidas))}.")
    pontos, motivos = 0, []
    for pergunta in PERGUNTAS:
        escolhida = next((o for o in pergunta.opcoes if o.id == respostas.get(pergunta.id)), None)
        if escolhida is None:
            raise ValueError(f"Responda à pergunta “{pergunta.enunciado}” com uma das opções.")
        pontos += escolhida.pontos
        if escolhida.trava:
            motivos.append(escolhida.trava)
    if motivos or pontos <= 6:
        perfil = PerfilDeInvestidor.CONSERVADOR
    elif pontos <= 12:
        perfil = PerfilDeInvestidor.MODERADO
    else:
        perfil = PerfilDeInvestidor.ARROJADO
    return ResultadoSuitability(usuario_id, perfil, pontos, dict(respostas), tuple(motivos), VERSAO, agora)
