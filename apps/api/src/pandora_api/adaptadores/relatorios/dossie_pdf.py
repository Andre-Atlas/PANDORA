"""PDF do dossiê de repactuação (RF12), com ReportLab.

Nome, CPF e endereço ficam em branco para a pessoa preencher à mão: o PANDORA não guarda esses dados.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pandora_api.dominio.dinheiro import reais, taxa
from pandora_api.dominio.divida import DividaAnalisada, Modalidade
from pandora_api.dominio.dossie import Dossie
from pandora_api.dominio.transacao import Categoria

MODALIDADES = {
    Modalidade.ROTATIVO_CARTAO: "Rotativo do cartão",
    Modalidade.CHEQUE_ESPECIAL: "Cheque especial",
    Modalidade.CREDITO_PESSOAL: "Crédito pessoal",
    Modalidade.CONSIGNADO_INSS: "Consignado INSS",
    Modalidade.CONSIGNADO: "Consignado",
    Modalidade.FINANCIAMENTO: "Financiamento",
    Modalidade.FINANCIAMENTO_IMOVEL: "Financiamento imobiliário",
    Modalidade.SERVICO_ESSENCIAL: "Serviço essencial",
    Modalidade.OUTRA: "Outra",
}
CATEGORIAS = {
    Categoria.MORADIA: "Moradia",
    Categoria.UTILIDADES: "Água, luz, gás e telefone",
    Categoria.ALIMENTACAO: "Alimentação",
    Categoria.SAUDE: "Saúde",
    Categoria.TRANSPORTE: "Transporte",
    Categoria.EDUCACAO: "Educação",
    Categoria.INSUMO_MEI: "Insumos de trabalho",
}


class DossiePdf:
    def gerar(self, dossie: Dossie) -> bytes:
        saida = BytesIO()
        documento = SimpleDocTemplate(
            saida,
            pagesize=A4,
            leftMargin=16 * mm,
            rightMargin=16 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title="Dossiê de repactuação de dívidas (Lei 14.181/2021)",
            author="PANDORA",
        )
        documento.build(_conteudo(dossie, documento.width))
        return saida.getvalue()


def _conteudo(d: Dossie, largura: float) -> list:
    estilos = getSampleStyleSheet()
    normal = ParagraphStyle("texto", parent=estilos["BodyText"], fontSize=9.5, leading=13)
    pequeno = ParagraphStyle("pequeno", parent=normal, fontSize=8, leading=10)
    titulo = estilos["Title"]
    secao = estilos["Heading2"]

    def p(texto: str, estilo=normal) -> Paragraph:
        return Paragraph(escape(texto), estilo)

    def tabela(linhas: list[list[str]], proporcoes: list[float], total: bool = False) -> Table:
        corpo = [[p(c, pequeno) for c in linha] for linha in linhas]
        t = Table(corpo, colWidths=[largura * x for x in proporcoes], repeatRows=1)
        estilo = [
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9a9a9a")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e4da")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]
        if total:
            estilo.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f4f2ec")))
        t.setStyle(TableStyle(estilo))
        return t

    o = d.orcamento
    partes: list = [
        p("Dossiê de repactuação de dívidas", titulo),
        p("Lei 14.181/2021 (superendividamento) · Código de Defesa do Consumidor, arts. 54-A e 104-A"),
        p(f"Gerado em {d.gerado_em:%d/%m/%Y às %H:%M} pelo PANDORA, para a conta {d.email}."),
        Spacer(1, 4 * mm),
        p("1. Identificação (preencha à mão)", secao),
        tabela(
            [["Campo", "Preenchimento"]]
            + [[c, " "] for c in ("Nome completo", "CPF", "Endereço", "Telefone", "Pessoas que dependem da renda")],
            [0.35, 0.65],
        ),
        p("2. Renda e Mínimo Existencial", secao),
    ]
    origem = f"Média dos meses {', '.join(o.meses)}." if o.meses else "Valores informados pela pessoa."
    partes.append(p(origem))
    linhas = [["Item", "Por mês"], ["Renda", reais(o.renda_centavos)]]
    linhas += [[f"Essencial: {CATEGORIAS.get(c, c.value.title())}", reais(v)] for c, v in d.essenciais]
    linhas += [
        ["Mínimo Existencial (gastos essenciais)", reais(o.minimo_existencial_centavos)],
        ["Disponível para as dívidas", reais(max(0, o.folga_centavos))],
    ]
    partes.append(tabela(linhas, [0.65, 0.35], total=True))

    partes.append(p("3. Quadro de credores", secao))
    partes.append(
        tabela(
            [["Credor", "Tipo", "Saldo", "Parcela", "CET a.a.", "Média BCB a.a.", "Atraso"]]
            + [_linha_do_credor(a) for a in d.dividas]
            + [["Total", "", reais(d.total_centavos), "", "", "", ""]],
            [0.24, 0.17, 0.14, 0.12, 0.12, 0.12, 0.09],
            total=True,
        )
    )
    series = sorted({(a.serie.codigo, a.serie.data, a.serie.nome) for a in d.dividas if a.serie})
    partes += [p(f"SGS {codigo} ({data:%d/%m/%Y}): {nome}. Banco Central.", pequeno) for codigo, data, nome in series]
    for a in d.dividas:
        for alerta in a.alertas:
            partes.append(p(f"{a.divida.credor}: {alerta.mensagem}", pequeno))
    if d.fora:
        partes.append(p("Fora da repactuação (CDC art. 104-A, § 1º)", estilos["Heading3"]))
        partes.append(
            tabela(
                [["Credor", "Tipo", "Saldo"]]
                + [[a.divida.credor, MODALIDADES[a.divida.modalidade], reais(a.divida.saldo_centavos)] for a in d.fora],
                [0.5, 0.3, 0.2],
            )
        )

    partes.append(p("4. Rascunho de proposta (prazo máximo de 60 meses)", secao))
    if d.proposta:
        partes.append(
            tabela(
                [["Credor", "Saldo", "Parcela proposta", "Meses", "Fica sem pagar em 60 meses"]]
                + [
                    [
                        x.divida.divida.credor,
                        reais(x.divida.divida.saldo_centavos),
                        reais(x.parcela_centavos),
                        str(x.meses),
                        reais(x.saldo_ao_fim_centavos),
                    ]
                    for x in d.proposta
                ]
                + [["Total", reais(d.total_centavos), reais(sum(x.parcela_centavos for x in d.proposta)), "", ""]],
                [0.3, 0.17, 0.17, 0.1, 0.26],
                total=True,
            )
        )
        partes.append(
            p("A folga mensal é dividida entre os credores na proporção do saldo de cada um.", pequeno)
        )
    partes.append(p("5. Observações", secao))
    partes += [p(f"• {texto}") for texto in d.observacoes]
    partes.append(
        KeepTogether(
            [
                p("6. Como o cálculo foi feito", secao),
                tabela([["Dado", "Valor"]] + [[e.nome, e.valor] for e in d.entradas], [0.65, 0.35]),
                Spacer(1, 10 * mm),
                p("Local e data: ______________________________"),
                Spacer(1, 6 * mm),
                p("Assinatura: ________________________________"),
            ]
        )
    )
    return partes


def _linha_do_credor(a: DividaAnalisada) -> list[str]:
    divida = a.divida
    return [
        divida.credor,
        MODALIDADES[divida.modalidade],
        reais(divida.saldo_centavos),
        reais(divida.parcela_mensal_centavos) if divida.parcela_mensal_centavos else "-",
        taxa(divida.cet_anual, "").strip() if divida.cet_anual is not None else "não informado",
        taxa(a.media_bcb_anual, "").strip() if a.media_bcb_anual is not None else "-",
        f"{divida.dias_atraso} d" if divida.dias_atraso else "-",
    ]
