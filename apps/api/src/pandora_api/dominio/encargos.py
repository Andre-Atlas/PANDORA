"""Encargos (RF03): quanto do que saiu foi só juros, multa, IOF, anuidade ou tarifa.

Reconhecimento pela descrição do lançamento, que é o que extrato e fatura trazem. Pagamento de fatura
e parcela de empréstimo ficam de fora: o extrato não diz quanto deles é juro.
"""

from __future__ import annotations

import re
import unicodedata

from pandora_api.dominio.transacao import Transacao

_ENCARGO = re.compile(r"\b(JUROS|JRS|ENCARGOS?|IOF|MULTA|ANUIDADE|TARIFAS?|CESTA( DE)? SERVICOS?)\b")
_OUTRA_COISA = re.compile(
    r"\bSEM JUROS\b|\b(TRANSITO|DETRAN|DNIT|ESTORNO|FGTS|ONIBUS|METRO|PEDAGIO|ENERGIA|AGUA)\b"
)
"""Multa de trânsito e tarifa de ônibus não são custo de crédito nem de conta bancária."""


def e_encargo(transacao: Transacao) -> bool:
    if transacao.valor_centavos >= 0:
        return False
    texto = unicodedata.normalize("NFKD", transacao.descricao_mascarada).encode("ascii", "ignore").decode().upper()
    return bool(_ENCARGO.search(texto)) and not _OUTRA_COISA.search(texto)
