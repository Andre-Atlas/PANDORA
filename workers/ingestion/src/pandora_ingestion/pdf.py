"""Parser de PDF de extrato e de fatura de cartão, com pdfplumber.

Lê as palavras com a posição na página e monta as linhas. Três modos:

- **Agrupado por data** (Nubank): "02 NOV 2026 Total de saídas - 1.481,02" abre o dia e dá o sinal dos
  lançamentos de baixo, que vêm sem sinal; a descrição continua em linhas recuadas, até na página seguinte.
- **Com cabeçalho de colunas** (Data, Descrição, Valor, Débito, Crédito, Saldo): cada valor vai para a
  coluna de cabeçalho mais próxima. Funciona com ou sem grade desenhada.
- **Fatura de cartão** (sem cabeçalho de colunas): data no começo da linha, valor no fim; compra é saída,
  pagamento, estorno ou valor com "-" ou "CR" é entrada.

O conteúdo do PDF é sempre dado: nada é executado nem interpretado como instrução, só linhas que começam
com data e têm valor viram transação, e o que não deu para ler vira aviso (sem o conteúdo da linha), nunca
um valor inventado. PDF escaneado, sem texto, pede OCR (`PrecisaDeOcr`).
"""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

import pdfplumber

from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import (
    FUSO_DA_PESSOA,
    FormaPagamento,
    Leitura,
    Origem,
    Transacao,
)
from pandora_ingestion.mascara import mascarar
from pandora_ingestion.normalizar import (
    centavos,
    forma_de_pagamento,
    parcela_da_descricao,
)

# O pdfminer registra em DEBUG cada operação de texto do PDF, ou seja, o conteúdo do extrato. Nunca em log.
for _nome in ("pdfminer", "pdfplumber"):
    logging.getLogger(_nome).setLevel(logging.ERROR)

MAXIMO_PAGINAS = 60
MAXIMO_AVISOS = 20
TOLERANCIA_LINHA = 3.0  # pontos de diferença vertical para duas palavras estarem na mesma linha

_DATA = re.compile(r"^(\d{2})/(\d{2})(?:/(\d{4}|\d{2}))?$")
_VALOR = re.compile(r"^\(?-?R?\$?\d{1,3}(?:\.\d{3})*,\d{2}\)?-?$|^-?R?\$?\d+,\d{2}-?$")
_PERIODO = re.compile(r"(\d{2}/\d{2}/\d{4})\s*(?:a|até|ate|-|–)\s*(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_VENCIMENTO = re.compile(r"vencimento\D{0,12}(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_VALOR_COM_NATUREZA = re.compile(r"^(.*,\d{2})([DC])$")
_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_CABECALHO = {
    "data": "data",
    "descricao": "descricao", "historico": "descricao", "lancamento": "descricao", "lancamentos": "descricao",
    "discriminacao": "descricao",
    "valor": "valor", "debito": "debito", "credito": "credito", "saldo": "saldo",
}
_COLUNAS_DE_VALOR = ("valor", "debito", "credito", "saldo")
_ENTRADA_NA_FATURA = ("PAGAMENTO", "PGTO", "ESTORNO", "CREDITO", "DEVOLUCAO")

# Extrato "por data" (Nubank): "02 NOV 2026 Total de saídas - 1.481,02" e, embaixo, os lançamentos sem sinal.
_MESES_CURTOS = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
_MESES_POR_EXTENSO = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
_PERIODO_POR_EXTENSO = re.compile(
    r"(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})\s+(?:a|ate)\s+(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})"
)
_MARCAS_DE_EXTRATO = ("saldo inicial", "saldo anterior", "saldo final", "movimentacoes")
_TOTAL_DO_GRUPO = re.compile(r"^total de (entradas|saidas)\b")
_INICIO_DE_RODAPE = (
    "o saldo liquido corresponde", "nao nos responsabilizamos", "asseguramos a autenticidade",
    "tem alguma duvida", "caso a solucao", "extrato gerado dia",
)


class PrecisaDeOcr(ArquivoIlegivel):
    """O PDF é imagem (escaneado ou foto): sem texto para ler. O OCR é do Agente Multimodal (#73)."""


class LayoutNaoReconhecido(ArquivoIlegivel):
    """O PDF tem texto, mas nenhum parser entendeu o layout: a leitura por imagem ainda pode dar conta."""


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").lower()


@dataclass(frozen=True)
class _Palavra:
    texto: str
    x0: float
    x1: float

    @property
    def centro(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(frozen=True)
class _Contexto:
    periodo: tuple[date, date] | None
    vencimento: date | None
    fatura: bool


def _linhas(pagina) -> list[list[_Palavra]]:
    palavras = pagina.extract_words(x_tolerance=1.5, y_tolerance=2)
    palavras.sort(key=lambda p: (round(p["top"]), p["x0"]))
    linhas: list[tuple[float, list[_Palavra]]] = []
    for p in palavras:
        palavra = _Palavra(_CONTROLE.sub("", p["text"]), p["x0"], p["x1"])
        if linhas and abs(linhas[-1][0] - p["top"]) <= TOLERANCIA_LINHA:
            linhas[-1][1].append(palavra)
        else:
            linhas.append((p["top"], [palavra]))
    return [sorted(l, key=lambda w: w.x0) for _, l in linhas]


def _data_br(texto: str) -> date:
    dia, mes, ano = texto.split("/")
    return date(int(ano), int(mes), int(dia))


def _periodo_por_extenso(texto: str) -> tuple[date, date] | None:
    """'01 DE NOVEMBRO DE 2026 a 30 DE NOVEMBRO DE 2026'."""
    achado = _PERIODO_POR_EXTENSO.search(_sem_acento(texto))
    if not achado or achado[2] not in _MESES_POR_EXTENSO or achado[5] not in _MESES_POR_EXTENSO:
        return None
    try:
        return (
            date(int(achado[3]), _MESES_POR_EXTENSO[achado[2]], int(achado[1])),
            date(int(achado[6]), _MESES_POR_EXTENSO[achado[5]], int(achado[4])),
        )
    except ValueError:
        return None


def _contexto(texto: str) -> _Contexto:
    periodo = None
    achado = _PERIODO.search(texto)
    if achado:
        try:
            periodo = (_data_br(achado[1]), _data_br(achado[2]))
        except ValueError:
            periodo = None
    periodo = periodo or _periodo_por_extenso(texto)
    venc = _VENCIMENTO.search(texto)
    vencimento = None
    if venc:
        try:
            vencimento = _data_br(venc[1])
        except ValueError:
            vencimento = None
    # Extrato de conta também tem "Pagamento de fatura" entre os lançamentos: com saldo inicial/final ou
    # "Movimentações" é extrato, não fatura.
    sem = _sem_acento(texto)
    fatura = "fatura" in sem and not any(m in sem for m in _MARCAS_DE_EXTRATO)
    return _Contexto(periodo, vencimento, fatura)


def _data_da_linha(token: str, contexto: _Contexto) -> datetime:
    achada = _DATA.match(token)
    if not achada:
        raise ValueError("data inválida.")
    dia, mes, ano = int(achada[1]), int(achada[2]), achada[3]
    try:
        if ano:
            com_ano = date(int(ano) + (2000 if len(ano) == 2 else 0), mes, dia)
            if contexto.periodo and not contexto.periodo[0] <= com_ano <= contexto.periodo[1]:
                raise ValueError("data fora do período do documento.")
            return _como_data_hora(com_ano)
        if contexto.periodo:
            inicio, fim = contexto.periodo
            for y in sorted({inicio.year, fim.year}):
                if inicio <= date(y, mes, dia) <= fim:
                    return _como_data_hora(date(y, mes, dia))
            raise ValueError("data fora do período do documento.")
        if contexto.vencimento:
            v = contexto.vencimento
            return _como_data_hora(date(v.year if mes <= v.month else v.year - 1, mes, dia))
    except ValueError as erro:
        if "fora do período" in str(erro):
            raise
        raise ValueError("data inválida.") from None
    raise ValueError("o documento não informa o ano (período ou vencimento).")


def _como_data_hora(dia: date) -> datetime:
    return datetime(dia.year, dia.month, dia.day, tzinfo=FUSO_DA_PESSOA)


def _cabecalho(linhas: list[list[_Palavra]]) -> tuple[int, dict[str, _Palavra]] | None:
    """Primeira linha com 'data' e pelo menos uma coluna de valor: devolve o índice e a âncora de cada coluna."""
    for indice, linha in enumerate(linhas):
        ancoras: dict[str, _Palavra] = {}
        for palavra in linha:
            campo = _CABECALHO.get(_sem_acento(palavra.texto).strip("():"))
            if campo and campo not in ancoras:
                ancoras[campo] = palavra
        if "data" in ancoras and any(c in ancoras for c in ("valor", "debito", "credito")):
            return indice, ancoras
    return None


def _com_sinal(linha: list[_Palavra]) -> list[_Palavra]:
    """Extrato com natureza depois do valor ("150,35 D", "1.000,00C"): vira o valor com o sinal."""
    resultado: list[_Palavra] = []
    for palavra in linha:
        texto, natureza = palavra.texto, None
        grudada = _VALOR_COM_NATUREZA.match(texto)
        if grudada and _VALOR.match(grudada[1]):
            texto, natureza = grudada[1], grudada[2]
        elif texto in ("D", "C") and resultado and _VALOR.match(resultado[-1].texto):
            anterior = resultado.pop()
            palavra, texto, natureza = anterior, anterior.texto, texto
        if natureza:
            texto = texto.strip("()").strip("-")
            texto = f"-{texto}" if natureza == "D" else texto
        resultado.append(_Palavra(texto, palavra.x0, palavra.x1))
    return resultado


def _coluna(palavra: _Palavra, ancoras: dict[str, _Palavra]) -> str:
    def distancia(campo: str) -> float:
        a = ancoras[campo]
        return min(abs(palavra.x1 - a.x1), abs(palavra.centro - a.centro))

    return min((c for c in _COLUNAS_DE_VALOR if c in ancoras), key=distancia)


def _transacao_com_colunas(linha: list[_Palavra], ancoras: dict[str, _Palavra], contexto: _Contexto, nomes) -> Transacao:
    data = _data_da_linha(linha[0].texto, contexto)
    valores: dict[str, str] = {}
    descricao: list[str] = []
    for palavra in linha[1:]:
        if palavra.texto.upper() == "R$":
            continue
        if _VALOR.match(palavra.texto):
            coluna = _coluna(palavra, ancoras)
            if coluna in valores:
                raise ValueError("mais de um valor na mesma coluna.")
            valores[coluna] = palavra.texto
        else:
            descricao.append(palavra.texto)
    com_valor = {c: v for c, v in valores.items() if c != "saldo"}
    if len(com_valor) != 1:
        raise ValueError("não foi possível identificar o valor da linha.")
    coluna, texto = next(iter(com_valor.items()))
    valor = centavos(texto)
    if coluna == "debito":
        valor = -abs(valor)
    elif coluna == "credito":
        valor = abs(valor)
    return _montar(data, valor, " ".join(descricao), nomes, cartao=False)


def _transacao_de_fatura(linha: list[_Palavra], contexto: _Contexto, nomes) -> Transacao:
    data = _data_da_linha(linha[0].texto, contexto)
    corpo = [p.texto for p in linha[1:] if p.texto.upper() != "R$"]
    credito_marcado = bool(corpo) and corpo[-1].upper() == "CR"
    if credito_marcado:
        corpo = corpo[:-1]
    if not corpo or not _VALOR.match(corpo[-1]):
        raise ValueError("não foi possível identificar o valor da linha.")
    texto_valor, descricao = corpo[-1], " ".join(corpo[:-1])
    valor = centavos(texto_valor)
    credito = credito_marcado or valor < 0 or _sem_acento(descricao).upper().startswith(_ENTRADA_NA_FATURA)
    valor = abs(valor) if credito else -abs(valor)  # na fatura, compra vem positiva e é saída
    return _montar(data, valor, descricao, nomes, cartao=True)


def _montar(data: datetime, valor: int, bruta: str, nomes, cartao: bool) -> Transacao:
    bruta = bruta.strip()
    if not bruta:
        raise ValueError("descrição vazia.")
    descricao = mascarar(bruta, nomes)
    forma = FormaPagamento.CARTAO_CREDITO if cartao else forma_de_pagamento(bruta)
    return Transacao(
        conta_id="cartao" if cartao else "principal",
        data_hora=data,
        valor_centavos=valor,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        descricao_original=bruta,
        origem=Origem.PDF,
        parcela=parcela_da_descricao(descricao),
    )


def _so_o_valor(linha: list[_Palavra]) -> bool:
    """A linha tem um valor e mais nada (fora "R$" e a marca de débito ou crédito)."""
    resto = [p.texto for p in linha if p.texto.upper() not in ("R$", "D", "C", "CR")]
    return len(resto) == 1 and bool(_VALOR.match(resto[0]))


def _juntar_valor_quebrado(todas: list[list[_Palavra]]) -> list[tuple[int, list[_Palavra]]]:
    """Cada linha com o seu número. Descrição comprida empurra o valor para a linha de baixo: quando uma
    linha com data não tem valor e a seguinte é só um valor, as duas viram uma."""
    linhas: list[tuple[int, list[_Palavra]]] = []
    for numero, linha in enumerate(todas, start=1):
        if linhas and _so_o_valor(linha):
            anterior = linhas[-1][1]
            if _DATA.match(anterior[0].texto) and not any(_VALOR.match(p.texto) for p in anterior):
                linhas[-1] = (linhas[-1][0], anterior + linha)
                continue
        linhas.append((numero, linha))
    return linhas


def _eh_saldo(linha: list[_Palavra]) -> bool:
    return "saldo" in _sem_acento(" ".join(p.texto for p in linha))


def _reconciliar_saldos(
    todas: list[list[_Palavra]],
    transacoes: list[Transacao],
    fatura: bool,
) -> tuple[bool | None, int]:
    """Confere em centavos inteiros se Saldo Anterior + lançamentos == Saldo Final."""
    saldo_inicial: int | None = None
    saldo_final: int | None = None
    total_fatura: int | None = None

    for linha in todas:
        texto_linha = _sem_acento(" ".join(p.texto for p in linha))
        valores = [p.texto for p in linha if _VALOR.match(p.texto)]
        if not valores:
            continue
        if ("saldo anterior" in texto_linha or "saldo inicial" in texto_linha) and saldo_inicial is None:
            try:
                saldo_inicial = centavos(valores[-1])
            except ValueError:
                pass
        elif ("saldo final" in texto_linha or "saldo atual" in texto_linha) and saldo_final is None:
            try:
                saldo_final = centavos(valores[-1])
            except ValueError:
                pass
        elif fatura and "total da fatura" in texto_linha and total_fatura is None:
            try:
                total_fatura = abs(centavos(valores[-1]))
            except ValueError:
                pass

    if saldo_inicial is not None and saldo_final is not None:
        esperado = saldo_inicial + sum(t.valor_centavos for t in transacoes)
        divergencia = saldo_final - esperado
        return divergencia == 0, divergencia

    if fatura and total_fatura is not None and not any(t.valor_centavos > 0 for t in transacoes):
        esperado_fatura = sum(abs(t.valor_centavos) for t in transacoes)
        divergencia = total_fatura - esperado_fatura
        return divergencia == 0, divergencia

    return None, 0


def _texto_da_linha(linha: Sequence[_Palavra]) -> str:
    return _sem_acento(" ".join(p.texto for p in linha))


def _data_curta(linha: Sequence[_Palavra]) -> date | None:
    """'02 NOV 2026' no começo da linha. None se a linha não começa assim; ValueError se o dia não existe."""
    if len(linha) < 3:
        return None
    dia, mes, ano = linha[0].texto, _sem_acento(linha[1].texto).strip("."), linha[2].texto
    if not (dia.isdigit() and len(dia) <= 2 and mes in _MESES_CURTOS and re.fullmatch(r"\d{4}", ano)):
        return None
    try:
        return date(int(ano), _MESES_CURTOS[mes], int(dia))
    except ValueError:
        raise ValueError("data inválida.") from None


def _eh_agrupado_por_data(todas: list[list[_Palavra]]) -> bool:
    """Extrato em que cada data traz 'Total de entradas' ou 'Total de saídas' e, embaixo, os lançamentos."""
    for linha in todas:
        try:
            if _data_curta(linha) and _TOTAL_DO_GRUPO.match(_texto_da_linha(linha[3:])):
                return True
        except ValueError:
            continue
    return False


def _miolo_do_extrato(todas: list[list[_Palavra]]) -> list[list[_Palavra]]:
    """Tira o cabeçalho (titular, CPF, conta e período) e o rodapé de cada página, que se repetem no meio do extrato."""
    textos = [_texto_da_linha(linha) for linha in todas]
    descartar: set[int] = set()
    for i, texto in enumerate(textos):
        if "valores em r$" not in texto:
            continue
        descartar.add(i)
        j = i - 1
        if j >= 0 and re.fullmatch(r"[\d.\-/ ]+", textos[j]):  # número da conta, quebrado para outra linha
            descartar.add(j)
            j -= 1
        if j >= 0 and "cpf" in textos[j]:
            descartar.add(j)
            if j - 1 >= 0:  # nome do titular
                descartar.add(j - 1)
    rodape = False
    for i, texto in enumerate(textos):
        if texto.startswith(_INICIO_DE_RODAPE):
            rodape = True
        if rodape:
            descartar.add(i)
        if texto.startswith("extrato gerado dia"):
            rodape = False
    return [linha for i, linha in enumerate(todas) if i not in descartar]


@dataclass
class _Aberta:
    """Lançamento em montagem: a descrição pode continuar nas linhas de baixo (e até na página seguinte)."""

    numero: int
    dia: date
    sinal: int
    descricao: list[str]
    valor: str | None


@dataclass
class _Grupo:
    dia: date
    esperado: int | None
    soma: int = 0


class _LeitorAgrupado:
    """Lê o extrato 'por data' (Nubank): a data abre o dia, 'Total de entradas/saídas' dá o sinal dos lançamentos
    que vêm abaixo, o valor fica à direita da primeira linha e a descrição continua em linhas recuadas."""

    def __init__(self, contexto: _Contexto, nomes) -> None:
        self.contexto = contexto
        self.nomes = nomes
        self.transacoes: list[Transacao] = []
        self.avisos: list[str] = []
        self.problemas = 0
        self.dia: date | None = None
        self.sinal = 0
        self.coluna_do_tipo: float | None = None
        self.aberta: _Aberta | None = None
        self.grupo: _Grupo | None = None

    def _problema(self, texto: str) -> None:
        self.problemas += 1
        if self.problemas <= MAXIMO_AVISOS:
            self.avisos.append(texto)

    def _fechar_lancamento(self) -> None:
        aberta, self.aberta = self.aberta, None
        if aberta is None:
            return
        if aberta.valor is None:
            self._problema(f"Linha {aberta.numero} do PDF: não foi possível identificar o valor da linha.")
            return
        periodo = self.contexto.periodo
        if periodo and not periodo[0] <= aberta.dia <= periodo[1]:
            self._problema(f"Linha {aberta.numero} do PDF: data fora do período do documento.")
            return
        try:
            valor = aberta.sinal * abs(centavos(aberta.valor))
            self.transacoes.append(_montar(_como_data_hora(aberta.dia), valor, " ".join(aberta.descricao), self.nomes, cartao=False))
        except ValueError as erro:
            self._problema(f"Linha {aberta.numero} do PDF: {erro}")
            return
        if self.grupo:
            self.grupo.soma += abs(valor)

    def _fechar_grupo(self) -> None:
        self._fechar_lancamento()
        grupo, self.grupo = self.grupo, None
        if grupo and grupo.esperado is not None and grupo.soma != grupo.esperado:
            self._problema(f"Os lançamentos de {grupo.dia:%d/%m} não somam o total informado no extrato.")

    def alimentar(self, numero: int, linha: list[_Palavra]) -> None:
        resto = linha
        try:
            dia = _data_curta(linha)
        except ValueError:
            self._fechar_grupo()
            self.dia, self.sinal = None, 0
            self._problema(f"Linha {numero} do PDF: data inválida.")
            return
        if dia:
            self._fechar_grupo()
            self.dia, self.sinal = dia, 0
            resto = linha[3:]
        if not resto:
            return
        total = _TOTAL_DO_GRUPO.match(_texto_da_linha(resto))
        if total:
            self._fechar_grupo()
            if self.dia is None:  # o resumo do começo do extrato também tem 'Total de entradas'
                return
            self.sinal = 1 if total[1] == "entradas" else -1
            if self.coluna_do_tipo is None:
                self.coluna_do_tipo = resto[0].x0
            esperado = None
            if _VALOR.match(resto[-1].texto):
                try:
                    esperado = abs(centavos(resto[-1].texto))
                except ValueError:
                    esperado = None
            self.grupo = _Grupo(self.dia, esperado)
            return
        if self.dia is None:
            return  # resumo de saldos e títulos antes da primeira data
        palavras = [p for p in resto if p.texto.upper() != "R$"]
        if not palavras:
            return
        if self.sinal == 0:
            self._problema(f"Linha {numero} do PDF: lançamento fora de 'Total de entradas' ou 'Total de saídas'.")
            return
        textos = [p.texto for p in palavras]
        termina_em_valor = bool(_VALOR.match(textos[-1]))
        if len(textos) == 1 and termina_em_valor:  # valor sozinho na linha
            if self.aberta and self.aberta.valor is None:
                self.aberta.valor = textos[0]
            else:
                self._problema(f"Linha {numero} do PDF: valor sem descrição.")
            return
        comeca_lancamento = self.coluna_do_tipo is None or palavras[0].x0 <= self.coluna_do_tipo + 6
        if comeca_lancamento or self.aberta is None:
            self._fechar_lancamento()
            descricao = textos[:-1] if termina_em_valor else textos
            self.aberta = _Aberta(numero, self.dia, self.sinal, descricao, textos[-1] if termina_em_valor else None)
        elif termina_em_valor and self.aberta.valor is None:  # continuação da descrição que traz o valor no fim
            self.aberta.descricao += textos[:-1]
            self.aberta.valor = textos[-1]
        else:
            self.aberta.descricao += textos

    def concluir(self) -> None:
        self._fechar_grupo()


def _ler_agrupado_por_data(todas: list[list[_Palavra]], contexto: _Contexto, nomes) -> tuple[list[Transacao], list[str], int]:
    leitor = _LeitorAgrupado(contexto, nomes)
    for numero, linha in enumerate(_miolo_do_extrato(todas), start=1):
        leitor.alimentar(numero, linha)
    leitor.concluir()
    return leitor.transacoes, leitor.avisos, leitor.problemas


def _processar_linhas_pdf(
    todas: list[list[_Palavra]],
    nomes: tuple[str, ...] = (),
    usou_ocr: bool = False,
) -> Leitura:
    texto = "\n".join(" ".join(p.texto for p in linha) for linha in todas)
    contexto = _contexto(texto)

    transacoes: list[Transacao] = []
    avisos: list[str] = []
    problemas = 0
    if _eh_agrupado_por_data(todas):
        transacoes, avisos, problemas = _ler_agrupado_por_data(todas, contexto, nomes)
    else:
        cabecalho = _cabecalho(todas)
        if cabecalho is None and not contexto.fatura:
            raise LayoutNaoReconhecido("Não reconhecemos o layout do PDF: sem cabeçalho de colunas nem fatura de cartão.")
        if cabecalho and not contexto.fatura:
            todas = [_com_sinal(linha) if i > cabecalho[0] or _eh_saldo(linha) else linha for i, linha in enumerate(todas)]
        for numero, linha in _juntar_valor_quebrado(todas):
            if not _DATA.match(linha[0].texto):
                continue  # cabeçalho, saldo, rodapé, qualquer texto livre: só linha com data vira transação
            if cabecalho and numero == cabecalho[0] + 1:
                continue
            try:
                if cabecalho:
                    transacoes.append(_transacao_com_colunas(linha, cabecalho[1], contexto, nomes))
                else:
                    transacoes.append(_transacao_de_fatura(linha, contexto, nomes))
            except ValueError as erro:
                problemas += 1
                if problemas <= MAXIMO_AVISOS:
                    avisos.append(f"Linha {numero} do PDF: {erro}")
    if problemas > MAXIMO_AVISOS:
        avisos.append(f"Mais {problemas - MAXIMO_AVISOS} linha(s) com problema não listadas.")
    if not transacoes:
        motivo = " ".join(avisos[:3]) or "O PDF tem texto, mas nenhuma linha traz data e valor num layout que a gente reconheça."
        raise LayoutNaoReconhecido("Nenhuma transação pôde ser lida. " + motivo)
    reconciliado, divergencia = _reconciliar_saldos(todas, transacoes, contexto.fatura)
    return Leitura(
        tuple(transacoes),
        tuple(avisos),
        reconciliado=reconciliado,
        divergencia_centavos=divergencia,
        usou_ocr=usou_ocr,
    )


def ler_linhas_ocr(linhas_texto: Sequence[str], nomes: tuple[str, ...] = ()) -> Leitura:
    """Reaproveita o parser determinístico de PDF sobre linhas de texto extraídas via OCR/VLM."""
    todas: list[list[_Palavra]] = []
    for bruta in linhas_texto:
        limpa = _CONTROLE.sub("", bruta).strip()
        if not limpa:
            continue
        palavras: list[_Palavra] = []
        cursor = 0.0
        for tok in limpa.split():
            largura = float(len(tok) * 6)
            palavras.append(_Palavra(tok, cursor, cursor + largura))
            cursor += largura + 6.0
        if palavras:
            todas.append(palavras)
    if not todas:
        raise ArquivoIlegivel("OCR não retornou linhas legíveis para o PDF.")
    return _processar_linhas_pdf(todas, nomes=nomes, usou_ocr=True)


def texto_do_pdf(conteudo: bytes, maximo_paginas: int = 10) -> str:
    """O texto de um PDF que não é extrato (rescisão, extrato do FGTS), linha a linha, sem interpretar nada.

    O texto sai como está no arquivo: quem chama decide o que ler e não deve guardar nem registrar o resto.
    """
    try:
        pdf = pdfplumber.open(io.BytesIO(conteudo))
    except Exception:
        raise ArquivoIlegivel("Não foi possível abrir o PDF. Ele pode estar corrompido ou protegido por senha.") from None
    with pdf:
        if len(pdf.pages) > maximo_paginas:
            raise ArquivoIlegivel(f"O PDF tem mais de {maximo_paginas} páginas.")
        try:
            texto = "\n".join(pagina.extract_text() or "" for pagina in pdf.pages)
        except Exception:
            raise ArquivoIlegivel("Não foi possível ler o texto do PDF.") from None
    if not texto.strip():
        raise PrecisaDeOcr("O PDF não tem texto para ler (parece escaneado).")
    return texto


def ler_pdf(
    conteudo: bytes,
    nomes: tuple[str, ...] = (),
    extrator_ocr: Callable[[bytes], Sequence[str]] | None = None,
) -> Leitura:
    try:
        pdf = pdfplumber.open(io.BytesIO(conteudo))
    except Exception:  # pdfminer levanta vários tipos; a mensagem para a pessoa é uma só
        raise ArquivoIlegivel("Não foi possível abrir o PDF. Ele pode estar corrompido ou protegido por senha.") from None
    with pdf:
        if len(pdf.pages) > MAXIMO_PAGINAS:
            raise ArquivoIlegivel(f"O PDF tem mais de {MAXIMO_PAGINAS} páginas.")
        try:
            paginas = [_linhas(p) for p in pdf.pages]
        except Exception:
            raise ArquivoIlegivel("Não foi possível ler o texto do PDF.") from None

    todas = [linha for pagina in paginas for linha in pagina]
    if not todas:
        if extrator_ocr is not None:
            return ler_linhas_ocr(extrator_ocr(conteudo), nomes=nomes)
        raise PrecisaDeOcr("O PDF não tem texto para ler (parece escaneado). É preciso passar por OCR.")
    return _processar_linhas_pdf(todas, nomes=nomes, usou_ocr=False)
