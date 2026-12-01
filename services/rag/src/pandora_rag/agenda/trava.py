"""Uma execução por fonte de cada vez. A trava é um arquivo criado de forma atômica, então vale entre as
threads do serviço e o `pandora-rag` rodando em outro processo (agenda do sistema, por exemplo)."""
from __future__ import annotations

import os
import re
import time
from contextlib import contextmanager
from pathlib import Path

from pandora_rag.config import DATA_DIR

TRAVAS_DIR = DATA_DIR / "travas"
VALIDADE_S = 2 * 3600
"""Trava mais velha que isso é de um processo que morreu: pode ser retomada."""


class JaEmExecucao(RuntimeError):
    pass


@contextmanager
def trava_da_fonte(fonte_id: str, pasta: Path | None = None, validade_s: float = VALIDADE_S, relogio=time.time):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", fonte_id):
        raise ValueError("id de fonte inválido")
    pasta = pasta or TRAVAS_DIR
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"{fonte_id}.lock"
    for _ in range(2):
        try:
            fd = os.open(arquivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                velha = relogio() - arquivo.stat().st_mtime > validade_s
            except FileNotFoundError:
                continue  # soltaram agora: tenta de novo
            if not velha:
                raise JaEmExecucao(fonte_id) from None
            arquivo.unlink(missing_ok=True)
    else:
        raise JaEmExecucao(fonte_id)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        arquivo.unlink(missing_ok=True)
