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

NUMERICAS = ["valor", "log_valor", "saida", "hora", "dia_semana", "sem_hora"]
CATEGORICAS = ["mcc", "payment_method"]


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
                "descricao": normalizar_descricao(t.get("description_masked")),
                "mcc": _mcc(t.get("mcc")),
                "payment_method": str(t.get("payment_method") or "OTHER"),
                "valor": valor,
                "log_valor": math.log1p(abs(valor)),
                "saida": float(valor < 0),
                "hora": float(momento.hour),
                "dia_semana": float(momento.weekday()),
                # Muitos extratos trazem só o dia: meia-noite em ponto é "sem horário", não madrugada.
                "sem_hora": float(momento.hour == 0 and momento.minute == 0),
            }
        )
    return pd.DataFrame(linhas, columns=["descricao", *CATEGORICAS, *NUMERICAS])


def aumentar(dados: pd.DataFrame, semente: int) -> tuple[pd.DataFrame, np.ndarray]:
    """Cópias sem MCC e sem horário, como chegam os extratos de banco (OFX e CSV).

    Devolve o quadro aumentado e, para cada linha, o índice da linha original (para repetir os rótulos).
    """
    sorteio = np.random.default_rng(semente)
    indices = np.arange(len(dados))
    sem_mcc = dados.assign(mcc=SEM_MCC)
    sem_hora = sorteio.random(len(dados)) < 0.5
    sem_mcc.loc[sem_hora, ["hora", "sem_hora"]] = [0.0, 1.0]
    return pd.concat([dados, sem_mcc], ignore_index=True), np.concatenate([indices, indices])
