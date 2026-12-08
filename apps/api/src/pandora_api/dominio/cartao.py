"""A primeira fatura sem sustos (RF06, RF13): quanto custa pagar só o mínimo, o que se repete todo mês
e quanto de cada mês que vem já está comprometido com parcelas.

Conta pura em centavos (RNF03). A taxa do rotativo vem da série do Banco Central; o teto de juros é o da
Lei 14.690/2023. IOF e multa ficam de fora, e a tela diz isso.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.divida import Divida
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.financeiro import anual_para_mensal
from pandora_api.dominio.parcelas import Compromisso, meses_entre, parcelas_do_mes
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, Transacao

SERIE_DO_ROTATIVO = "22022"
MINIMO_PADRAO = Decimal("0.15")
"""Quando a pessoa não informa o mínimo da fatura. Cada emissor define o seu: a resposta avisa."""
MESES_DA_LINHA = 12
MESES_DE_ASSINATURA = 3
TETO_DE_ASSINATURA = 30_000
"""R$ 300,00: acima disso, um gasto que se repete costuma ser conta da casa, não assinatura."""
_FOLGA_DA_ASSINATURA = Decimal("0.10")
_RE_SERVICO = re.compile(
    r"\b(?:NETFLIX|SPOTIFY|DEEZER|DISNEY|HBO ?MAX|GLOBOPLAY|PARAMOUNT|CRUNCHYROLL|YOUTUBE|PRIME ?VIDEO|"
    r"AMAZON PRIME|APPLE ?COM|ICLOUD|GOOGLE ONE|XBOX|PLAYSTATION|PSN|NINTENDO|GAME ?PASS|ASSINATURAS?|"
    r"SMART ?FIT)\b"
)
_NAO_E_ASSINATURA = frozenset(
    {
        Categoria.MORADIA, Categoria.UTILIDADES, Categoria.ALIMENTACAO, Categoria.SAUDE, Categoria.TRANSPORTE,
        Categoria.DIVIDA_JUROS, Categoria.INVESTIMENTO, Categoria.TRANSFERENCIA, Categoria.APOSTAS_BETS,
        Categoria.FRAUDE_SUSPEITA, Categoria.INSUMO_MEI, Categoria.RENDA,
    }
)  # fmt: skip
_NUNCA_E_ASSINATURA = frozenset(
    {
        Categoria.DIVIDA_JUROS, Categoria.INVESTIMENTO, Categoria.TRANSFERENCIA, Categoria.FRAUDE_SUSPEITA,
        Categoria.RENDA,
    }
)  # fmt: skip
_COBRANCA_AUTOMATICA = frozenset({FormaPagamento.CARTAO_CREDITO, FormaPagamento.DEBITO_AUTOMATICO})
_NUNCA_E_COBRANCA_RECORRENTE = frozenset(
    {
        Categoria.INVESTIMENTO, Categoria.TRANSFERENCIA, Categoria.APOSTAS_BETS, Categoria.FRAUDE_SUSPEITA,
        Categoria.RENDA,
    }
)  # fmt: skip
_RE_DEBITO_SEM_NOME = re.compile(r"^(?:DÉBITO|DEBITO) (?:EM CONTA|AUTOMÁTICO|AUTOMATICO)$")
"""O banco não diz o que foi cobrado: a categoria do modelo é palpite e não pode esconder a cobrança."""


@dataclass(frozen=True)
class SimulacaoDoMinimo:
    fatura_centavos: int
    minimo_centavos: int
    minimo_informado: bool
    taxa_anual_pct: Decimal
    referencia: date
    """Mês da taxa média do Banco Central usada na conta."""
    no_rotativo_centavos: int
    juros_do_mes_centavos: int
    meses_ate_o_teto: int | None
    """Em quantos meses sem pagar nada os juros chegariam ao teto; `None` com taxa zero."""

    @property
    def proxima_centavos(self) -> int:
        """O que a parte não paga vira um mês depois, sem contar compras novas."""
        return self.no_rotativo_centavos + self.juros_do_mes_centavos

    @property
    def teto_dos_juros_centavos(self) -> int:
        """Lei 14.690/2023: juros e encargos não passam do valor que entrou no rotativo."""
        return self.no_rotativo_centavos

    @property
    def maximo_total_centavos(self) -> int:
        return self.minimo_centavos + 2 * self.no_rotativo_centavos

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        minimo = "o da fatura" if self.minimo_informado else "estimado em 15% da fatura"
        taxa = f"{self.taxa_anual_pct:.2f}".replace(".", ",")
        return (
            Entrada("Fatura", reais(self.fatura_centavos)),
            Entrada(f"Pagamento mínimo ({minimo})", reais(self.minimo_centavos)),
            Entrada(f"Juros médios do rotativo, Banco Central, {self.referencia:%m/%Y}", f"{taxa}% a.a."),
            Entrada("Vai para o rotativo = fatura − mínimo", reais(self.no_rotativo_centavos)),
            Entrada("Juros de um mês sobre essa parte", reais(self.juros_do_mes_centavos)),
            Entrada("Teto de juros e encargos (Lei 14.690/2023)", reais(self.teto_dos_juros_centavos)),
        )


def simular_minimo(
    fatura_centavos: int, taxa_anual_pct: Decimal, referencia: date, minimo_centavos: int | None = None
) -> SimulacaoDoMinimo:
    if fatura_centavos <= 0:
        raise RespostaInvalida("Informe o valor da fatura.")
    informado = minimo_centavos is not None
    minimo = minimo_centavos if informado else arredondar_centavos(Decimal(fatura_centavos) * MINIMO_PADRAO)
    if not 0 < minimo < fatura_centavos:
        raise RespostaInvalida("O pagamento mínimo precisa ser maior que zero e menor que a fatura.")
    resto = fatura_centavos - minimo
    mensal = anual_para_mensal(taxa_anual_pct / 100)
    juros = min(arredondar_centavos(Decimal(resto) * mensal), resto)
    meses = None
    if mensal > 0:
        saldo, meses = Decimal(resto), 0
        while saldo < 2 * resto:
            saldo *= 1 + mensal
            meses += 1
    return SimulacaoDoMinimo(fatura_centavos, minimo, informado, taxa_anual_pct, referencia, resto, juros, meses)


@dataclass(frozen=True)
class Assinatura:
    descricao: str
    valor_centavos: int
    """O valor da cobrança mais recente."""
    meses_vistos: int
    ultima: date


def _texto_da_cobranca(descricao: str) -> str:
    return " ".join(re.sub(r"[\d/*.\-]+", " ", descricao.upper()).split())


def _debito_sem_nome(t: Transacao) -> bool:
    """"Débito em conta" sem mais nada: pode ser tarifa, seguro ou assinatura. Quem decide é a pessoa."""
    return (
        t.forma_pagamento == FormaPagamento.DEBITO_AUTOMATICO
        and t.categoria not in _NUNCA_E_COBRANCA_RECORRENTE
        and bool(_RE_DEBITO_SEM_NOME.match(_texto_da_cobranca(t.descricao_mascarada)))
    )


def assinaturas(transacoes: Sequence[Transacao], hoje: date) -> tuple[Assinatura, ...]:
    """Cobranças dos últimos meses que parecem assinatura: um serviço conhecido, ou o mesmo valor no
    cartão ou em débito automático em meses diferentes. O app não sabe se a pessoa usa: quem marca é ela."""
    mes_de_hoje = hoje.strftime("%Y-%m")
    grupos: dict[str, list[Transacao]] = {}
    for t in transacoes:
        if t.valor_centavos >= 0 or t.parcela:
            continue
        # "Débito em conta" sem nome: a categoria do modelo é palpite e não esconde a cobrança.
        sem_nome = _debito_sem_nome(t)
        if t.categoria in _NUNCA_E_ASSINATURA and not sem_nome:
            continue
        # Serviço conhecido vale mesmo com categoria errada (Spotify classificado como alimentação, por exemplo).
        if (
            t.categoria in _NAO_E_ASSINATURA
            and not sem_nome
            and not _RE_SERVICO.search(_texto_da_cobranca(t.descricao_mascarada))
        ):
            continue
        if -t.valor_centavos > TETO_DE_ASSINATURA or not 0 <= meses_entre(t.mes, mes_de_hoje) <= MESES_DE_ASSINATURA:
            continue
        grupos.setdefault(_texto_da_cobranca(t.descricao_mascarada), []).append(t)

    achadas = []
    for texto, cobrancas in grupos.items():
        cobrancas.sort(key=lambda t: t.data_hora)
        recente = cobrancas[-1]
        valor = -recente.valor_centavos
        meses = {t.mes for t in cobrancas}
        repete = (
            len(meses) >= 2
            and len(cobrancas) == len(meses)
            and all(t.forma_pagamento in _COBRANCA_AUTOMATICA for t in cobrancas)
            and all(abs(-t.valor_centavos - valor) <= valor * _FOLGA_DA_ASSINATURA for t in cobrancas)
        )
        if repete or _RE_SERVICO.search(texto):
            quando = recente.data_hora.astimezone(FUSO_DA_PESSOA).date()
            achadas.append(Assinatura(recente.descricao_mascarada, valor, len(meses), quando))
    return tuple(sorted(achadas, key=lambda a: (-a.valor_centavos, a.descricao)))


MESES_DO_PIX_NO_CREDITO = 6
_RE_PIX_NO_CREDITO = re.compile(r"\bPIX NO CREDITO\b|^VALOR ADICIONADO NA CONTA POR CARTAO DE CREDITO\b")
"""A máscara de PII troca "Pix no Crédito" por "Pix ***": o começo da descrição do Nubank fica."""


@dataclass(frozen=True)
class PixNoCredito:
    """Pix pago com o limite do cartão: o banco põe o valor na conta e o Pix sai no mesmo dia.

    Costuma vir com juros ou tarifa na fatura. Pagar com saldo, ou com Pix parcelado só quando não houver
    saída, é a economia possível. O custo de cada um só aparece na fatura, que o extrato da conta não traz."""

    quantidade: int
    total_centavos: int
    meses: tuple[str, ...]
    ultimo: date


def pix_no_credito(transacoes: Sequence[Transacao], hoje: date) -> PixNoCredito | None:
    """Cada entrada "Valor adicionado … Pix no Crédito" com uma saída de mesmo valor no mesmo dia.

    A entrada sozinha não conta: sem a saída correspondente pode ser estorno ou outra coisa."""
    mes_de_hoje = hoje.strftime("%Y-%m")
    recentes = [t for t in transacoes if 0 <= meses_entre(t.mes, mes_de_hoje) < MESES_DO_PIX_NO_CREDITO]
    saidas: dict[tuple[date, int], int] = {}
    for t in recentes:
        if t.valor_centavos < 0:
            chave = (t.data_hora.astimezone(FUSO_DA_PESSOA).date(), -t.valor_centavos)
            saidas[chave] = saidas.get(chave, 0) + 1
    pares: list[Transacao] = []
    for t in sorted(recentes, key=lambda t: t.data_hora):
        if t.valor_centavos <= 0 or not _RE_PIX_NO_CREDITO.search(_texto_sem_acento(t.descricao_mascarada)):
            continue
        chave = (t.data_hora.astimezone(FUSO_DA_PESSOA).date(), t.valor_centavos)
        if saidas.get(chave, 0) > 0:
            saidas[chave] -= 1
            pares.append(t)
    if not pares:
        return None
    return PixNoCredito(
        quantidade=len(pares),
        total_centavos=sum(t.valor_centavos for t in pares),
        meses=tuple(sorted({t.mes for t in pares})),
        ultimo=pares[-1].data_hora.astimezone(FUSO_DA_PESSOA).date(),
    )


def _texto_sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.upper()) if not unicodedata.combining(c))


@dataclass(frozen=True)
class MesDaLinha:
    mes: str
    total_centavos: int
    quantas: int
    percentual_da_renda: Decimal | None
    terminam: tuple[str, ...]
    """Compras cuja última parcela cai neste mês."""


def _somar_meses(mes: str, quantos: int) -> str:
    ano, numero = divmod(int(mes[:4]) * 12 + int(mes[5:]) - 1 + quantos, 12)
    return f"{ano:04d}-{numero + 1:02d}"


def linha_do_tempo(
    transacoes: Sequence[Transacao],
    dividas: Sequence[Divida],
    hoje: date,
    renda_centavos: int | None,
    quantos: int = MESES_DA_LINHA,
) -> tuple[MesDaLinha, ...]:
    """Do mês que vem em diante, até não sobrar parcela ou completar `quantos` meses. O mês corrente
    entra na frente quando uma parcela do extrato ainda não foi cobrada nele."""
    atual = hoje.strftime("%Y-%m")
    cobradas = {
        (t.parcela.numero, t.parcela.total, -t.valor_centavos) for t in transacoes if t.parcela and t.mes == atual
    }
    # Das dívidas cadastradas não dá para saber se a parcela deste mês já foi paga.
    pendentes = [
        c for c in parcelas_do_mes(transacoes, [], atual) if (c.parcela, c.total, c.valor_centavos) not in cobradas
    ]
    linha = [_mes_da_linha(atual, pendentes, renda_centavos)] if pendentes else []
    for adiante in range(1, quantos + 1):
        mes = _somar_meses(atual, adiante)
        # A dívida com prazo conhecido sai da linha quando as parcelas acabam.
        vigentes = [d for d in dividas if d.parcelas_restantes is None or adiante <= d.parcelas_restantes]
        itens = parcelas_do_mes(transacoes, vigentes, mes)
        if not itens:
            break
        linha.append(_mes_da_linha(mes, itens, renda_centavos))
    return tuple(linha)


def _mes_da_linha(mes: str, itens: Sequence[Compromisso], renda_centavos: int | None) -> MesDaLinha:
    total = sum(i.valor_centavos for i in itens)
    percentual = None
    if renda_centavos:
        percentual = (Decimal(total * 100) / renda_centavos).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    terminam = tuple(i.descricao for i in itens if i.parcela is not None and i.parcela == i.total)
    return MesDaLinha(mes, total, len(itens), percentual, terminam)


@dataclass(frozen=True)
class Divisao:
    """50/30/20 sobre a renda: um ponto de partida, não uma regra."""

    renda_centavos: int
    essencial_centavos: int
    desejos_centavos: int
    guardar_centavos: int
    essencial_medido_centavos: int


def dividir_renda(renda_centavos: int, essencial_medido_centavos: int) -> Divisao:
    essencial = renda_centavos // 2
    desejos = renda_centavos * 3 // 10
    return Divisao(renda_centavos, essencial, desejos, renda_centavos - essencial - desejos, essencial_medido_centavos)


@dataclass(frozen=True)
class PrimeiraFatura:
    renda_centavos: int | None
    assinaturas: tuple[Assinatura, ...]
    linha: tuple[MesDaLinha, ...]
    divisao: Divisao | None
    """`None` sem renda medida nem informada: nada é presumido."""
    pix_no_credito: PixNoCredito | None = None
    """`None` quando o extrato não tem Pix pago com o limite do cartão nos últimos meses."""

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        renda = "não informada" if self.renda_centavos is None else reais(self.renda_centavos)
        entradas = [
            Entrada("Renda mensal", renda),
            Entrada("Assinaturas: cobranças que se repetem nos últimos meses", str(len(self.assinaturas))),
            Entrada("Meses à frente com parcela já contratada", str(len(self.linha))),
        ]
        if self.pix_no_credito:
            p = self.pix_no_credito
            titulo = f"Pix pagos com o limite do cartão ({p.quantidade}, em {len(p.meses)} mês(es))"
            entradas.append(Entrada(titulo, reais(p.total_centavos)))
        return tuple(entradas)


# --- O pedido na conversa -------------------------------------------------------------------------

_NUMERO = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)"
_NAO_E_DATA = r"(?![\d/]|\s*(?:x\b|vezes|mes(?:es)?\b|parcelas|%|dias?\b))"
_RE_PAGAR_O_MINIMO = re.compile(
    r"\bpag\w+\b[^.?!]{0,40}?(?<!salario )(?<!no )(?<!ao )(?<!pelo )\bminimo\b(?!\s+(?:existencial|nacional))|"
    r"\bminimo\s+d[ao]\s+(?:fatura|cartao)\b|\bso\s+o\s+minimo\b[^.?!]{0,30}?\b(?:fatura|cartao)\b"
)
_RE_VALOR_DO_MINIMO = re.compile(
    rf"\bminimo\s+(?:(?:de|e|eh|deu|ficou|veio|em)\s+)?(?:r\$\s*)?{_NUMERO}{_NAO_E_DATA}"
)
_RE_VALOR_DA_FATURA = re.compile(rf"\bfatura\b[^.?!\d]{{0,30}}?{_NUMERO}{_NAO_E_DATA}")
_RE_VALOR_SOLTO = re.compile(rf"r\$\s*{_NUMERO}|{_NUMERO}(?=\s*reais\b)")
MENOR_VALOR = 1_000
"""R$ 10,00: menos que isso, o número da frase não é uma fatura."""
MAIOR_VALOR = 100_000_000


@dataclass(frozen=True)
class PedidoDeMinimo:
    fatura_centavos: int | None
    minimo_centavos: int | None


def _centavos(numero: str) -> int | None:
    valor = int(Decimal(numero.replace(".", "").replace(",", ".")) * 100)
    return valor if MENOR_VALOR <= valor <= MAIOR_VALOR else None


def pedido_de_minimo(mensagem: str) -> PedidoDeMinimo | None:
    """A pergunta "e se eu pagar só o mínimo?", com os valores que a própria pessoa escreveu."""
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", mensagem) if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", sem_acentos.lower())
    if not _RE_PAGAR_O_MINIMO.search(texto):
        return None
    minimo = fatura = None
    if achado := _RE_VALOR_DO_MINIMO.search(texto):
        minimo = _centavos(achado[1])
    if achado := _RE_VALOR_DA_FATURA.search(texto):
        fatura = _centavos(achado[1])
    if fatura is None:
        soltos = (_centavos(m[1] or m[2]) for m in _RE_VALOR_SOLTO.finditer(texto))
        fatura = next((v for v in soltos if v is not None and v != minimo), None)
    if fatura is not None and minimo is not None and minimo >= fatura:
        minimo = None
    return PedidoDeMinimo(fatura, minimo)
