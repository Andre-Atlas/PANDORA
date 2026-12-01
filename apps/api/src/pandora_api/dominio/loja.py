"""Sinais objetivos de loja falsa, conferidos antes de a pessoa pagar (RF07).

Os quatro sinais vêm da ficha do Lucas: pagamento só por Pix para pessoa física, CNPJ ausente ou
divergente, domínio recém-registrado e desconto acima de 50% com pressa. O texto do anúncio é dado não
confiável: aqui ele só é comparado com padrões, nunca interpretado como instrução. Achar nenhum sinal
não prova que a loja é confiável, e o resultado nunca diz isso.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from urllib.parse import urlsplit

DIAS_DE_DOMINIO_NOVO = 90
DESCONTO_SUSPEITO = 50
"""O sinal vale para desconto acima deste percentual, junto com a pressa."""


class Pagamento(StrEnum):
    SO_PIX_PESSOA = "so_pix_pessoa"
    SO_PIX_EMPRESA = "so_pix_empresa"
    ACEITA_CARTAO = "aceita_cartao"
    NAO_SEI = "nao_sei"


class SituacaoDoSinal(StrEnum):
    ENCONTRADO = "encontrado"
    NAO_ENCONTRADO = "nao_encontrado"
    NAO_CONFERIDO = "nao_conferido"


class CodigoDoSinal(StrEnum):
    PAGAMENTO = "pagamento"
    CNPJ = "cnpj"
    DOMINIO = "dominio"
    DESCONTO = "desconto"


class RiscoDaLoja(StrEnum):
    ALTO = "alto"
    MEDIO = "medio"
    ATENCAO = "atencao"
    SEM_SINAIS = "sem_sinais"


TITULOS = {
    CodigoDoSinal.PAGAMENTO: "Só Pix, para uma pessoa",
    CodigoDoSinal.CNPJ: "CNPJ ausente ou que não confere",
    CodigoDoSinal.DOMINIO: "Site registrado há pouco tempo",
    CodigoDoSinal.DESCONTO: "Desconto alto com pressa",
}

PORQUES = {
    CodigoDoSinal.PAGAMENTO: (
        "Loja de verdade costuma receber no nome da empresa. No Pix para uma pessoa o dinheiro sai na hora e é "
        "difícil de recuperar."
    ),
    CodigoDoSinal.CNPJ: "Sem um CNPJ que exista e esteja ativo, não dá para saber quem responde pela venda.",
    CodigoDoSinal.DOMINIO: (
        "Loja falsa costuma usar um endereço criado há dias, que some depois das primeiras reclamações."
    ),
    CodigoDoSinal.DESCONTO: "Preço muito baixo com relógio correndo faz pagar antes de conferir.",
}

CONSELHO_COM_RISCO = (
    "Não pague por Pix. Se mesmo assim quiser comprar, use o cartão de crédito: dá para contestar a compra com o "
    "banco do cartão. No Pix para uma pessoa, recuperar o dinheiro é bem mais difícil."
)
CONSELHO_SEM_SINAIS = (
    "Não achar sinais não prova que a loja é confiável. Pesquise reclamações e, na dúvida, prefira o cartão de "
    "crédito, que permite contestar a compra."
)

# Endereços que não são da loja: a idade deles não diz nada sobre quem vende.
PLATAFORMAS = frozenset(
    {
        "instagram.com", "facebook.com", "fb.com", "whatsapp.com", "wa.me", "t.me", "telegram.me", "tiktok.com",
        "youtube.com", "youtu.be", "x.com", "twitter.com", "kwai.com", "google.com", "goo.gl", "bit.ly",
        "tinyurl.com", "linktr.ee", "mercadolivre.com.br", "shopee.com.br", "olx.com.br", "amazon.com.br",
        "aliexpress.com", "magazineluiza.com.br", "shein.com", "gmail.com", "hotmail.com", "outlook.com",
    }
)  # fmt: skip
_SEGUNDO_NIVEL = frozenset({"com", "co", "net", "org", "gov", "edu", "art", "blog", "eco", "app", "dev", "log", "ind"})

_RE_URL = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+|"
    r"(?<![@\w.-])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|shop|store|site|online|top|xyz|br)\b(?:/[^\s<>\"']*)?"
)
_RE_CPF = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)|\[cpf\]")
_RE_CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}\s?/?\s?\d{4}\s?-?\s?\d{2}(?!\d)")
_RE_DESCONTO = (
    re.compile(r"(?<!\d)(\d{1,2})\s*%\s*(?:de\s+)?(?:off\b|desconto|mais barato|abaixo)"),
    re.compile(r"\bdesconto\s+(?:de\s+)?(?:ate\s+)?(\d{1,2})\s*%"),
    re.compile(r"(?<!\d)-\s?(\d{1,2})\s*%"),
)
_RE_PRESSA = re.compile(
    r"\bso\s+(?:hoje|agora)\b|\bultim[ao]s?\s+(?:unidades?|pecas?|horas?|vagas?|chances?)\b|\btermina\s+em\b|"
    r"\bacaba\s+em\b|\boferta\s+relampago\b|\bpor\s+tempo\s+limitado\b|\bcorra\b|\bcontagem\s+regressiva\b|"
    r"\b\d{1,2}:\d{2}:\d{2}\b|\bexpira\s+em\b|\brestam\s+\d+\b"
)
_RE_SO_PIX = re.compile(
    r"\b(?:so|somente|apenas|exclusivamente)\s+(?:no\s+|via\s+|por\s+|aceitamos\s+)?pix\b|"
    r"\bpagamento\s+(?:so\s+|somente\s+|apenas\s+)?(?:via|por|no)\s+pix\b"
)


@dataclass(frozen=True)
class Anuncio:
    """O que a pessoa mandou para conferir. Texto e print são dados não confiáveis."""

    link: str | None = None
    texto: str = ""
    cnpj: str | None = None
    sem_cnpj: bool = False
    """A pessoa procurou no site e não achou CNPJ."""
    pagamento: Pagamento = Pagamento.NAO_SEI
    desconto_percentual: int | None = None
    pressa: bool = False


@dataclass(frozen=True)
class Empresa:
    razao_social: str
    nome_fantasia: str | None
    situacao: str
    aberta_em: date | None


@dataclass(frozen=True)
class Sinal:
    codigo: CodigoDoSinal
    situacao: SituacaoDoSinal
    detalhe: str

    @property
    def titulo(self) -> str:
        return TITULOS[self.codigo]

    @property
    def porque(self) -> str:
        return PORQUES[self.codigo]


@dataclass(frozen=True)
class ConferenciaDeLoja:
    sinais: tuple[Sinal, ...]
    cnpj_consultado: str | None
    dominio_consultado: str | None

    @property
    def encontrados(self) -> int:
        return sum(s.situacao == SituacaoDoSinal.ENCONTRADO for s in self.sinais)

    @property
    def conferidos(self) -> int:
        return sum(s.situacao != SituacaoDoSinal.NAO_CONFERIDO for s in self.sinais)

    @property
    def risco(self) -> RiscoDaLoja:
        if self.encontrados >= 3:
            return RiscoDaLoja.ALTO
        if self.encontrados == 2:
            return RiscoDaLoja.MEDIO
        return RiscoDaLoja.ATENCAO if self.encontrados == 1 else RiscoDaLoja.SEM_SINAIS

    @property
    def veredito(self) -> str:
        contagem = f"{self.encontrados} de {len(self.sinais)} sinais"
        if self.risco == RiscoDaLoja.ALTO:
            return f"Alto risco de golpe ({contagem})."
        if self.risco == RiscoDaLoja.MEDIO:
            return f"Risco de golpe ({contagem})."
        if self.risco == RiscoDaLoja.ATENCAO:
            return f"Atenção ({contagem})."
        if self.conferidos == 0:
            return "Não deu para conferir nenhum sinal."
        return f"Nenhum sinal entre os {self.conferidos} que deu para conferir."

    @property
    def conselho(self) -> str:
        return CONSELHO_SEM_SINAIS if self.risco == RiscoDaLoja.SEM_SINAIS else CONSELHO_COM_RISCO


def normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"[ \t]+", " ", sem_acentos.lower())


def cnpj_confere(digitos: str) -> bool:
    if len(digitos) != 14 or digitos == digitos[0] * 14:
        return False
    for tamanho in (12, 13):
        pesos = [*range(tamanho - 7, 1, -1), *range(9, 1, -1)]
        resto = sum(int(d) * p for d, p in zip(digitos[:tamanho], pesos, strict=True)) % 11
        if int(digitos[tamanho]) != (0 if resto < 2 else 11 - resto):
            return False
    return True


def cnpjs_do_texto(texto: str) -> list[str]:
    return ["".join(c for c in achado if c.isdigit()) for achado in _RE_CNPJ.findall(texto)]


def dominio_registravel(endereco: str) -> str | None:
    """`loja.exemplo.com.br/x` vira `exemplo.com.br`. Devolve None quando não há um domínio no endereço."""
    endereco = endereco.strip().lower().rstrip(".,;)")
    if not endereco:
        return None
    try:
        host = urlsplit(endereco if "//" in endereco else f"//{endereco}").hostname or ""
        host = host.rstrip(".").encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return None
    partes = host.split(".")
    if len(partes) < 2 or not partes[-1].isalpha() and not partes[-1].startswith("xn--"):
        return None
    if any(not re.fullmatch(r"[a-z0-9-]{1,63}", p) for p in partes):
        return None
    quantas = 3 if len(partes) >= 3 and len(partes[-1]) == 2 and partes[-2] in _SEGUNDO_NIVEL else 2
    return ".".join(partes[-quantas:])


def dominio_da_loja(anuncio: Anuncio) -> tuple[str | None, bool]:
    """O domínio a consultar e se o único endereço mandado era de uma plataforma."""
    candidatos = [anuncio.link] if anuncio.link else []
    candidatos += _RE_URL.findall(anuncio.texto.lower())
    plataforma = False
    for candidato in candidatos:
        dominio = dominio_registravel(candidato)
        if dominio is None:
            continue
        if dominio in PLATAFORMAS:
            plataforma = True
            continue
        return dominio, False
    return None, plataforma


def cnpj_do_anuncio(anuncio: Anuncio) -> str | None:
    """O CNPJ informado no campo ou, sem ele, o primeiro do texto que confere (ou o primeiro achado)."""
    if anuncio.cnpj and (digitos := "".join(c for c in anuncio.cnpj if c.isdigit())):
        return digitos
    achados = cnpjs_do_texto(anuncio.texto)
    return next((c for c in achados if cnpj_confere(c)), achados[0] if achados else None)


def desconto_do_anuncio(anuncio: Anuncio) -> int | None:
    if anuncio.desconto_percentual is not None:
        return anuncio.desconto_percentual
    texto = normalizar(anuncio.texto)
    achados = [int(m) for padrao in _RE_DESCONTO for m in padrao.findall(texto)]
    return max(achados, default=None)


def sinal_de_pagamento(anuncio: Anuncio) -> Sinal:
    texto = normalizar(anuncio.texto)
    codigo = CodigoDoSinal.PAGAMENTO
    if anuncio.pagamento == Pagamento.SO_PIX_PESSOA:
        return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, "Você marcou que só aceitam Pix, no nome de uma pessoa.")
    if anuncio.pagamento == Pagamento.SO_PIX_EMPRESA:
        return Sinal(
            codigo,
            SituacaoDoSinal.NAO_ENCONTRADO,
            "O Pix vai para uma empresa. Ainda assim, só aceitar Pix tira a chance de contestar no cartão.",
        )
    if anuncio.pagamento == Pagamento.ACEITA_CARTAO:
        return Sinal(codigo, SituacaoDoSinal.NAO_ENCONTRADO, "Você marcou que aceitam cartão.")
    so_pix = bool(_RE_SO_PIX.search(texto))
    if "pix" in texto and _RE_CPF.search(texto):
        return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, "O texto pede Pix e traz um CPF, que é de uma pessoa.")
    if so_pix:
        return Sinal(
            codigo,
            SituacaoDoSinal.NAO_CONFERIDO,
            "O anúncio diz que só aceita Pix. Antes de pagar, veja no app do banco se o nome de quem recebe é de "
            "uma pessoa.",
        )
    return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, "Veja como pedem para pagar e para qual nome, e marque acima.")


def sinal_de_cnpj(anuncio: Anuncio, cnpj: str | None, empresa: Empresa | None, consultou: bool) -> Sinal:
    codigo = CodigoDoSinal.CNPJ
    if cnpj is None:
        if anuncio.sem_cnpj:
            return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, "Você procurou e não achou CNPJ no site.")
        return Sinal(
            codigo,
            SituacaoDoSinal.NAO_CONFERIDO,
            "Informe o CNPJ que aparece no rodapé do site, ou marque que não achou.",
        )
    if not cnpj_confere(cnpj):
        detalhe = "O número não é um CNPJ válido: o dígito verificador não confere."
        return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, detalhe)
    if not consultou:
        detalhe = "Não deu para consultar o CNPJ agora. Tente de novo em alguns minutos."
        return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, detalhe)
    if empresa is None:
        return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, "O CNPJ não aparece na base pública consultada.")
    nome = empresa.nome_fantasia or empresa.razao_social
    if empresa.situacao.upper() != "ATIVA":
        return Sinal(
            codigo, SituacaoDoSinal.ENCONTRADO, f"O CNPJ é de {nome}, com situação “{empresa.situacao.lower()}”."
        )
    desde = f", aberta em {empresa.aberta_em:%d/%m/%Y}" if empresa.aberta_em else ""
    return Sinal(
        codigo,
        SituacaoDoSinal.NAO_ENCONTRADO,
        f"Consta como {nome} ({empresa.razao_social}), ativa{desde}. Confira se é a mesma loja: qualquer um pode "
        "copiar o CNPJ de outra empresa.",
    )


def sinal_de_dominio(
    dominio: str | None, plataforma: bool, registrado_em: date | None, consultou: bool, hoje: date
) -> Sinal:
    codigo = CodigoDoSinal.DOMINIO
    if dominio is None:
        detalhe = (
            "O link é de rede social ou de loja de terceiros. Mande o endereço do site da loja."
            if plataforma
            else "Mande o endereço do site da loja."
        )
        return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, detalhe)
    if not consultou:
        detalhe = f"Não deu para consultar a data de registro de {dominio} agora."
        return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, detalhe)
    if registrado_em is None:
        return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, f"Não achamos a data de registro de {dominio}.")
    dias = max((hoje - registrado_em).days, 0)
    quando = f"{dominio} foi registrado em {registrado_em:%d/%m/%Y}, há {dias} {'dia' if dias == 1 else 'dias'}."
    novo = dias < DIAS_DE_DOMINIO_NOVO
    return Sinal(codigo, SituacaoDoSinal.ENCONTRADO if novo else SituacaoDoSinal.NAO_ENCONTRADO, quando)


def sinal_de_desconto(anuncio: Anuncio) -> Sinal:
    codigo = CodigoDoSinal.DESCONTO
    desconto = desconto_do_anuncio(anuncio)
    pressa = anuncio.pressa or bool(_RE_PRESSA.search(normalizar(anuncio.texto)))
    if desconto is None:
        if pressa:
            return Sinal(
                codigo,
                SituacaoDoSinal.NAO_CONFERIDO,
                "Há pressa para comprar. Informe o desconto anunciado para conferir este sinal.",
            )
        return Sinal(codigo, SituacaoDoSinal.NAO_CONFERIDO, "Informe o desconto anunciado e se há contagem de tempo.")
    if desconto > DESCONTO_SUSPEITO and pressa:
        return Sinal(codigo, SituacaoDoSinal.ENCONTRADO, f"Desconto de {desconto}% com pressa para comprar.")
    if desconto > DESCONTO_SUSPEITO:
        detalhe = f"Desconto de {desconto}%, sem pressa no que você mandou. Desconfie assim mesmo."
        return Sinal(codigo, SituacaoDoSinal.NAO_ENCONTRADO, detalhe)
    return Sinal(codigo, SituacaoDoSinal.NAO_ENCONTRADO, f"Desconto de {desconto}%.")


def ordenar(sinais: Sequence[Sinal]) -> tuple[Sinal, ...]:
    """Os sinais encontrados primeiro, depois os que faltam conferir."""
    ordem = {SituacaoDoSinal.ENCONTRADO: 0, SituacaoDoSinal.NAO_CONFERIDO: 1, SituacaoDoSinal.NAO_ENCONTRADO: 2}
    return tuple(sorted(sinais, key=lambda s: ordem[s.situacao]))
