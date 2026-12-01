"""Cofre do Benefício (RF11): o que saiu da conta nas 48 horas depois de o benefício cair.

O PANDORA não vê a conta ao vivo nem bloqueia nada: olha os lançamentos que a pessoa enviou ou
conectou, quando ela abre o app.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from pandora_api.dominio.apostas import Detector, e_aposta, horario_conhecido
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Transacao

LIMITE_CENTAVOS = 5_000
"""Só saídas acima de R$ 50 entram."""
HORAS_DE_VIGIA = 48
DIAS_OLHADOS = 70
"""Dois pagamentos mensais, com folga para o extrato que chega depois."""

_BENEFICIO = re.compile(
    r"\b(?:BOLSA ?FAMILIA|AUXILIO (?:BRASIL|EMERGENCIAL|GAS|DOENCA)|BPC|LOAS|INSS|BENEFICIO|APOSENTADORIA|"
    r"SEGURO.?DESEMPREGO)\b"
)


@dataclass(frozen=True)
class SaidaVigiada:
    data_hora: datetime
    descricao: str
    valor_centavos: int
    """Positivo: quanto saiu."""
    aposta: bool


@dataclass(frozen=True)
class CreditoDeBeneficio:
    data_hora: datetime
    descricao: str
    valor_centavos: int
    saidas: tuple[SaidaVigiada, ...]

    @property
    def saiu_centavos(self) -> int:
        return sum(s.valor_centavos for s in self.saidas)

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        quando = self.data_hora.astimezone(FUSO_DA_PESSOA)
        return (
            Entrada(f"Benefício que entrou em {quando:%d/%m/%Y}", reais(self.valor_centavos)),
            Entrada(
                f"Saídas acima de {reais(LIMITE_CENTAVOS)} nas {HORAS_DE_VIGIA} horas seguintes ({len(self.saidas)})",
                reais(self.saiu_centavos),
            ),
        )


def e_beneficio(t: Transacao) -> bool:
    if t.valor_centavos <= 0:
        return False
    sem_acento = unicodedata.normalize("NFKD", t.descricao_mascarada).encode("ascii", "ignore").decode()
    return bool(_BENEFICIO.search(sem_acento.upper()))


def vigiar(transacoes: Sequence[Transacao], detector: Detector, agora: datetime) -> tuple[CreditoDeBeneficio, ...]:
    """Os benefícios recentes, do mais novo para o mais antigo, com o que saiu depois de cada um."""
    hoje = agora.astimezone(FUSO_DA_PESSOA).date()
    saidas = sorted(
        (t for t in transacoes if t.valor_centavos < -LIMITE_CENTAVOS), key=lambda t: (t.data_hora, str(t.id))
    )
    creditos = []
    for credito in sorted(filter(e_beneficio, transacoes), key=lambda t: (t.data_hora, str(t.id)), reverse=True):
        if not 0 <= (hoje - credito.data_hora.astimezone(FUSO_DA_PESSOA).date()).days <= DIAS_OLHADOS:
            continue
        creditos.append(
            CreditoDeBeneficio(
                credito.data_hora,
                credito.descricao_mascarada,
                credito.valor_centavos,
                tuple(
                    SaidaVigiada(s.data_hora, s.descricao_mascarada, -s.valor_centavos, bool(e_aposta(s, detector)))
                    for s in saidas
                    if _dentro(credito.data_hora, s.data_hora)
                ),
            )
        )
    return tuple(creditos)


def _dentro(credito: datetime, saida: datetime) -> bool:
    """Sem hora em um dos lados, vale o calendário: o dia do crédito e os dois seguintes."""
    if horario_conhecido(credito) and horario_conhecido(saida):
        return timedelta(0) <= saida - credito <= timedelta(hours=HORAS_DE_VIGIA)
    dias = (saida.astimezone(FUSO_DA_PESSOA).date() - credito.astimezone(FUSO_DA_PESSOA).date()).days
    return 0 <= dias <= HORAS_DE_VIGIA // 24
