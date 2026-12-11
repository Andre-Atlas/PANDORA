"""Parser de CSV e planilha: extratos de banco (; e vírgula, valor brasileiro) e o dataset sintético das personas (#51).

O cabeçalho pode vir depois de linhas de apresentação (nome do banco, agência, período), e o valor pode vir
em duas colunas, uma de crédito e outra de débito.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import datetime

from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import FUSO_DA_PESSOA, Leitura, Origem, Transacao
from pandora_ingestion.mascara import mascarar
from pandora_ingestion.normalizar import (
    aplicar_natureza,
    centavos,
    data_do_texto,
    forma_de_pagamento,
    mcc_valido,
    parcela_da_descricao,
)

COLUNAS = {
    "data": ("posted_at", "data", "data_hora", "data lancamento", "data lançamento", "date", "data movimento",
             "data da transacao", "data mov"),
    "valor": ("amount", "valor", "value", "valor r$", "valor rs", "quantia"),
    "descricao": ("description_masked", "descricao", "descrição", "historico", "histórico", "lancamento",
                  "lançamento", "description", "title", "estabelecimento", "descricao do lancamento"),
    "detalhes": ("detalhes", "detalhe", "complemento", "informações adicionais", "informacoes adicionais", "memo"),
    "natureza": ("tipo", "natureza", "dc", "d/c", "type", "tipo lançamento", "tipo lancamento"),
    "forma": ("payment_method", "forma_pagamento"),
    "mcc": ("mcc",),
    "categoria": ("category", "categoria"),
    "essencial": ("is_essential", "essencial"),
    "conta": ("cartao_ou_conta_id", "conta_id", "conta", "persona_id"),
    "id": ("transaction_id", "id", "fitid", "documento"),
    # Bancos que separam o valor em duas colunas: crédito positivo e débito negativo.
    "credito": ("credito", "creditos", "credito r$", "entrada", "entradas", "valor credito", "credit"),
    "debito": ("debito", "debitos", "debito r$", "saida", "saidas", "valor debito", "debit"),
}
LINHAS_ANTES_DO_CABECALHO = 30
OBRIGATORIAS = ("data", "valor", "descricao")
MAXIMO_AVISOS = 20


def ler_csv(conteudo: bytes, nomes: tuple[str, ...] = ()) -> Leitura:
    texto = _decodificar(conteudo)
    linhas = list(csv.reader(io.StringIO(texto), delimiter=_separador(texto)))
    return ler_linhas(linhas, nomes)


def ler_linhas(linhas: list[list[str]], nomes: tuple[str, ...] = ()) -> Leitura:
    """Linhas de texto já separadas em células (CSV ou planilha) viram transações no esquema único."""
    inicio, indices = _achar_cabecalho(linhas)

    transacoes: list[Transacao] = []
    avisos: list[str] = []
    problemas = 0
    for numero, linha in enumerate(linhas[inicio + 1 :], start=inicio + 2):
        if not any(c.strip() for c in linha):
            continue
        try:
            transacoes.append(_transacao(linha, indices, nomes))
        except _LinhaIgnorada:
            continue
        except ValueError as erro:
            problemas += 1
            if problemas <= MAXIMO_AVISOS:
                avisos.append(f"Linha {numero}: {erro}")  # só o motivo: o conteúdo da linha pode ter PII
    if problemas > MAXIMO_AVISOS:
        avisos.append(f"Mais {problemas - MAXIMO_AVISOS} linha(s) com problema não listadas.")
    if not transacoes:
        raise ArquivoIlegivel("Nenhuma transação pôde ser lida. " + " ".join(avisos[:3]))
    return Leitura(tuple(transacoes), tuple(avisos))


def _achar_cabecalho(linhas: list[list[str]]) -> tuple[int, dict[str, int | None]]:
    """A primeira linha, entre as primeiras, que tem data, descrição e algum valor."""
    for i, linha in enumerate(linhas[:LINHAS_ANTES_DO_CABECALHO]):
        cabecalho = [_nome_de_coluna(c) for c in linha]
        indices = {campo: _indice(cabecalho, opcoes) for campo, opcoes in COLUNAS.items()}
        tem_valor = indices["valor"] is not None or indices["credito"] is not None or indices["debito"] is not None
        if indices["data"] is not None and indices["descricao"] is not None and tem_valor:
            return i, indices
    raise ArquivoIlegivel(
        "Não encontramos as colunas de data, descrição e valor. Se o banco oferecer, envie o extrato em OFX."
    )


def _nome_de_coluna(texto: str) -> str:
    """`Valor (R$)`, `Histórico` e `DATA ` viram `valor r$`, `historico` e `data`."""
    texto = _sem_acento_minusculo(texto.strip().lstrip("\ufeff"))
    texto = re.sub(r"[()\[\]:.]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _decodificar(conteudo: bytes) -> str:
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")  # exportação comum de bancos brasileiros


def _separador(texto: str) -> str:
    # Olha o começo todo, não só a primeira linha: ela pode ser o nome do banco, sem separador nenhum.
    comeco = "\n".join(texto.splitlines()[:LINHAS_ANTES_DO_CABECALHO])
    contagem = {s: comeco.count(s) for s in (";", ",", "\t")}
    return max(contagem, key=lambda s: (contagem[s], s == ","))


def _indice(cabecalho: list[str], opcoes: tuple[str, ...]) -> int | None:
    return next((cabecalho.index(o) for o in map(_nome_de_coluna, opcoes) if o in cabecalho), None)


def _celula(linha: list[str], indice: int | None) -> str:
    return linha[indice].strip() if indice is not None and indice < len(linha) else ""


def _booleano(texto: str) -> bool | None:
    return {"true": True, "1": True, "sim": True, "false": False, "0": False, "nao": False, "não": False}.get(
        texto.lower()
    )


class _LinhaIgnorada(Exception):
    """Linha que o arquivo traz mas que não é movimentação: não vira transação nem aviso."""


_SALDO = re.compile(r"^s\s*a\s*l\s*d\s*o\b")
_NAO_EFETIVADO = re.compile(r"\b(?:rejeitad[oa]s?|nao efetivad[oa]s?)\b")
_DETALHE_COM_HORA = re.compile(r"^(\d{2})/(\d{2})(?:/(\d{2,4}))?\s+(\d{2}):(\d{2})(?::(\d{2}))?\s*(.*)$")


def _sem_acento_minusculo(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _nao_e_movimentacao(descricao: str) -> bool:
    """Linha de saldo (`Saldo do dia`, `S A L D O`) e lançamento que o banco não efetivou (`Pix - Rejeitado`)."""
    texto = _sem_acento_minusculo(descricao).strip()
    return bool(_SALDO.match(texto) or _NAO_EFETIVADO.search(texto))


def _detalhe_com_horario(detalhe: str, publicado: datetime) -> tuple[datetime | None, str]:
    """Extratos que trazem em `Detalhes` o momento do Pix (`05/10 22:20 NOME`), enquanto `Data` é o dia do lançamento.

    Sem o horário, a regra de rajada de madrugada não enxerga nada: todos os lançamentos ficam à meia-noite.
    """
    achada = _DETALHE_COM_HORA.match(detalhe)
    if not achada:
        return None, detalhe
    dia, mes, ano, hora, minuto, segundo, resto = achada.groups()
    try:
        if ano:
            ano_do_pix = int(ano) + (2000 if len(ano) == 2 else 0)
        else:
            ano_do_pix = publicado.year
        momento = datetime(ano_do_pix, int(mes), int(dia), int(hora), int(minuto), int(segundo or 0), tzinfo=FUSO_DA_PESSOA)
        if not ano and momento.date() > publicado.date():
            momento = momento.replace(year=ano_do_pix - 1)  # Pix de dezembro lançado em janeiro
    except ValueError:
        return None, detalhe
    return momento, resto


def _valor(linha: list[str], i: dict[str, int | None]) -> int:
    if i["valor"] is not None:
        return centavos(_celula(linha, i["valor"]))
    credito, debito = _celula(linha, i["credito"]), _celula(linha, i["debito"])
    if credito and centavos(credito) != 0:
        return abs(centavos(credito))
    if debito and centavos(debito) != 0:
        return -abs(centavos(debito))
    raise ValueError("valor vazio.")


def _transacao(linha: list[str], i: dict[str, int | None], nomes: tuple[str, ...]) -> Transacao:
    base = _celula(linha, i["descricao"])
    if not base:
        raise ValueError("descrição vazia.")
    if _nao_e_movimentacao(base):
        raise _LinhaIgnorada
    data_hora = data_do_texto(_celula(linha, i["data"]))
    bruta = base
    detalhe = _celula(linha, i["detalhes"])
    if detalhe:
        momento, resto = _detalhe_com_horario(detalhe, data_hora)
        data_hora = momento or data_hora
        bruta = f"{base} {resto}".strip()
    valor = _valor(linha, i)
    if i["natureza"] is not None:
        valor = aplicar_natureza(valor, _celula(linha, i["natureza"]))
    descricao = mascarar(bruta, nomes)
    forma = forma_de_pagamento(_celula(linha, i["forma"]), bruta)
    categoria = _celula(linha, i["categoria"]).upper() or None
    return Transacao(
        conta_id=_celula(linha, i["conta"]) or "principal",
        data_hora=data_hora,
        valor_centavos=valor,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        descricao_original=bruta,
        origem=Origem.CSV,
        mcc=mcc_valido(_celula(linha, i["mcc"])),
        parcela=parcela_da_descricao(descricao),
        categoria_no_arquivo=categoria if categoria and re.fullmatch(r"[A-Z_]+", categoria) else None,
        essencial_no_arquivo=_booleano(_celula(linha, i["essencial"])),
        id_externo=_celula(linha, i["id"]) or None,
    )
