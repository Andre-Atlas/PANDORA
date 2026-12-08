"""Pseudônimo de quem está do outro lado de um Pix: distingue pessoas sem guardar o documento (RNF01)."""

from __future__ import annotations

import hashlib
import hmac
from uuid import UUID


class PseudonimoHmac:
    """HMAC-SHA256 do CPF ou CNPJ com chave do servidor, separado por usuário.

    Um hash simples de CPF se quebra testando todos os números; com a chave fora do banco, não. O mesmo
    destinatário vira valores diferentes em contas diferentes, para não ligar uma pessoa à outra.
    """

    def __init__(self, chave: str) -> None:
        self._chave = hmac.new(chave.encode(), b"pandora:contraparte:v1", hashlib.sha256).digest()

    def __repr__(self) -> str:
        return "PseudonimoHmac(***)"

    def __call__(self, usuario_id: UUID, documento: str) -> str | None:
        digitos = "".join(c for c in documento if c.isdigit())
        if len(digitos) not in (11, 14):  # documento incompleto ou mascarado juntaria pessoas diferentes
            return None
        return hmac.new(self._chave, f"{usuario_id}:{digitos}".encode(), hashlib.sha256).hexdigest()
