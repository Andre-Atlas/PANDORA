"""Features do classificador. O treino, a avaliação e o serviço usam estas mesmas funções.

Uma transação é um dicionário com `description_masked`, `mcc`, `payment_method`, `amount` (em reais,
negativo para saída) e `posted_at` (ISO 8601 ou `datetime`, no horário da pessoa).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SEM_MCC = "0000"
_FUSO = ZoneInfo("America/Sao_Paulo")
_NAO_LETRA = re.compile(r"[^A-Z ]+")

NUMERICAS = ["valor", "log_valor", "saida", "hora", "dia_semana", "sem_hora", "pessoa_fisica"]
CATEGORICAS = ["mcc", "payment_method"]


_CPF = re.compile(r"[*•x]{3}\.?\d{3}\.?\d{3}-?[*•x]{2}|(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)", re.IGNORECASE)
_NOME_MASCARADO = re.compile(r"\bPIX\s*-\s*\*{3}\s*-\s*\*{3}", re.IGNORECASE)
"""Como a máscara da ingestão deixa um Pix a pessoa: `Transferência enviada pelo Pix - *** - *** - BANCO`."""


def pessoa_fisica(texto: object) -> bool:
    """O destinatário é uma pessoa: o texto do banco traz CPF (mascarado ou não) ou o nome já mascarado.

    Precisa do texto bruto: a normalização tira dígitos e símbolos, e com eles o CPF.
    """
    bruto = str(texto or "")
    return bool(_CPF.search(bruto) or _NOME_MASCARADO.search(bruto))


_NOME_ANTES_DO_CPF = re.compile(r"-\s*[^-]+?\s*-\s*(?=[*•x]{3}\.?\d{3}\.?\d{3}-?[*•x]{2})", re.IGNORECASE)


def sem_nome_de_pessoa(texto: object) -> str:
    """Tira o nome que vem antes do CPF (`Pix - Fulana Souza - •••.123.456-•• - BANCO`).

    Nome de pessoa não diz a categoria e, se entrar no vocabulário, atrapalha: um sobrenome conhecido fazia
    "ELISABETE SILVA" parecer texto conhecido, e o "BET" do nome virava aposta.
    """
    return _NOME_ANTES_DO_CPF.sub("- ", str(texto or ""))


def normalizar_descricao(texto: object) -> str:
    """Maiúsculas, sem acento, sem números (códigos de loja e parcelas não dizem a categoria)."""
    sem_acento = unicodedata.normalize("NFKD", str(texto or "").upper())
    limpo = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(_NAO_LETRA.sub(" ", limpo).split())


def _momento(valor: object) -> datetime:
    momento = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor))
    return momento.astimezone(_FUSO) if momento.tzinfo else momento


def _mcc(valor: object) -> str:
    texto = str(valor or "").strip()
    return texto.zfill(4) if texto.isdigit() else SEM_MCC


def quadro(transacoes: Iterable[Mapping[str, object]]) -> pd.DataFrame:
    linhas = []
    for t in transacoes:
        valor = float(t.get("amount") or 0)
        momento = _momento(t["posted_at"])
        linhas.append(
            {
                "descricao": normalizar_descricao(sem_nome_de_pessoa(t.get("description_masked"))),
                "mcc": _mcc(t.get("mcc")),
                "payment_method": str(t.get("payment_method") or "OTHER"),
                "valor": valor,
                "log_valor": math.log1p(abs(valor)),
                "saida": float(valor < 0),
                "hora": float(momento.hour),
                "dia_semana": float(momento.weekday()),
                # Muitos extratos trazem só o dia: meia-noite em ponto é "sem horário", não madrugada.
                "sem_hora": float(momento.hour == 0 and momento.minute == 0),
                "pessoa_fisica": float(pessoa_fisica(t.get("description_masked"))),
            }
        )
    return pd.DataFrame(linhas, columns=["descricao", *CATEGORICAS, *NUMERICAS])


def aumentar(dados: pd.DataFrame, semente: int) -> tuple[pd.DataFrame, np.ndarray]:
    """Cópias sem MCC e sem horário, como chegam os extratos de banco (OFX e CSV), e os Pix reescritos
    no texto que os bancos usam (`no_formato_dos_bancos`).

    Devolve o quadro aumentado e, para cada linha, o índice da linha original (para repetir os rótulos).
    """
    sorteio = np.random.default_rng(semente)
    indices = np.arange(len(dados))
    sem_mcc = dados.assign(mcc=SEM_MCC)
    sem_hora = sorteio.random(len(dados)) < 0.5
    sem_mcc.loc[sem_hora, ["hora", "sem_hora"]] = [0.0, 1.0]
    de_banco, origem_banco = no_formato_dos_bancos(dados, sorteio)
    return (
        pd.concat([dados, sem_mcc, de_banco], ignore_index=True),
        np.concatenate([indices, indices, origem_banco]),
    )


# Bancos de destino, como aparecem no CSV do Nubank. O gerador escreve "PIX ENVIADO CONTATO 04": sem esta
# cópia, as palavras do banco (CONTA, PAGAMENTOS, AGENCIA) eram novidade para o modelo e puxavam o Pix a pessoa
# para categorias de gasto, como Saúde (bateria com extrato real, #154).
_BANCOS = (
    "NU PAGAMENTOS IP", "BCO DO BRASIL S A", "ITAU UNIBANCO S A", "CAIXA ECONOMICA FEDERAL", "BCO BRADESCO S A",
    "MERCADO PAGO IP LTDA", "CLOUDWALK IP LTDA", "PICPAY", "BCO INTER S A", "BCO SANTANDER BRASIL S A",
)
_PREFIXO_PIX = re.compile(r"^PIX (ENVIADO|RECEBIDO)(?: PARA| DE)? (.+)$")
_PARA_PESSOA = re.compile(r"\b(?:CONTATO|CONJUGE)\b")
"""Só onde o rótulo não depende de quem recebe. `PESSOA FISICA` é o agiota (Dívida): com nome fictício, ensinaria
que Pix a pessoa é dívida."""
def no_formato_dos_bancos(dados: pd.DataFrame, sorteio: np.random.Generator) -> tuple[pd.DataFrame, np.ndarray]:
    """Os `PIX ENVIADO X` e `PIX RECEBIDO X` do gerador, reescritos como no CSV do Nubank (já normalizado):
    `TRANSFERENCIA ENVIADA PELO PIX <destino> <BANCO> AGENCIA CONTA`, sem MCC e sem horário.

    Pix a contato ou cônjuge fica sem o nome, como chega à feature, e com `pessoa_fisica=1`;
    Pix a empresa mantém o nome dela. O rótulo continua o da linha original.
    """
    linhas, origem = [], []
    for i, (descricao, pix) in enumerate(zip(dados["descricao"], dados["payment_method"] == "PIX", strict=True)):
        achada = _PREFIXO_PIX.match(descricao) if pix else None
        if not achada:
            continue
        sentido, destino = achada.groups()
        pessoa = bool(_PARA_PESSOA.search(destino))
        verbo = "ENVIADA" if sentido == "ENVIADO" else "RECEBIDA"
        banco = _BANCOS[sorteio.integers(len(_BANCOS))]
        if pessoa:
            # O nome sai em `sem_nome_de_pessoa` (texto do banco) ou na máscara da ingestão (`***`, sem agência).
            texto = f"TRANSFERENCIA {verbo} PELO PIX {banco}" + (" AGENCIA CONTA" if sorteio.random() < 0.5 else "")
        else:
            texto = f"TRANSFERENCIA {verbo} PELO PIX {destino} {banco} AGENCIA CONTA"
        linha = dados.iloc[i].copy()
        linha["descricao"] = texto
        linha["mcc"] = SEM_MCC
        linha[["hora", "sem_hora"]] = [0.0, 1.0]
        linha["pessoa_fisica"] = float(pessoa)
        linhas.append(linha)
        origem.append(i)
    return pd.DataFrame(linhas, columns=dados.columns).reset_index(drop=True), np.array(origem, dtype=int)
