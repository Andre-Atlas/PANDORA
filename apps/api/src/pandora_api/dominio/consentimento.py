from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class Finalidade(StrEnum):
    """Para que a pessoa autoriza o uso dos dados (LGPD, art. 7º, I)."""

    DIAGNOSTICO_FINANCEIRO = "diagnostico_financeiro"
    """Ler extratos e faturas para montar o Raio-X. Exigido antes de qualquer upload."""
    CONTATO_DE_CONFIANCA = "contato_de_confianca"
    """Contar a uma pessoa escolhida que algo aconteceu, sem valores nem documentos (RF16)."""
    DIARIO_DE_HUMOR = "diario_de_humor"
    """Guardar como a pessoa se sentiu: dado sensível, usado só para ela mesma (RF15)."""
    PAINEL_DO_CASAL = "painel_do_casal"
    """Mostrar a outra pessoa as metas escolhidas e o saldo previsto somado, nunca os gastos (RF16)."""
    CUIDADO_DELEGADO = "cuidado_delegado"
    """Mostrar a uma cuidadora, só para leitura, o essencial escolhido da conta de uma pessoa idosa (RF16)."""


@dataclass(frozen=True)
class Consentimento:
    id: UUID
    usuario_id: UUID
    finalidade: Finalidade
    versao_termo: str
    aceito_em: datetime
    revogado_em: datetime | None = None

    @property
    def ativo(self) -> bool:
        return self.revogado_em is None

    def revogar(self, quando: datetime) -> Consentimento:
        return self if not self.ativo else replace(self, revogado_em=quando)
