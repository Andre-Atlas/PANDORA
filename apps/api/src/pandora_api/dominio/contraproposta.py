"""Mensagem de contraproposta a um credor, com os valores do método Avalanche (RF17).

O texto é fixo e os números vêm dos motores (RNF03). Nome, CPF e contrato ficam em branco para a pessoa
preencher, e nada é enviado pelo PANDORA. Os trechos de lei citados estão reunidos em
docs/entregas/07-escopo-completo/textos-legais-para-revisao.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.divida import CEM, NOMES_DAS_MODALIDADES, DividaAnalisada, Modalidade, TipoAlerta
from pandora_api.dominio.dossie import FORA_DA_REPACTUACAO, PRAZO_MAXIMO_MESES
from pandora_api.dominio.financeiro import anual_para_mensal, excedente_do_rotativo
from pandora_api.dominio.plano import PlanoCalculado


@dataclass(frozen=True)
class Contraproposta:
    divida: DividaAnalisada
    parcela_centavos: int | None
    """`None` quando não sobra renda para propor uma parcela."""
    meses: int | None
    """Meses para quitar com a parcela e a taxa propostas; `None` se passar de 30 anos."""
    comeca_em: str | None
    """Mês do primeiro pagamento (AAAA-MM), quando o plano só chega a este credor depois."""
    taxa_proposta_anual: Decimal | None
    texto: str
    observacoes: tuple[str, ...]
    entradas: tuple[Entrada, ...]


def meses_para_quitar(saldo: int, parcela: int, taxa_mensal: Decimal) -> tuple[int, int] | None:
    """(meses, juros) pagando sempre a mesma parcela. `None` quando não quita em 30 anos."""
    juros_total = 0
    for mes in range(1, 361):
        juros = arredondar_centavos(Decimal(saldo) * taxa_mensal)
        juros_total += juros
        saldo += juros - parcela
        if saldo <= 0:
            return mes, juros_total
    return None


def _mes(hoje: date, meses_a_frente: int) -> str:
    total = hoje.year * 12 + hoje.month - 1 + meses_a_frente
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def _prazo(meses: int) -> str:
    return f"{meses} {'mês' if meses == 1 else 'meses'}"


def montar_contraproposta(
    analisada: DividaAnalisada, plano: PlanoCalculado, hoje: date
) -> Contraproposta:
    divida = analisada.divida
    pagamentos = plano.simulacao.primeiros_pagamentos.get(divida.id, ())
    parcela = max((valor for _, valor in pagamentos), default=0) or None
    comeca = _mes(hoje, pagamentos[0][0] - 1) if pagamentos and pagamentos[0][0] > 1 else None

    cet, media = divida.cet_anual, analisada.media_bcb_anual
    usa_media = media is not None and (cet is None or media < cet)
    proposta = media if usa_media else cet
    mensal = anual_para_mensal(proposta / CEM) if proposta is not None else Decimal(0)
    quitacao = meses_para_quitar(divida.saldo_centavos, parcela, mensal) if parcela else None
    meses = quitacao[0] if quitacao else None

    nome = NOMES_DAS_MODALIDADES[divida.modalidade].lower()
    linhas = [
        f"Assunto: pedido de renegociação ({nome})",
        "",
        f"À {divida.credor},",
        "",
        "Meu nome é [seu nome completo], CPF [seu CPF]. Tenho com vocês uma dívida de "
        f"{nome} (contrato [número do contrato]). Pelos meus registros, o saldo é de "
        f"{reais(divida.saldo_centavos)}.",
        "",
    ]
    observacoes = ["Confira os dados antes de enviar. O PANDORA não envia a mensagem."]
    if parcela:
        quando = f", a partir de {comeca[5:]}/{comeca[:4]}" if comeca else ""
        linhas += [
            "Fiz meu orçamento preservando o que preciso para viver (mínimo existencial de "
            f"{reais(plano.minimo_existencial_centavos)} por mês). Posso pagar {reais(parcela)} por mês{quando}.",
            "",
            "Minha proposta:",
        ]
        prazo = f", em {_prazo(meses)}" if meses else ""
        linhas.append(f"- parcelas de {reais(parcela)} por mês{prazo};")
        if usa_media:
            referencia = analisada.serie
            linhas.append(
                f"- juros de até {taxa(proposta)}, a média que o Banco Central informa para este tipo de crédito "
                f"(SGS {referencia.codigo}, {referencia.data:%m/%Y});"
            )
        elif proposta is not None:
            linhas.append(f"- juros não maiores que {taxa(proposta)}, com redução se houver oferta para este perfil;")
        else:
            linhas.append("- sem juros novos sobre o saldo;")
        if comeca:
            linhas.append("- suspensão de juros, multa e cobrança até a primeira parcela;")
        linhas.append("- sem multa nem encargos de atraso enquanto as parcelas estiverem em dia.")
        if cet is not None and usa_media:
            linhas += ["", f"Hoje a taxa informada para esta dívida é de {taxa(cet)}."]
    else:
        linhas.append(
            "Hoje não sobra renda depois dos gastos de que preciso para viver (mínimo existencial de "
            f"{reais(plano.minimo_existencial_centavos)} por mês). Peço a suspensão de juros, multa e cobrança "
            "enquanto montamos um plano de pagamento que caiba no meu orçamento."
        )
        observacoes.append(
            "Sem sobra no mês, não há parcela a propor. Peça orientação à Defensoria Pública ou ao Procon."
        )

    excedente = (
        excedente_do_rotativo(divida.saldo_centavos, divida.saldo_original_centavos)
        if divida.modalidade == Modalidade.ROTATIVO_CARTAO and divida.saldo_original_centavos
        else 0
    )
    if excedente:
        linhas += [
            "",
            "Peço também a revisão do saldo: os juros e encargos do rotativo não podem passar do valor original "
            f"da dívida (Lei 14.690/2023, art. 28). Pelos meus registros, o saldo passa desse limite em "
            f"{reais(excedente)}.",
        ]
    if any(a.tipo == TipoAlerta.TETO_CHEQUE_ESPECIAL for a in analisada.alertas):
        linhas += [
            "",
            "Peço também a conferência da taxa: os juros do cheque especial têm limite de 8% ao mês (Resolução "
            "CMN 4.765/2019, art. 3º).",
        ]
    linhas += [
        "",
        "Peço resposta por escrito, com o saldo atualizado, o Custo Efetivo Total e a composição dos encargos "
        "(Código de Defesa do Consumidor, arts. 52 e 54-B).",
    ]
    if divida.modalidade not in FORA_DA_REPACTUACAO:
        linhas.append(
            "Lembro que a lei prevê a repactuação das dívidas de quem não consegue pagar sem comprometer o "
            "mínimo existencial (Código de Defesa do Consumidor, arts. 104-A e 104-C, incluídos pela Lei "
            "14.181/2021)."
        )
    else:
        observacoes.append(
            "Financiamento imobiliário fica fora da repactuação (CDC, art. 104-A, § 1º): a negociação é direta."
        )
    linhas += ["", "[cidade e data]", "[sua assinatura]"]

    if meses and meses > PRAZO_MAXIMO_MESES:
        observacoes.append(
            f"A parcela leva {_prazo(meses)}, mais que os {PRAZO_MAXIMO_MESES} meses do plano de repactuação "
            "da lei: peça também desconto no saldo."
        )
    if parcela and not meses:
        observacoes.append("Com esta taxa a parcela não cobre os juros: peça desconto no saldo.")
    if cet is None:
        observacoes.append("A taxa desta dívida não foi informada. Peça o contrato com o Custo Efetivo Total.")

    entradas = [*analisada.entradas, Entrada("Parcela do método Avalanche", reais(parcela) if parcela else "nenhuma")]
    if parcela and cet is not None and usa_media:
        atual = meses_para_quitar(divida.saldo_centavos, parcela, anual_para_mensal(cet / CEM))
        entradas.append(
            Entrada(
                "Com a taxa atual, a mesma parcela",
                f"quita em {_prazo(atual[0])}, com {reais(atual[1])} de juros" if atual else "não cobre os juros",
            )
        )
    if quitacao:
        entradas.append(
            Entrada("Com a proposta", f"quita em {_prazo(quitacao[0])}, com {reais(quitacao[1])} de juros")
        )
    return Contraproposta(
        analisada,
        parcela,
        meses,
        comeca,
        proposta,
        "\n".join(linhas),
        tuple(observacoes),
        tuple(entradas),
    )
