"""Quanto de um mês que ainda vem já está comprometido com parcelas contratadas (RF13).

Duas fontes: parcelas que aparecem no extrato ou na fatura ("PARC 04/10") e a parcela mensal das
dívidas cadastradas. Uma dívida com o mesmo valor de uma parcela já vista não entra de novo.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.divida import Divida
from pandora_api.dominio.transacao import Transacao

FOLGA_DE_VALOR = 100
"""1/100: dívida e parcela do extrato com valores a até 1% uma da outra são a mesma."""


@dataclass(frozen=True)
class Compromisso:
    descricao: str
    valor_centavos: int
    parcela: int | None
    """Número da parcela no mês consultado, quando se sabe."""
    total: int | None
    origem: str
    """"extrato" ou "divida"."""


@dataclass(frozen=True)
class ComprometidoNoMes:
    mes: str
    itens: tuple[Compromisso, ...]
    piso_centavos: int | None
    """Piso de renda dos meses anteriores; `None` com menos de dois meses fechados."""

    @property
    def total_centavos(self) -> int:
        return sum(c.valor_centavos for c in self.itens)

    @property
    def percentual_do_piso(self) -> Decimal | None:
        if not self.piso_centavos:
            return None
        valor = Decimal(self.total_centavos * 100) / self.piso_centavos
        return valor.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        do_extrato = sum(c.valor_centavos for c in self.itens if c.origem == "extrato")
        return (
            Entrada("Parcelas vistas no extrato ou na fatura", reais(do_extrato)),
            Entrada("Parcelas das dívidas cadastradas", reais(self.total_centavos - do_extrato)),
            Entrada("Piso de renda", reais(self.piso_centavos) if self.piso_centavos else "sem histórico suficiente"),
        )


def comprometido(
    transacoes: Sequence[Transacao], dividas: Sequence[Divida], mes: str, piso_centavos: int | None
) -> ComprometidoNoMes:
    return ComprometidoNoMes(mes, parcelas_do_mes(transacoes, dividas, mes), piso_centavos)


def meses_entre(de: str, para: str) -> int:
    ano_de, mes_de = int(de[:4]), int(de[5:])
    ano_para, mes_para = int(para[:4]), int(para[5:])
    return (ano_para - ano_de) * 12 + mes_para - mes_de


def parcelas_do_mes(transacoes: Sequence[Transacao], dividas: Sequence[Divida], mes: str) -> tuple[Compromisso, ...]:
    saidas = [t for t in transacoes if t.parcela and t.valor_centavos < 0 and t.mes <= mes]
    series: dict[tuple, Transacao] = {}
    for t in saidas:
        texto = " ".join(re.sub(r"\bPARC(ELA)?\b|[\d/]+", " ", t.descricao_mascarada.upper()).split())
        chave = (t.conta_id, texto, t.parcela.total, t.valor_centavos)
        if chave not in series or t.parcela.numero > series[chave].parcela.numero:
            series[chave] = t
    ultimo_mes = max((t.mes for t in transacoes if t.mes <= mes), default=None)
    achados: list[Compromisso] = []
    for (_, texto, total, _), t in series.items():
        numero = t.parcela.numero + meses_entre(t.mes, mes)
        # Série que parou de aparecer antes do fim do histórico foi quitada, renegociada ou cancelada.
        if numero > total or meses_entre(t.mes, ultimo_mes) > 1:
            continue
        achados.append(Compromisso(texto, -t.valor_centavos, numero, total, "extrato"))
    vistos = [c.valor_centavos for c in achados]
    for d in dividas:
        valor = d.parcela_mensal_centavos
        if not valor or not d.saldo_centavos or d.parcelas_restantes == 0:
            continue
        igual = next((v for v in vistos if abs(v - valor) * FOLGA_DE_VALOR <= valor), None)
        if igual is not None:
            vistos.remove(igual)
            continue
        achados.append(Compromisso(d.credor, valor, None, None, "divida"))
    return tuple(sorted(achados, key=lambda c: (-c.valor_centavos, c.descricao)))
