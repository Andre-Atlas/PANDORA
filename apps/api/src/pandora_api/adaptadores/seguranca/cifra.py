"""Cifra simétrica em repouso para segredos pessoais (chaves de Open Finance)."""

from __future__ import annotations

import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_SAL = b"pandora-credenciais-v1"
_TAMANHO_MINIMO_CHAVE = 16


class CifradorFernet:
    """Deriva chaves Fernet de 32 bytes via HKDF-SHA256 com separação de domínio por contexto."""

    def __init__(self, chave: str) -> None:
        segredo = chave.strip()
        if len(segredo) < _TAMANHO_MINIMO_CHAVE:
            raise ValueError(f"A chave de cifragem deve ter ao menos {_TAMANHO_MINIMO_CHAVE} caracteres.")
        self._segredo = segredo.encode("utf-8")

    def __repr__(self) -> str:
        return "CifradorFernet(***)"

    def _fernet(self, contexto: str) -> Fernet:
        kdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=_SAL,
            info=f"pandora:credenciais:{contexto}".encode(),
        )
        return Fernet(base64.urlsafe_b64encode(kdf.derive(self._segredo)))

    def cifrar(self, texto: str, contexto: str = "") -> str:
        return self._fernet(contexto).encrypt(texto.encode("utf-8")).decode("ascii")

    def decifrar(self, token: str, contexto: str = "") -> str:
        try:
            return self._fernet(contexto).decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
            raise ValueError("não foi possível decifrar as credenciais") from exc
