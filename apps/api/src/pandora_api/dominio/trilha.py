from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pandora_api.dominio.citacao import Citacao

N_OPCOES = 5
"""Toda pergunta tem cinco alternativas e uma só certa."""


@dataclass(frozen=True)
class Opcao:
    texto: str
    explicacao: str
    """Por que esta alternativa está certa ou errada. Vai junto com a pergunta e só aparece depois da resposta."""


@dataclass(frozen=True)
class Pergunta:
    enunciado: str
    opcoes: tuple[Opcao, ...]
    certa: int
    feedback: str
    citacoes: tuple[int, ...]


@dataclass(frozen=True)
class Licao:
    id: str
    titulo: str
    explicacao: str
    citacoes_explicacao: tuple[int, ...]
    fontes: tuple[Citacao, ...]
    perguntas: tuple[Pergunta, ...]


@dataclass(frozen=True)
class Etapa:
    """Um degrau do caminho. A posição (x, lado) e o emblema vêm do desenho da trilha."""

    id: str
    n: int
    t: str
    x: int
    lado: str
    marco: str | None
    emblema: str
    licao: Licao


@dataclass(frozen=True)
class Tema:
    """Assunto de uma lição gerada no "Aprender mais". Nada aqui é da pessoa: busca e guia são genéricos."""

    id: str
    titulo: str
    busca: str
    guia: str
    emblema: str
    sinais: frozenset[str] = frozenset()
    """Sinais dos dados da pessoa que tornam o tema mais útil para ela (ver `SINAIS`)."""


@dataclass(frozen=True)
class CicloDeTrilha:
    """Uma rodada de lições novas pedida pela pessoa. Ciclos só se acumulam: nenhum apaga o anterior."""

    id: UUID
    usuario_id: UUID
    numero: int
    """2 é o primeiro gerado; o 1 é a trilha fixa, igual para todos."""
    criado_em: datetime
    etapas: tuple[Etapa, ...]


# Sinais tirados dos dados da pessoa. Só o nome do sinal decide o tema; valores e descrições ficam no banco.
SINAIS = (
    "rotativo",
    "cheque_especial",
    "consignado",
    "credito_pessoal",
    "financiamento",
    "conta_atrasada",
    "credito_informal",
    "apostas",
    "golpe",
    "compras_impulso",
    "juros_pagos",
)

TEMAS: tuple[Tema, ...] = (
    Tema(
        "cheque-especial",
        "Cheque especial",
        "cheque especial limite juros tarifa Resolução CMN cobrança",
        "Como funciona o cheque especial e quais são os limites dos juros cobrados?",
        "balanca",
        frozenset({"cheque_especial"}),
    ),
    Tema(
        "portabilidade-da-fatura",
        "Portabilidade da fatura",
        "portabilidade do saldo devedor da fatura de cartão de crédito Lei 14.690",
        "Posso levar a dívida do cartão de crédito para outro banco com juros menores?",
        "espiral",
        frozenset({"rotativo"}),
    ),
    Tema(
        "consignado",
        "Crédito consignado",
        "crédito consignado margem consignável desconto em folha aposentado INSS",
        "O que é a margem do consignado e quais cuidados tomar antes de contratar?",
        "oliveira",
        frozenset({"consignado"}),
    ),
    Tema(
        "contas-essenciais",
        "Contas essenciais em atraso",
        "corte de energia água serviço essencial aviso prévio atraso consumidor",
        "A empresa de luz ou água pode cortar o serviço por atraso? Quais são as regras?",
        "templo",
        frozenset({"conta_atrasada"}),
    ),
    Tema(
        "apostas",
        "Apostas e bets",
        "apostas de quota fixa bets regras proteção do apostador jogo responsável",
        "Quais regras protegem quem aposta em bets e onde buscar ajuda?",
        "elmo",
        frozenset({"apostas"}),
    ),
    Tema(
        "emprestimo-informal",
        "Empréstimo fora do banco",
        "agiotagem usura juros acima do permitido empréstimo informal",
        "Quais os riscos de pegar dinheiro emprestado fora do sistema financeiro?",
        "elmo",
        frozenset({"credito_informal"}),
    ),
    Tema(
        "golpes-de-pix",
        "Como agir num golpe",
        "golpe Pix devolução MED prazo contestação boletim de ocorrência",
        "Caí num golpe pelo Pix: o que fazer e em quanto tempo?",
        "elmo",
        frozenset({"golpe"}),
    ),
    Tema(
        "credito-responsavel",
        "Crédito responsável",
        "crédito responsável assédio oferta de crédito avaliação da capacidade de pagamento superendividamento",
        "Quais práticas o banco precisa seguir antes de me oferecer crédito?",
        "balanca",
        frozenset({"credito_pessoal", "financiamento", "juros_pagos"}),
    ),
    Tema(
        "orcamento",
        "Orçamento do mês",
        "orçamento doméstico receitas despesas planejamento gastos",
        "Como montar um orçamento e acompanhar os gastos do mês?",
        "anfora",
        frozenset({"compras_impulso"}),
    ),
    Tema(
        "quitacao-antecipada",
        "Quitar antes do prazo",
        "liquidação antecipada redução proporcional de juros CDC artigo 52",
        "Se eu pagar uma dívida antes do prazo, os juros diminuem?",
        "oliveira",
        frozenset({"credito_pessoal", "financiamento", "consignado"}),
    ),
    Tema(
        "cadastro-positivo",
        "Score e cadastro",
        "cadastro de inadimplentes negativação prazo cinco anos comunicação prévia consumidor",
        "Por quanto tempo meu nome pode ficar negativado e quais são os meus direitos?",
        "templo",
        frozenset({"conta_atrasada", "rotativo", "cheque_especial"}),
    ),
    Tema(
        "poupar-aos-poucos",
        "Poupar aos poucos",
        "poupança hábito de poupar metas financeiras pequenas quantias",
        "Como começar a poupar mesmo ganhando pouco?",
        "anfora",
    ),
)

LICOES_POR_CICLO = 3

# O desenho do caminho: mesmas posições da trilha fixa, para o `TrilhaCaminho` desenhar igual.
POSICOES = ((70, "d"), (200, "e"), (288, "e"), (200, "e"), (78, "d"), (200, "e"))


def escolher_temas(sinais: set[str], ja_vistos: list[str], n: int = LICOES_POR_CICLO) -> list[Tema]:
    """Primeiro os temas ligados aos sinais da pessoa, depois os gerais. Temas já vistos vão para o fim da fila;
    quando todos já foram vistos, voltam os vistos há mais tempo (com perguntas novas)."""
    vez = {t: i for i, t in enumerate(ja_vistos)}  # o último a aparecer vence: é a vez mais recente

    def ordem(tema: Tema) -> tuple:
        visto = tema.id in vez
        return (visto, vez.get(tema.id, -1), -len(tema.sinais & sinais), TEMAS.index(tema))

    return sorted(TEMAS, key=ordem)[:n]
