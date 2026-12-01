"""Renovar um empréstimo para receber um troco: quanto isso custa em reais (RF03, RNF03).

A conta compara o que falta pagar hoje com o total da proposta. A taxa do troco é a que iguala o
dinheiro recebido ao que a pessoa passa a pagar a mais, mês a mês (CET, Res. CMN 4.881/2020).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais, taxa
from pandora_api.dominio.divida import DividaAnalisada
from pandora_api.dominio.erros import DadosInsuficientes
from pandora_api.dominio.financeiro import custo_efetivo_total


@dataclass(frozen=True)
class Proposta:
    troco_centavos: int
    """O dinheiro que cai na conta da pessoa."""
    parcelas: int
    parcela_mensal_centavos: int


@dataclass(frozen=True)
class Renovacao:
    parcelas_atuais: int
    parcela_atual_centavos: int
    falta_pagar_centavos: int
    pagaria_centavos: int
    a_mais_centavos: int
    """Negativo quando a proposta sai mais barata no total."""
    custo_alem_do_troco_centavos: int
    """O que se paga a mais descontado o dinheiro recebido: juros e encargos."""
    meses_a_mais: int
    cet_do_troco_anual: Decimal | None
    """Em % ao ano. Nulo quando não há troco ou algum mês fica mais barato que hoje."""
    media_bcb_anual: Decimal | None
    serie_sgs: str | None
    entradas: tuple[Entrada, ...]


def simular(analisada: DividaAnalisada, proposta: Proposta) -> Renovacao:
    atual = analisada.divida.parcela_mensal_centavos
    faltam = analisada.divida.parcelas_restantes
    if not atual or not faltam:
        raise DadosInsuficientes("Informe o valor da parcela e quantas faltam nesta dívida.")
    falta_pagar = atual * faltam
    pagaria = proposta.parcela_mensal_centavos * proposta.parcelas
    a_mais = pagaria - falta_pagar

    diferencas = [
        (proposta.parcela_mensal_centavos if mes <= proposta.parcelas else 0) - (atual if mes <= faltam else 0)
        for mes in range(1, max(faltam, proposta.parcelas) + 1)
    ]
    cet = None
    if proposta.troco_centavos > 0 and min(diferencas) >= 0 and any(diferencas):
        pagamentos = [(round(mes * 365 / 12), valor) for mes, valor in enumerate(diferencas, start=1) if valor]
        try:
            cet = (custo_efetivo_total(proposta.troco_centavos, pagamentos) * 100).quantize(Decimal("0.01"))
        except ValueError:
            cet = None

    entradas = [
        Entrada(f"Hoje: {faltam} parcelas de {reais(atual)}", reais(falta_pagar)),
        Entrada(f"Proposta: {proposta.parcelas} parcelas de {reais(proposta.parcela_mensal_centavos)}", reais(pagaria)),
        Entrada("Pago a mais = proposta − hoje", reais(a_mais)),
        Entrada("Dinheiro recebido", reais(proposta.troco_centavos)),
        Entrada("Custo = pago a mais − recebido", reais(a_mais - proposta.troco_centavos)),
    ]
    if cet is not None:
        entradas.append(Entrada("Custo efetivo do dinheiro recebido", taxa(cet)))
    serie, media = analisada.serie, analisada.media_bcb_anual
    if serie is not None and media is not None:
        entradas.append(Entrada(f"Média BCB, SGS {serie.codigo} ({serie.data:%m/%Y})", taxa(media)))
    return Renovacao(
        parcelas_atuais=faltam,
        parcela_atual_centavos=atual,
        falta_pagar_centavos=falta_pagar,
        pagaria_centavos=pagaria,
        a_mais_centavos=a_mais,
        custo_alem_do_troco_centavos=a_mais - proposta.troco_centavos,
        meses_a_mais=proposta.parcelas - faltam,
        cet_do_troco_anual=cet,
        media_bcb_anual=media,
        serie_sgs=serie.codigo if serie else None,
        entradas=tuple(entradas),
    )
