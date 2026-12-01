"""Histórico de execuções por fonte: quem disparou, quando, como terminou. Sem conteúdo de página."""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pandora_rag.config import DATA_DIR

EXECUCOES_PATH = DATA_DIR / "execucoes.jsonl"
_escrita = threading.Lock()

# resultado
ATUALIZADA, SEM_MUDANCA, FALHOU, EM_ANDAMENTO, REVERTIDA = "atualizada", "sem mudança", "falha", "recusada: já em andamento", "revertida"
# origem
AGENDA, WEBHOOK, MANUAL = "agenda", "webhook", "manual"


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Execucao:
    fonte_id: str
    origem: str
    resultado: str
    inicio: str = field(default_factory=agora)
    fim: str = ""
    coleta: str = ""
    trechos_entraram: int = 0
    trechos_mudaram: int = 0
    trechos_sairam: int = 0
    erro: str = ""
    """Só o tipo e a mensagem da exceção, truncada."""

    @property
    def ok(self) -> bool:
        return self.resultado in (ATUALIZADA, SEM_MUDANCA, REVERTIDA)


def registrar(execucao: Execucao, caminho: Path | None = None) -> None:
    caminho = caminho or EXECUCOES_PATH
    execucao.fim = execucao.fim or agora()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with _escrita, caminho.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(execucao), ensure_ascii=False) + chr(10))


def ler(caminho: Path | None = None, fonte_id: str | None = None) -> list[Execucao]:
    caminho = caminho or EXECUCOES_PATH
    if not caminho.exists():
        return []
    lidas = [Execucao(**json.loads(x)) for x in caminho.read_text(encoding="utf-8").splitlines() if x]
    return [e for e in lidas if fonte_id is None or e.fonte_id == fonte_id]
