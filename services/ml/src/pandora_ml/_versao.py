"""Helper compartilhado para gerar versões determinísticas de detectores em `pandora_ml`."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

_PACOTE_PADRAO = "0.2.0"
_RAIZ_PACOTE = Path(__file__).resolve().parent


def versao_pacote(nome: str = "pandora-ml") -> str:
    """Resolve a versão instalada do pacote, com fallback determinístico."""
    try:
        return version(nome)
    except PackageNotFoundError:
        return _PACOTE_PADRAO


def hash_arquivos(caminhos: Iterable[Path], base: Path = _RAIZ_PACOTE) -> str:
    """SHA-256[:8] determinístico com separação de fronteiras por caminho relativo e tamanho."""
    resumo = hashlib.sha256()
    for caminho in caminhos:
        try:
            relativo = caminho.resolve().relative_to(base).as_posix()
        except ValueError:
            relativo = caminho.name
        try:
            dados = caminho.read_bytes()
        except OSError:
            resumo.update(f"{relativo}:ausente\0".encode())
            continue
        resumo.update(f"{relativo}:{len(dados)}:".encode())
        resumo.update(dados)
        resumo.update(b"\0")
    return resumo.hexdigest()[:8]


def versao_componente(prefixo: str, caminhos: Iterable[Path]) -> str:
    """Formata `<prefixo>-<versao_pacote>-<hash8>`."""
    return f"{prefixo}-{versao_pacote()}-{hash_arquivos(caminhos)}"
