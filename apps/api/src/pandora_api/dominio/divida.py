"""Dívida e a comparação com a média do Banco Central (RF03)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais, taxa
from pandora_api.dominio.financeiro import anual_para_mensal, excedente_do_rotativo, mensal_para_anual

CEM = Decimal(100)
ORIENTACAO_INFORMAL = "Antes de mudar esse pagamento, procure a Defensoria Pública. Se houver ameaça, ligue 190."
AVISO_CREDITO_INFORMAL = (
    "Cobrar juros acima do que a lei permite é crime de usura (Lei 1.521/1951, art. 4º). Antes de decidir o que "
    "fazer com este empréstimo, procure a Defensoria Pública. Se houver ameaça, ligue 190 e registre ocorrência. "
    "Não enfrente quem emprestou por conta própria."
)
TETO_MENSAL_CHEQUE_ESPECIAL = Decimal(8)
"""Resolução CMN 4.765/2019: no máximo 8% ao mês."""


class Modalidade(StrEnum):
    ROTATIVO_CARTAO = "rotativo_cartao"
    CHEQUE_ESPECIAL = "cheque_especial"
    CREDITO_PESSOAL = "credito_pessoal"
    CONSIGNADO_INSS = "consignado_inss"
    CONSIGNADO = "consignado"
    """Consignado de servidor ou de empresa: o BCB tem séries próprias, que o PANDORA ainda não compara."""
    FINANCIAMENTO = "financiamento"
    FINANCIAMENTO_IMOVEL = "financiamento_imovel"
    SERVICO_ESSENCIAL = "servico_essencial"
    """Luz, água, gás: atraso traz risco de corte."""
    INFORMAL = "informal"
    """Empréstimo com pessoa, fora do sistema financeiro. Fica fora do plano, da carta e da repactuação."""
    OUTRA = "outra"


NOMES_DAS_MODALIDADES: dict[Modalidade, str] = {
    Modalidade.ROTATIVO_CARTAO: "Rotativo do cartão",
    Modalidade.CHEQUE_ESPECIAL: "Cheque especial",
    Modalidade.CREDITO_PESSOAL: "Crédito pessoal",
    Modalidade.CONSIGNADO_INSS: "Consignado INSS",
    Modalidade.CONSIGNADO: "Consignado",
    Modalidade.FINANCIAMENTO: "Financiamento",
    Modalidade.FINANCIAMENTO_IMOVEL: "Financiamento imobiliário",
    Modalidade.SERVICO_ESSENCIAL: "Serviço essencial",
    Modalidade.INFORMAL: "Empréstimo informal (pessoa)",
    Modalidade.OUTRA: "Outra",
}


class OrigemDivida(StrEnum):
    MANUAL = "manual"
    OPEN_FINANCE = "open_finance"


@dataclass(frozen=True)
class Divida:
    id: UUID
    usuario_id: UUID
    credor: str
    modalidade: Modalidade
    saldo_centavos: int
    cet_anual: Decimal | None
    """Em % ao ano. `None` quando a pessoa (ou o banco) não informou."""
    parcela_mensal_centavos: int | None
    parcelas_restantes: int | None
    saldo_original_centavos: int | None
    dias_atraso: int
    origem: OrigemDivida
    criada_em: datetime
    atualizada_em: datetime
    id_externo: str | None = None
    nota: str | None = None
    """Ressalva sobre o dado importado (ex.: a taxa informada não é o CET)."""
    ignorada: bool = False
    """A pessoa disse que esta dívida do banco não conta; a sincronização respeita."""

    @property
    def servico_essencial(self) -> bool:
        return self.modalidade == Modalidade.SERVICO_ESSENCIAL


@dataclass(frozen=True)
class Serie:
    """Último valor publicado de uma série do SGS/BCB."""

    codigo: str
    data: date
    valor: Decimal
    nome: str
    periodo: str
    """"a.a.", "a.m." ou "a.d."."""


SERIES_DA_MODALIDADE: dict[Modalidade, tuple[str, ...]] = {
    Modalidade.ROTATIVO_CARTAO: ("22022", "25477"),
    Modalidade.CHEQUE_ESPECIAL: ("25463",),
    Modalidade.CREDITO_PESSOAL: ("25464",),
    Modalidade.CONSIGNADO_INSS: ("25467",),
}
"""A primeira série de cada modalidade é a usada na comparação anual."""


def media_anual(serie: Serie) -> Decimal:
    """Em % ao ano, convertendo por juros compostos quando o BCB publica ao mês."""
    if serie.periodo == "a.m.":
        return (mensal_para_anual(serie.valor / CEM) * CEM).quantize(Decimal("0.01"))
    return serie.valor


class TipoAlerta(StrEnum):
    RISCO_CORTE = "risco_corte"
    TETO_ROTATIVO = "teto_rotativo"
    TETO_CHEQUE_ESPECIAL = "teto_cheque_especial"
    ACIMA_MEDIA_BCB = "acima_media_bcb"
    TAXA_ESTIMADA = "taxa_estimada"
    TAXA_NAO_INFORMADA = "taxa_nao_informada"
    CREDITO_INFORMAL = "credito_informal"


@dataclass(frozen=True)
class Alerta:
    tipo: TipoAlerta
    mensagem: str


@dataclass(frozen=True)
class DividaAnalisada:
    divida: Divida
    media_bcb_anual: Decimal | None
    serie: Serie | None
    alertas: tuple[Alerta, ...]
    entradas: tuple[Entrada, ...]

    @property
    def cet_usado(self) -> Decimal | None:
        """A taxa que os cálculos usam: a informada ou, sem ela, a média do BCB (com alerta)."""
        return self.divida.cet_anual if self.divida.cet_anual is not None else self.media_bcb_anual

    @property
    def taxa_mensal(self) -> Decimal:
        """Fração ao mês. Zero quando não há taxa nenhuma."""
        return Decimal(0) if self.cet_usado is None else anual_para_mensal(self.cet_usado / CEM)


def analisar(divida: Divida, series: dict[str, Serie]) -> DividaAnalisada:
    codigos = SERIES_DA_MODALIDADE.get(divida.modalidade, ())
    disponiveis = [series[c] for c in codigos if c in series]
    referencia = disponiveis[0] if disponiveis else None
    media = media_anual(referencia) if referencia else None

    entradas = [Entrada("Saldo devedor", reais(divida.saldo_centavos))]
    if divida.cet_anual is not None:
        entradas.append(Entrada("CET informado", taxa(divida.cet_anual)))
    for s in disponiveis:
        rotulo = f"Média BCB, SGS {s.codigo} ({s.data:%m/%Y})"
        entradas.append(Entrada(rotulo, taxa(s.valor, s.periodo)))

    alertas: list[Alerta] = []

    def avisar(tipo: TipoAlerta, mensagem: str) -> None:
        alertas.append(Alerta(tipo, mensagem))

    if divida.servico_essencial and divida.dias_atraso > 0:
        avisar(TipoAlerta.RISCO_CORTE, f"Serviço essencial com {divida.dias_atraso} dia(s) de atraso: risco de corte.")
    if divida.modalidade == Modalidade.INFORMAL:
        avisar(TipoAlerta.CREDITO_INFORMAL, AVISO_CREDITO_INFORMAL)
    if divida.modalidade == Modalidade.ROTATIVO_CARTAO and divida.saldo_original_centavos:
        excedente = excedente_do_rotativo(divida.saldo_centavos, divida.saldo_original_centavos)
        entradas.append(Entrada("Valor original da dívida", reais(divida.saldo_original_centavos)))
        if excedente:
            avisar(
                TipoAlerta.TETO_ROTATIVO,
                f"O saldo passa do teto da Lei 14.690/2023 em {reais(excedente)}: juros e encargos do rotativo "
                "não podem passar de 100% do valor original. Peça a revisão ao banco.",
            )
    if divida.modalidade == Modalidade.CHEQUE_ESPECIAL and divida.cet_anual is not None:
        mensal = anual_para_mensal(divida.cet_anual / CEM) * CEM
        if mensal > TETO_MENSAL_CHEQUE_ESPECIAL + Decimal("0.005"):
            avisar(
                TipoAlerta.TETO_CHEQUE_ESPECIAL,
                f"A taxa equivale a {taxa(mensal, 'a.m.')}, acima do teto de 8% a.m. do cheque especial "
                "(Res. CMN 4.765/2019). Confira o contrato: o CET inclui outros custos além dos juros.",
            )
    if divida.cet_anual is None:
        if media is not None:
            avisar(
                TipoAlerta.TAXA_ESTIMADA,
                "Taxa não informada: os cálculos usam a média do Banco Central. Informe o CET do seu contrato.",
            )
        elif not divida.servico_essencial:
            avisar(TipoAlerta.TAXA_NAO_INFORMADA, "Taxa não informada: os cálculos consideram a dívida sem juros.")
    elif media is not None and divida.cet_anual > media:
        avisar(
            TipoAlerta.ACIMA_MEDIA_BCB,
            f"Seu custo ({taxa(divida.cet_anual)}) está acima da média do Banco Central ({taxa(media)}).",
        )
    return DividaAnalisada(divida, media, referencia, tuple(alertas), tuple(entradas))
