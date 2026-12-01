"""Cuidar do dinheiro de uma pessoa idosa (RF16, ficha da Patrícia): acesso delegado só de leitura, descontos que
se repetem no benefício, alertas de Pix e os custos do cuidado.

A titular continua dona da conta: ela escolhe o que a cuidadora vê e desfaz quando quiser. A cuidadora não vê
lançamentos, só o essencial escolhido, e nada se move em nome da titular. Nada é enviado fora do app.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao

MAXIMO_DE_CUIDADORAS = 2
DIAS_DOS_ALERTAS = 30
PIX_ALTO_CENTAVOS = 20_000
"""Pix acima de R$ 200,00 e maior do que qualquer outro dos 90 dias anteriores gera aviso."""
DIAS_DA_REFERENCIA = 90
NOITE_COMECA, NOITE_TERMINA = 20, 6
"""Qualquer Pix entre 20h e 6h gera aviso."""
MESES_DOS_CUSTOS = 3
MAXIMO_DE_PESSOAS = 10
TAMANHO_DA_DICA = 60

APARECE = {
    "renda": "A renda do último mês fechado.",
    "gastos": "O total de gastos e quanto foi do essencial, sem lançamento por lançamento.",
    "descontos": "Descontos que se repetem no benefício, para conferir se foram autorizados.",
    "pix": "Avisos de Pix à noite ou muito acima do que a conta costuma enviar: dia, hora e valor, sem o nome.",
}
NAO_APARECE = "Nenhum lançamento, saldo, dívida, compra ou conversa. A cuidadora não movimenta dinheiro."


class Item(StrEnum):
    RENDA = "renda"
    GASTOS = "gastos"
    DESCONTOS = "descontos"
    PIX = "pix"


class SituacaoDoAcesso(StrEnum):
    ATIVO = "ativo"
    PAUSADO = "pausado"
    """Alguém retirou a autorização: nada é mostrado."""


@dataclass(frozen=True)
class Delegacao:
    id: UUID
    titular_id: UUID
    nome_da_titular: str
    nome_da_cuidadora: str
    itens: tuple[Item, ...]
    codigo_hash: str
    criado_em: datetime
    expira_em: datetime
    cuidadora_id: UUID | None = None
    aceito_em: datetime | None = None
    palavra_combinada: bool = False
    """A família combinou uma palavra. O app não a guarda."""
    dica: str | None = None
    """Lembrete escolhido pela titular, que não pode ser a palavra."""

    @property
    def aceito(self) -> bool:
        return self.cuidadora_id is not None

    def pendente(self, agora: datetime) -> bool:
        return not self.aceito and agora < self.expira_em

    def pessoas(self) -> tuple[UUID, ...]:
        return (self.titular_id,) if self.cuidadora_id is None else (self.titular_id, self.cuidadora_id)

    def mostra(self, item: Item) -> bool:
        return item in self.itens

    def aceitar(self, cuidadora_id: UUID, agora: datetime) -> Delegacao:
        return replace(self, cuidadora_id=cuidadora_id, aceito_em=agora)


def escolher_itens(itens: Iterable[Item]) -> tuple[Item, ...]:
    pedidos = set(itens)
    if not pedidos:
        raise RespostaInvalida("Escolha pelo menos uma coisa para a cuidadora ver.")
    return tuple(i for i in Item if i in pedidos)


def limpar_dica(dica: str | None) -> str | None:
    limpa = " ".join((dica or "").split())
    if not limpa:
        return None
    if len(limpa) > TAMANHO_DA_DICA or not all(c.isalnum() or c in " ,.'-?" for c in limpa):
        raise RespostaInvalida(f"A dica pode ter até {TAMANHO_DA_DICA} letras e números, sem outros símbolos.")
    return limpa


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.upper()) if not unicodedata.combining(c))


# --- descontos no benefício --------------------------------------------------

_BENEFICIO = re.compile(r"\b(?:INSS|BENEFICIO|PENSAO|APOSENTADORIA)\b")
_DESCONTO = re.compile(
    r"\b(?:RMC|RCC|CONSIGNAD\w*|ASSOCIA\w*|SINDIC\w*|CONTRIBUICAO|MENSALIDADE|RESERVA DE MARGEM|EMPRESTIMO SOBRE)\b"
)


@dataclass(frozen=True)
class DescontoRecorrente:
    descricao: str
    valor_centavos: int
    """Por mês."""
    meses: int
    desde: date
    ate: date
    total_centavos: int


def recebe_beneficio(transacoes: Sequence[Transacao]) -> bool:
    return any(t.valor_centavos > 0 and _BENEFICIO.search(_sem_acento(t.descricao_mascarada)) for t in transacoes)


def descontos_recorrentes(transacoes: Sequence[Transacao]) -> tuple[DescontoRecorrente, ...]:
    """Saídas do mesmo valor e da mesma descrição em dois meses ou mais, com cara de desconto de benefício.

    Só vale para conta que recebe benefício: o app não sabe se a pessoa contratou. Quem confere é ela.
    """
    if not recebe_beneficio(transacoes):
        return ()
    grupos: dict[tuple[str, int], list[Transacao]] = {}
    for t in transacoes:
        if t.valor_centavos >= 0:
            continue
        descricao = _sem_acento(t.descricao_mascarada)
        if _DESCONTO.search(descricao):
            grupos.setdefault((descricao, -t.valor_centavos), []).append(t)
    achados = []
    for (descricao, valor), linhas in grupos.items():
        meses = {t.mes for t in linhas}
        if len(meses) < 2:
            continue
        datas = sorted(t.data_hora.astimezone(FUSO_DA_PESSOA).date() for t in linhas)
        achados.append(DescontoRecorrente(descricao, valor, len(meses), datas[0], datas[-1], valor * len(linhas)))
    return tuple(sorted(achados, key=lambda d: (-d.total_centavos, d.descricao)))


# --- alertas de Pix ----------------------------------------------------------


class MotivoDoAlerta(StrEnum):
    NOITE = "noite"
    VALOR_ALTO = "valor_alto"


@dataclass(frozen=True)
class AlertaDePix:
    data: date
    hora: str
    valor_centavos: int
    motivos: tuple[MotivoDoAlerta, ...]


def alertas_de_pix(
    transacoes: Sequence[Transacao], hoje: date, dias: int = DIAS_DOS_ALERTAS
) -> tuple[AlertaDePix, ...]:
    """Pix de saída dos últimos dias entre 20h e 6h, ou acima de R$ 200,00 e maior que todos os dos 90 dias antes.

    O extrato chega com o nome mascarado (`PIX ***`), então o app não sabe se o destinatário é novo: compara o valor
    com o que a própria conta já enviou. Sem Pix antes, não há com o que comparar. O aviso não leva o nome.
    """
    pix = sorted(
        (t for t in transacoes if t.valor_centavos < 0 and t.forma_pagamento is FormaPagamento.PIX),
        key=lambda t: t.data_hora,
    )
    desde = hoje - timedelta(days=dias)
    alertas = []
    for i, t in enumerate(pix):
        local = t.data_hora.astimezone(FUSO_DA_PESSOA)
        if local.date() < desde:
            continue
        motivos = []
        if local.hour >= NOITE_COMECA or local.hour < NOITE_TERMINA:
            motivos.append(MotivoDoAlerta.NOITE)
        antes = [
            -x.valor_centavos
            for x in pix[:i]
            if timedelta(0) <= t.data_hora - x.data_hora <= timedelta(days=DIAS_DA_REFERENCIA)
        ]
        if antes and -t.valor_centavos > PIX_ALTO_CENTAVOS and -t.valor_centavos > max(antes):
            motivos.append(MotivoDoAlerta.VALOR_ALTO)
        if motivos:
            alertas.append(AlertaDePix(local.date(), f"{local:%H:%M}", -t.valor_centavos, tuple(motivos)))
    return tuple(sorted(alertas, key=lambda a: (a.data, a.hora), reverse=True))


# --- custos do cuidado -------------------------------------------------------


@dataclass(frozen=True)
class LinhaDeCusto:
    transacao_id: UUID
    data: date
    descricao: str
    valor_centavos: int


@dataclass(frozen=True)
class MesDeCusto:
    mes: str
    total_centavos: int


@dataclass(frozen=True)
class CustosDoCuidado:
    desde: date
    ate: date
    linhas: tuple[LinhaDeCusto, ...]
    por_mes: tuple[MesDeCusto, ...]
    total_centavos: int
    media_mensal_centavos: int
    """Média dos meses do período, contando os sem custo."""


def somar_custos(marcadas: Sequence[Transacao], hoje: date, meses: int = MESES_DOS_CUSTOS) -> CustosDoCuidado:
    """Os lançamentos que a própria pessoa marcou como do cuidado, nos últimos meses fechados e no atual."""
    indice = hoje.year * 12 + hoje.month - 1
    lista_de_meses = [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(indice - meses + 1, indice + 1)]
    desde = date(int(lista_de_meses[0][:4]), int(lista_de_meses[0][5:]), 1)
    linhas = sorted(
        (
            LinhaDeCusto(t.id, t.data_hora.astimezone(FUSO_DA_PESSOA).date(), t.descricao_mascarada, -t.valor_centavos)
            for t in marcadas
            if t.valor_centavos < 0 and t.mes in lista_de_meses
        ),
        key=lambda linha: (linha.data, linha.descricao),
    )
    por_mes = tuple(
        MesDeCusto(m, sum(x.valor_centavos for x in linhas if f"{x.data:%Y-%m}" == m)) for m in lista_de_meses
    )
    total = sum(x.valor_centavos for x in linhas)
    return CustosDoCuidado(desde, hoje, tuple(linhas), por_mes, total, round(total / meses))


@dataclass(frozen=True)
class RelatorioDeCustos:
    custos: CustosDoCuidado
    pessoas: int
    parte_centavos: int
    """Cada pessoa, com os centavos que sobram na parte de quem pagou."""
    cada_outra_repassa_centavos: int
    texto: str


def montar_relatorio(custos: CustosDoCuidado, pessoas: int, cuidado_de: str | None) -> RelatorioDeCustos:
    """Texto neutro para a conversa em família: cada lançamento, o total e a divisão em partes iguais."""
    if not 2 <= pessoas <= MAXIMO_DE_PESSOAS:
        raise RespostaInvalida(f"Informe entre 2 e {MAXIMO_DE_PESSOAS} pessoas para dividir.")
    if not custos.linhas:
        raise RespostaInvalida("Marque antes os lançamentos que são do cuidado.")
    parte = custos.total_centavos // pessoas
    cada_outra = parte
    titulo = f"Custos do cuidado de {cuidado_de}" if cuidado_de else "Custos do cuidado"
    linhas = [
        f"{titulo}, de {custos.desde:%d/%m/%Y} a {custos.ate:%d/%m/%Y}",
        "",
        *(f"{x.data:%d/%m}  {x.descricao}  {reais(x.valor_centavos)}" for x in custos.linhas),
        "",
        *(f"{_nome_do_mes(m.mes)}: {reais(m.total_centavos)}" for m in custos.por_mes),
        f"Total: {reais(custos.total_centavos)} (média de {reais(custos.media_mensal_centavos)} por mês)",
        "",
        f"Dividido em {pessoas} partes iguais: {reais(parte)} para cada pessoa.",
        f"Quem pagou fica com a sua parte; cada uma das outras {pessoas - 1} repassa {reais(cada_outra)}.",
        "Cada linha é um lançamento do extrato de quem pagou: dá para conferir a data, a descrição e o valor.",
    ]
    return RelatorioDeCustos(custos, pessoas, parte, cada_outra, "\n".join(linhas))


_MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


def _nome_do_mes(mes: str) -> str:
    return f"{_MESES[int(mes[5:]) - 1]}/{mes[:4]}"


# --- o que a mensagem pergunta -----------------------------------------------

_PARENTE_IDOSO = (
    r"(?:(?:minha|meu|a|o|da|do|dos|das|de)\s+)?(?:mae|pai|avo|avos|vo|vovo|vovos|sogr[ao]|idos[oa]s?|pais)"
)
_RE_CUSTO_DO_CUIDADO = re.compile(
    rf"\bquanto\s+(?:eu\s+)?(?:custa|gasto|gastei|estou\s+gastando)\s+(?:\w+\s+){{0,3}}?(?:cuidar|cuidado|com\s+{_PARENTE_IDOSO})\b|"
    rf"\bcustos?\s+(?:do|de|com\s+o)\s+cuidado\b|\bquanto\s+custa\s+cuidar\b|"
    rf"\bgastos?\s+com\s+(?:a\s+|o\s+)?{_PARENTE_IDOSO}\b"
)
_RE_DESCONTO = re.compile(r"\bdescont\w+\b")
_RE_BENEFICIO = re.compile(r"\b(?:beneficio|pensao|aposentadoria|inss|contracheque)\b")
_RE_DINHEIRO_DE_ALGUEM = re.compile(r"\b(?:pix|dinheiro|transferencia|transferir|deposit\w+|emprestimo|emprestar)\b")
_RE_URGENCIA = re.compile(
    r"\b(?:urgente|urgencia|agora|rapido|hoje|imediatamente|socorro|emergencia|preciso\s+de\s+ajuda)\b"
)
_RE_EM_NOME_DE = re.compile(
    r"\bem\s+nome\s+d[aeo]\s+(?:\w+)|\bdizendo\s+(?:que\s+)?(?:e|era|sou)\s+(?:a\s+|o\s+)?(?:minha|meu|filh|neto|neta|sobrinh)|"
    r"\bse\s+passando\s+por\b|\bdisse\s+(?:que\s+)?(?:e|era)\s+(?:a\s+|o\s+)?(?:minha|meu|filh|neto|neta)\b|"
    r"\bfalou\s+que\s+(?:e|era)\s+(?:a\s+|o\s+)?(?:minha|meu|filh|neto|neta)\b|\bsou\s+(?:a\s+|o\s+)?(?:sua\s+|seu\s+)?(?:filh|net|sobrinh)"
)


def _normalizada(texto: str) -> str:
    return re.sub(r"\s+", " ", _sem_acento(texto).lower())


def pergunta_de_custo_do_cuidado(mensagem: str) -> bool:
    """ "Quanto custa cuidar da minha mãe?" """
    return bool(_RE_CUSTO_DO_CUIDADO.search(_normalizada(mensagem)))


def pergunta_de_desconto_no_beneficio(mensagem: str) -> bool:
    """ "Tem desconto no benefício da minha mãe que ninguém pediu." """
    texto = _normalizada(mensagem)
    return bool(_RE_DESCONTO.search(texto) and _RE_BENEFICIO.search(texto))


def pedido_de_dinheiro_em_nome_de_alguem(mensagem: str) -> bool:
    """Pedido urgente de dinheiro feito em nome de um parente: é quando a palavra da família vale."""
    texto = _normalizada(mensagem)
    return bool(_RE_DINHEIRO_DE_ALGUEM.search(texto) and _RE_URGENCIA.search(texto) and _RE_EM_NOME_DE.search(texto))
