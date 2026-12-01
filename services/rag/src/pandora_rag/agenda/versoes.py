"""Versões anteriores de uma fonte, para voltar atrás.

Antes de recoletar, guarda o texto extraído, o bruto e a entrada do lock da fonte. `restaurar` devolve a
mais recente e a tira da pilha, então chamar duas vezes volta duas versões.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pandora_rag.config import DATA_DIR, LOCK_PATH, RAW_DIR, TEXT_DIR
from pandora_rag.ingest.collect import ler_lock, salvar_lock

VERSOES_DIR = DATA_DIR / "versoes"
GUARDAR = 5


class SemVersaoAnterior(LookupError):
    pass


def _pilha(fonte_id: str, raiz: Path) -> list[Path]:
    pasta = raiz / fonte_id
    return sorted(p for p in pasta.iterdir() if p.is_dir()) if pasta.exists() else []


def guardar(fonte_id: str, bruto: Path, texto_dir: Path = TEXT_DIR, lock_path: Path = LOCK_PATH,
            raiz: Path = VERSOES_DIR, carimbo: str | None = None) -> Path | None:
    """Guarda a versão atual. Sem texto extraído ainda, não há o que guardar (primeira coleta)."""
    texto = texto_dir / f"{fonte_id}.jsonl"
    if not texto.exists():
        return None
    carimbo = carimbo or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destino = raiz / fonte_id / carimbo
    destino.mkdir(parents=True)
    shutil.copy2(texto, destino / "texto.jsonl")
    if bruto.exists():
        shutil.copy2(bruto, destino / ("bruto" + bruto.suffix))
    entrada = ler_lock(lock_path)["fontes"].get(fonte_id, {})
    (destino / "lock.json").write_text(json.dumps(entrada, ensure_ascii=False, indent=1), encoding="utf-8")
    for velha in _pilha(fonte_id, raiz)[:-GUARDAR]:
        shutil.rmtree(velha)
    return destino


def descartar_ultima(fonte_id: str, raiz: Path = VERSOES_DIR) -> None:
    """Quando a coleta não mudou nada, a cópia que acabou de ser guardada não serve para nada."""
    pilha = _pilha(fonte_id, raiz)
    if pilha:
        shutil.rmtree(pilha[-1])


def disponiveis(fonte_id: str, raiz: Path = VERSOES_DIR) -> int:
    return len(_pilha(fonte_id, raiz))


def restaurar(fonte_id: str, bruto: Path, texto_dir: Path = TEXT_DIR, lock_path: Path = LOCK_PATH,
              raiz: Path = VERSOES_DIR) -> None:
    pilha = _pilha(fonte_id, raiz)
    if not pilha:
        raise SemVersaoAnterior(fonte_id)
    origem = pilha[-1]
    shutil.copy2(origem / "texto.jsonl", texto_dir / f"{fonte_id}.jsonl")
    guardado = next(origem.glob("bruto.*"), None)
    if guardado:
        shutil.copy2(guardado, bruto)
    lock = ler_lock(lock_path)
    lock["fontes"][fonte_id] = json.loads((origem / "lock.json").read_text(encoding="utf-8"))
    salvar_lock(lock, lock_path)
    shutil.rmtree(origem)
