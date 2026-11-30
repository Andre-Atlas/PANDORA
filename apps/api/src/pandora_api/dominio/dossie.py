"""Dossiê de repactuação (RF12, Lei 14.181/2021): credores, Mínimo Existencial e rascunho de proposta."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.divida import DividaAnalisada, Modalidade
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.raio_x import RaioX
from pandora_api.dominio.transacao import Categoria

PRAZO_MAXIMO_MESES = 60
"""CDC art. 104-A: o plano de pagamento tem prazo máximo de 5 anos."""
FORA_DA_REPACTUACAO = frozenset({Modalidade.FINANCIAMENTO_IMOVEL})


@dataclass(frozen=True)
class PropostaPorCredor:
    divida: DividaAnalisada
    parcela_centavos: int
    meses: int
    saldo_ao_fim_centavos: int
    """O que não cabe em 60 meses com a folga atual."""


@dataclass(frozen=True)
class Dossie:
    gerado_em: datetime
    email: str
    orcamento: Orcamento
    essenciais: tuple[tuple[Categoria, int], ...]
    """Média mensal por categoria essencial, nos meses usados."""
    dividas: tuple[DividaAnalisada, ...]
    fora: tuple[DividaAnalisada, ...]
    proposta: tuple[PropostaPorCredor, ...]
    observacoes: tuple[str, ...]
    entradas: tuple[Entrada, ...]

    @property
    def total_centavos(self) -> int:
        return sum(a.divida.saldo_centavos for a in self.dividas)


def ratear(valor: int, pesos: Sequence[int]) -> list[int]:
    """Divide `valor` na proporção dos pesos, sem sobrar nem faltar centavo (maiores restos)."""
    total = sum(pesos)
    if total <= 0:
        return [0] * len(pesos)
    partes = [valor * p // total for p in pesos]
    restos = sorted(range(len(pesos)), key=lambda i: (-(valor * pesos[i] % total), i))
    for i in restos[: valor - sum(partes)]:
        partes[i] += 1
    return partes


def montar_proposta(dividas: Sequence[DividaAnalisada], folga: int) -> tuple[PropostaPorCredor, ...]:
    """Cada credor recebe a folga na proporção do que tem a receber, sem juros novos."""
    if folga <= 0:
        return ()
    saldos = [a.divida.saldo_centavos for a in dividas]
    disponivel = min(folga, sum(saldos))
    propostas = []
    for analisada, parcela in zip(dividas, ratear(disponivel, saldos), strict=True):
        saldo = analisada.divida.saldo_centavos
        if parcela <= 0:
            propostas.append(PropostaPorCredor(analisada, 0, 0, saldo))
            continue
        meses = min(PRAZO_MAXIMO_MESES, -(-saldo // parcela))
        propostas.append(PropostaPorCredor(analisada, parcela, meses, max(0, saldo - parcela * meses)))
    return tuple(propostas)


def montar_dossie(
    gerado_em: datetime,
    email: str,
    orcamento: Orcamento,
    meses: Sequence[RaioX],
    dividas: Sequence[DividaAnalisada],
) -> Dossie:
    ativas = sorted((a for a in dividas if a.divida.saldo_centavos > 0), key=lambda a: a.divida.credor)
    dentro = tuple(a for a in ativas if a.divida.modalidade not in FORA_DA_REPACTUACAO)
    fora = tuple(a for a in ativas if a.divida.modalidade in FORA_DA_REPACTUACAO)

    usados = [r for r in meses if r.mes in orcamento.meses]
    totais: dict[Categoria, int] = {}
    for raio_x in usados:
        for gasto in raio_x.gastos:
            if gasto.essencial_centavos:
                totais[gasto.categoria] = totais.get(gasto.categoria, 0) + gasto.essencial_centavos
    essenciais = tuple(
        sorted(((c, (v + len(usados) // 2) // len(usados)) for c, v in totais.items()), key=lambda i: -i[1])
    )

    proposta = montar_proposta(dentro, orcamento.folga_centavos)
    observacoes = [
        "Rascunho para levar ao Procon, à Defensoria Pública, ao CEJUSC ou ao consumidor.gov.br. "
        "Os valores são negociados com os credores e podem mudar.",
        "A proposta não acrescenta juros: pede a revisão ou a suspensão dos encargos durante o plano.",
        "Ficam fora da repactuação (CDC art. 104-A, § 1º): crédito com garantia real, financiamento "
        "imobiliário, crédito rural e dívida assumida sem intenção de pagar. Confira cada contrato.",
        "O Mínimo Existencial acima é o gasto essencial real da pessoa. O valor protegido no processo segue "
        "a regulamentação (Decreto 11.150/2022) e a decisão de quem conduz a negociação.",
    ]
    if orcamento.folga_centavos <= 0:
        observacoes.insert(
            0,
            "Hoje não sobra renda depois dos gastos essenciais: não há parcela a propor. Peça orientação à "
            "Defensoria Pública ou ao Procon.",
        )
    elif any(p.saldo_ao_fim_centavos for p in proposta):
        falta = sum(p.saldo_ao_fim_centavos for p in proposta)
        observacoes.insert(
            0,
            f"Com a folga atual, {reais(falta)} não cabem em {PRAZO_MAXIMO_MESES} meses: a proposta precisa "
            "de redução de encargos ou desconto.",
        )
    if any(a.divida.cet_anual is None for a in dentro):
        observacoes.append("Há dívidas sem CET informado. Peça aos credores o contrato e o Custo Efetivo Total.")
    entradas = (*orcamento.entradas, Entrada("Total das dívidas na proposta", reais(
        sum(a.divida.saldo_centavos for a in dentro)
    )))
    return Dossie(
        gerado_em, email, orcamento, essenciais, dentro, fora, proposta, tuple(observacoes), entradas
    )
