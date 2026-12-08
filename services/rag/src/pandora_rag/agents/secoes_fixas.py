"""Textos fixos dos temas em que o modelo não escreve.

Acompanham a crise ligada a apostas, a recusa de recomendação de investimento, a promessa de ganho alto, o
relato de golpe, a decisão grande depois da saída do emprego e a simulação, a troca de dívida, o pagamento mínimo
e o fôlego sem salário pedidos na conversa. Toda afirmação sobre regra cita o trecho do acervo que a sustenta; sem o
trecho, o parágrafo fica de fora. Os números vêm da própria pergunta ou de quem chamou, que os calculou
(RNF03). Os textos estão reunidos em docs/entregas/07-escopo-completo/textos-legais-para-revisao.md.
"""
from __future__ import annotations

import re

from pandora_rag.agents.models import (
    AntecipacaoContexto,
    CuidadoContexto,
    DescontosContexto,
    EstadoMultiagente,
    FolegoContexto,
    GastosContexto,
    MinimoContexto,
    PalavraContexto,
    SimulacaoContexto,
    TaxaReferencia,
    TrocaContexto,
)
from pandora_rag.agents.tools import (
    RE_TAREFA_PAGA,
    _normalizar_texto,
    detectar_inducao_cvm,
    detectar_sinais_crise,
    relato_de_golpe,
    sobre_loja_falsa,
)
from pandora_rag.generate.answer import Citacao
from pandora_rag.generate.revisadas import (
    LEI_DA_USURA,
    Paragrafo,
    pergunta_sobre_agiota,
    secoes_com_fonte,
)

Secao = tuple[str, tuple[Paragrafo, ...]]

_PROTECAO_DAS_APOSTAS: Secao = (
    "COMO SE PROTEGER DAS APOSTAS",
    (
        Paragrafo(
            "As apostas on-line estão proibidas no Brasil desde 25/09/2026: nenhum site pode oferecer aposta de "
            "quota fixa (MP 1.394/2026, art. 1º) [{0}]. Se um site ainda pedir dinheiro, não envie Pix, TED nem boleto.",
            (("mpv-1394", "Art. 1º Ficam proibidas"),),
        ),
        Paragrafo(
            "Bancos não podem processar pagamentos para essas apostas, só o que for para encerrar e devolver "
            "dinheiro a quem apostou (art. 14) [{0}].",
            (("mpv-1394", "Art. 14. Ressalvadas as transações"),),
            essencial=False,
        ),
        Paragrafo(
            "No aplicativo do banco, baixe o limite do Pix para a noite. Entre 20h e 6h há um teto de R$ 1.000,00 "
            "para pagamentos a outras pessoas físicas [{0}], e um aumento que você pedir só vale depois de pelo "
            "menos 24 horas (Resolução BCB 142/2021, art. 2º) [{1}].",
            (
                ("bcb-142", "I - limite máximo de R$1.000,00"),
                ("bcb-142", "II - prazo mínimo de vinte e quatro horas"),
            ),
            essencial=False,
        ),
        Paragrafo(
            "A autoexclusão valia para as casas autorizadas, que perderam a autorização com a medida (art. 4º) [{0}]. "
            "Hoje a proteção está em bloquear no banco e no celular e em pedir apoio.",
            (("mpv-1394", "Art. 4º As concessões"),),
            essencial=False,
        ),
        Paragrafo("No celular, apague os aplicativos e atalhos de aposta.", essencial=False),
        Paragrafo(
            "Nas redes sociais, deixe de seguir quem divulga apostas, não clique nem compartilhe essas publicações e "
            "marque que não tem interesse [{0}].",
            (("sus-apostas", "A campanha também recomenda medidas"),),
            essencial=False,
        ),
        Paragrafo(
            "O SUS atende de graça e com sigilo pelo aplicativo Meu SUS Digital, você e quem convive com você [{0}].",
            (("sus-apostas", "Desde março deste ano, o SUS oferece atendimento remoto"),),
            essencial=False,
        ),
        Paragrafo("No PANDORA, ligue a Pausa Noturna na aba Guardião.", essencial=False),
    ),
)

_CRITERIOS_DE_INVESTIMENTO: Secao = (
    "DE ONDE VÊM OS CRITÉRIOS",
    (
        Paragrafo(
            "Indicar onde investir é consultoria, atividade privativa de quem a CVM autoriza (Resolução CVM "
            "19/2021, art. 2º) [{0}]. Por isso explico as classes e os critérios, sem apontar produto nem banco.",
            (("cvm-19", "A consultoria de valores mobiliários é atividade privativa"),),
            essencial=False,
        ),
        Paragrafo(
            "Liquidez é a capacidade de transformar o investimento em dinheiro, a um valor justo [{0}]. Para a "
            "reserva de emergência, o Banco Central orienta liquidez alta e risco baixo [{1}].",
            (
                ("bcb-caderno", "LIQUIDEZ Significa"),
                ("bcb-caderno", "Dica: aplique sua reserva de emergência"),
            ),
        ),
        Paragrafo(
            "Títulos públicos têm a garantia do Tesouro Nacional, o chamado risco soberano [{0}].",
            (("investidor-titulos-publicos", "Por serem garantidos pelo Tesouro Nacional"),),
            essencial=False,
        ),
        Paragrafo(
            "O FGC cobre até R$ 250 mil por CPF e por instituição em títulos bancários, com teto de R$ 1 milhão a "
            "cada quatro anos [{0}].",
            (("investidor-titulos-bancarios", "O FGC funciona como um mecanismo"),),
            essencial=False,
        ),
        Paragrafo(
            "O Tesouro Selic é pós-fixado: acompanha a taxa Selic e oscila pouco no dia a dia [{0}].",
            (("investidor-titulos-publicos", "Tesouro Selic: É o título"),),
            essencial=False,
        ),
        Paragrafo(
            "No Tesouro Direto, o resgate pedido antes das 13h passou a ser pago no mesmo dia, em condições normais "
            "de mercado (notícia de 2021) [{0}].",
            (("tesouro-resgate-d0", "A partir de hoje (13)"),),
            essencial=False,
        ),
        Paragrafo(
            "Liquidez alta, risco baixo e rendimento alto nunca vêm juntos numa instituição séria. Se alguém "
            "prometer os três, desconfie [{0}].",
            (("bcb-caderno", "Liquidez alta, risco baixo"),),
            essencial=False,
        ),
    ),
)

_EMPRESTIMO_INFORMAL: Secao = (
    "EMPRÉSTIMO COM PESSOA",
    (
        Paragrafo("O empréstimo informal ficou fora da ordem de pagamento.", essencial=False),
        Paragrafo(
            "Cobrar juros acima do que a lei permite é crime de usura (Lei 1.521/1951, art. 4º) [{0}].",
            (LEI_DA_USURA,),
            essencial=False,
        ),
        Paragrafo(
            "Antes de mudar esse pagamento, procure a Defensoria Pública. Se houver ameaça, ligue 190. Não "
            "enfrente quem emprestou.",
            essencial=False,
        ),
    ),
)

_RE_VAI_MANDAR_EXTRATO = re.compile(
    r"\b(?:vou|quero|posso|como)\s+(?:eu\s+)?(?:te\s+)?(?:mando|mandar|envio|enviar|mostro|mostrar)\b"
    r"[^.?!]{0,30}?\b(?:fotos?|prints?|extratos?)\b"
)
_ONDE_MANDAR = (
    "Mande as fotos na tela Início, no botão de enviar extrato. Pode escolher várias de uma vez. Depois eu mostro "
    "o que achei."
)
_ENVIO_DO_EXTRATO: Secao = ("COMO ENVIAR O EXTRATO", (Paragrafo(_ONDE_MANDAR, essencial=False),))

_LOJA_FALSA: Secao = (
    "A LOJA ERA FALSA",
    (
        Paragrafo(
            "O direito de desistir da compra em 7 dias (CDC, art. 49) vale para loja de verdade [{0}]. Num golpe não há "
            "para quem devolver: o caminho é pedir a devolução do Pix ao seu banco.",
            (("cdc", "Art. 49. O consumidor pode desistir do contrato"),),
            essencial=False,
        ),
        Paragrafo(
            "Anúncio falso é feito para parecer verdadeiro. Guarde os prints e denuncie o anúncio e o perfil na rede "
            "onde apareceram.",
            essencial=False,
        ),
        Paragrafo(
            "Contar em casa é escolha sua. O PANDORA só avisa o contato de confiança que você mesmo cadastrar.",
            essencial=False,
        ),
    ),
)

_TAREFA_PAGA: Secao = (
    "TAREFA PAGA É GOLPE",
    (
        Paragrafo("Pagar para começar a ganhar é golpe.", essencial=False),
        Paragrafo(
            "Mostram um saldo que só sai depois de uma taxa. Paga a primeira, pedem outra, e o saldo nunca é seu.",
            essencial=False,
        ),
        Paragrafo(
            "Não pague mais nada, mesmo que prometam devolver tudo. Se pagou por Pix, peça a devolução no app do banco "
            "e registre boletim de ocorrência.",
            essencial=False,
        ),
    ),
)

# --- Promessa de ganho -------------------------------------------------------------------------------

_RE_TAXA_PROMETIDA = re.compile(
    r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?|um)\s*(?:%|por\s*cento)\s*"
    r"(?:de\s+(?:lucro|retorno|ganho|rendimento|juros)\s+)?(?:ao|por|a\s+cada|todo|no)\s+(dia|semana|mes)\b"
)
_RE_FALA_DE_GANHO = re.compile(
    r"\b(?:promet\w+|lucr\w+|retorno|rende|rendem|render|rendendo|rendimentos?|ganho|ganhar|ganha|garantid[oa]s?)\b"
)
_RE_CUSTO_DE_DIVIDA = re.compile(
    r"\b(?:rotativo|cart(?:ao|oes)|emprestimos?|dividas?|cheque\s+especial|consignado|financiamento|faturas?|"
    r"parcelas?|multa|mora|atraso|cobr\w+)\b"
)
_PERIODOS = {"dia": (365, "ao dia"), "semana": (52, "por semana"), "mes": (12, "ao mês")}
_PISO_SEM_SELIC = 30.0
"""Sem a Selic, só uma promessa acima disto (% ao ano) é tratada como ganho alto."""


def _numero(valor: float, casas: int = 0) -> str:
    return f"{valor:,.{casas}f}".replace(",", "@").replace(".", ",").replace("@", ".")


def _reais(valor: float) -> str:
    return f"R$ {_numero(valor, 2)}"


def _prazo(meses: int) -> str:
    anos, resto = divmod(meses, 12)
    if resto or not anos:
        return f"{meses} {'mês' if meses == 1 else 'meses'}"
    return f"{anos} {'ano' if anos == 1 else 'anos'}"


def promessa_de_ganho(consulta: str, selic: TaxaReferencia | None) -> Secao | None:
    """A taxa prometida, posta em um ano e comparada com a Selic. None quando não há promessa alta."""
    norm = _normalizar_texto(consulta)
    achado = _RE_TAXA_PROMETIDA.search(norm)
    if not achado or not _RE_FALA_DE_GANHO.search(norm) or _RE_CUSTO_DE_DIVIDA.search(norm):
        return None
    taxa = 1.0 if achado.group(1) == "um" else float(achado.group(1).replace(",", "."))
    vezes, periodo = _PERIODOS[achado.group(2)]
    anual = ((1 + taxa / 100) ** vezes - 1) * 100
    selic_anual = selic.valor if selic and selic.unidade == "% a.a." and selic.valor > 0 else None
    if anual <= (2 * selic_anual if selic_anual else _PISO_SEM_SELIC):
        return None
    escrita = _numero(taxa, 0 if taxa == int(taxa) else 2)
    texto = f"Prometer {escrita}% {periodo}, somando ganho sobre ganho, é o mesmo que {_numero(anual)}% ao ano."
    if selic_anual:
        texto += (
            f" A Selic, a taxa básica de juros do país, está em {_numero(selic_anual, 2)}% ao ano "
            f"(ref. {selic.referencia}): a promessa é {_numero(anual / selic_anual)} vezes isso."
        )
    return (
        "PROMESSA DE GANHO COMPARADA À SELIC",
        (
            Paragrafo(texto, essencial=False),
            Paragrafo(
                "Rendimento alto, sem risco e com o dinheiro disponível não existe em instituição séria [{0}].",
                (("bcb-caderno", "Liquidez alta, risco baixo"),),
                essencial=False,
            ),
            Paragrafo(
                "Promessa assim é o formato de pirâmide e de golpe: não envie dinheiro e guarde as mensagens.",
                essencial=False,
            ),
        ),
    )


# --- Simulação ---------------------------------------------------------------------------------------


def simulacao(s: SimulacaoContexto) -> tuple[Secao, str]:
    """A seção com os números calculados pela API e a versão falada dela."""
    partes = []
    if s.aporte_mensal:
        partes.append(f"{_reais(s.aporte_mensal)} no fim de cada mês")
    if s.valor_inicial:
        partes.append(f"{_reais(s.valor_inicial)} de início")
    linhas = [f"Com {' e '.join(partes) or 'o valor informado'}, mantendo as taxas de hoje:"]
    cenarios = sorted(s.cenarios, key=lambda c: c.meses)
    for c in cenarios:
        linhas.append(f"Em {_prazo(c.meses)}, você deposita {_reais(c.aportado)}.")
        for classe in c.classes:
            texto = f"{_prazo(c.meses)} · {classe.nome}: {_reais(classe.liquido)} líquidos"
            if classe.poder_de_compra is not None:
                texto += f", que valem {_reais(classe.poder_de_compra)} em dinheiro de hoje"
            linhas.append(f"{texto}.")
    if s.inflacao_anual_pct is not None:
        linhas.append(f"A inflação usada é o IPCA dos últimos 12 meses ({_numero(s.inflacao_anual_pct, 2)}%).")
    paragrafos = [Paragrafo(linha, essencial=False) for linha in linhas]

    maior = cenarios[-1]
    poupanca = next((c for c in maior.classes if c.classe == "poupanca"), None)
    outras = [c for c in maior.classes if c.classe != "poupanca"]
    if poupanca:
        paragrafos += [
            Paragrafo(
                "A poupança segue uma regra própria: com a Selic acima de 8,5% ao ano, rende 0,5% ao mês mais a TR; "
                "abaixo disso, 70% da Selic mais a TR [{0}].",
                (("investidor-titulos-bancarios", "Rentabilidade: O rendimento é definido por lei"),),
                essencial=False,
            ),
            Paragrafo(
                "Ela não paga Imposto de Renda; um CDB paga, com alíquota que cai com o tempo [{0}].",
                (("investidor-titulos-bancarios", "Diferente da poupança, aqui incide"),),
                essencial=False,
            ),
        ]
        if outras:
            melhor = max(outras, key=lambda c: c.liquido)
            diferenca = melhor.liquido - poupanca.liquido
            if diferenca > 0:
                texto = (
                    f"Com as taxas de hoje, em {_prazo(maior.meses)} a poupança termina com {_reais(diferenca)} a "
                    f"menos que {melhor.nome}, já descontado o imposto."
                )
            else:
                texto = (
                    f"Com as taxas de hoje, em {_prazo(maior.meses)} a poupança não termina atrás: fica "
                    f"{_reais(-diferenca)} à frente de {melhor.nome}, já descontado o imposto."
                )
            paragrafos.append(Paragrafo(texto, essencial=False))
    paragrafos += [
        Paragrafo(
            "Siglas: Selic é a taxa básica de juros do país; CDI é a taxa dos empréstimos entre bancos, que anda "
            "junto da Selic; IPCA é o índice oficial da inflação; IR é o Imposto de Renda.",
            essencial=False,
        ),
        Paragrafo(
            "É conteúdo educativo sobre classes gerais, não recomendação de investimento. As taxas mudam, e a conta "
            "não inclui IOF, taxas de custódia ou de administração nem a TR.",
            essencial=False,
        ),
    ]
    falado = ", ".join(f"{c.nome} {_reais(c.liquido)}" for c in maior.classes)
    resumo = f"Em {_prazo(maior.meses)}, depositando {_reais(maior.aportado)}, líquido: {falado}. É só uma simulação."
    return ("SIMULAÇÃO COM AS TAXAS DE HOJE", tuple(paragrafos)), resumo


# --- Troca de dívida ---------------------------------------------------------------------------------


def troca(t: TrocaContexto) -> tuple[Secao, str]:
    """A conta da troca feita pela API, com a condição do limite junto, e a versão falada."""
    *antes, ultima = [f"{d.credor} ({_reais(d.mensal)})" for d in t.dividas]
    hoje = f"{'; '.join(antes)} e {ultima}" if antes else ultima
    linhas = [f"Hoje você paga {_reais(t.mensal_hoje)} por mês em {hoje}."]
    if any(d.so_juros for d in t.dividas):
        linhas.append("Parte disso é só juro: paga todo mês e o saldo não cai.")
    de_onde = "a taxa que você informou" if t.taxa_informada else "a taxa do consignado que você já tem"
    sinal = "a menos" if t.diferenca_mensal >= 0 else "a mais"
    linhas.append(
        f"Um empréstimo novo de {_reais(t.valor)} em {_prazo(t.meses)}, a {_numero(t.juros_mensal_pct, 2)}% ao mês "
        f"({de_onde}), teria parcela de {_reais(t.parcela)}: {_reais(abs(t.diferenca_mensal))} {sinal} por mês."
    )
    atual = f"Em {_prazo(t.meses)}, os juros do empréstimo novo somam {_reais(t.juros_novo)}."
    atual += f" Seguindo como hoje, os juros somariam {_reais(t.juros_no_prazo_hoje)}"
    atual += f" e você ainda deveria {_reais(t.ainda_deve_no_prazo)}." if t.ainda_deve_no_prazo > 0 else "."
    linhas.append(atual)
    if t.meses_pagando_o_mesmo:
        linhas.append(
            f"Se continuar separando os mesmos {_reais(t.mensal_hoje)} por mês no empréstimo novo, você quita em "
            f"{_prazo(t.meses_pagando_o_mesmo)}."
        )
    resumo = f"A parcela nova seria {_reais(t.parcela)}, {_reais(abs(t.diferenca_mensal))} {sinal} por mês."
    if t.mensal_se_voltar is not None:
        if t.limite_novo:
            limite = f"reduzir o limite do cheque especial para {_reais(t.limite_novo)}"
        else:
            limite = "cancelar o limite do cheque especial"
        linhas.append(
            f"Condição: no mesmo dia, peça ao banco para {limite}. Se o limite voltar a ser usado, o mês passa a "
            f"{_reais(t.mensal_se_voltar)} e a dívida a {_reais(t.divida_se_voltar)}."
        )
        resumo += f" A condição é {limite} no mesmo dia."
    paragrafos = [Paragrafo(linha, essencial=False) for linha in linhas]
    paragrafos += [
        Paragrafo(
            "Outra saída é a portabilidade, sem usar margem consignável: levar o empréstimo para um banco com juros "
            "menores. Na mesma modalidade, o valor e o prazo novos não podem passar do saldo e do prazo que faltam "
            "(Resolução CMN 5.057/2022, art. 6º) [{0}].",
            (("cmn-5057", "O valor e o prazo da operação na instituição proponente"),),
            essencial=False,
        ),
        Paragrafo(
            "Antes de assinar, peça o Custo Efetivo Total (CET) por escrito: a conta acima usa só os juros. Em "
            "Dívidas, o simulador de troca deixa mudar a taxa, o prazo e o limite.",
            essencial=False,
        ),
    ]
    return ("TROCA DE DÍVIDA, NA CONTA", tuple(paragrafos)), resumo


# --- Pagamento mínimo da fatura ----------------------------------------------------------------------


_MARCA_DO_TETO = ("lei-14690", "§ 1º Se os limites referidos no caput deste artigo não forem aprovados")
_MINIMO_SEM_VALOR: Secao = (
    "SE PAGAR SÓ O MÍNIMO",
    (
        Paragrafo(
            "O que não for pago vai para o rotativo, o crédito mais caro do cartão. Pagando a fatura inteira até o "
            "vencimento, nada vai para ele.",
            essencial=False,
        ),
        Paragrafo(
            "Os juros e encargos do rotativo não podem passar do valor original da dívida (Lei 14.690/2023, art. 28, "
            "§ 1º) [{0}]: ainda assim ela pode dobrar.",
            (_MARCA_DO_TETO,),
            essencial=False,
        ),
        Paragrafo(
            "Para ver os seus números, pergunte com o valor (“e se eu pagar o mínimo de uma fatura de 600 reais?”) "
            "ou abra Dívidas e depois Minha fatura.",
            essencial=False,
        ),
    ),
)


def minimo(m: MinimoContexto) -> tuple[Secao, str]:
    """A conta do pagamento mínimo feita pela API, com o teto de juros da lei, e a versão falada."""
    pagamento = f"Pagando {_reais(m.minimo)} de uma fatura de {_reais(m.fatura)}"
    linhas = [f"{pagamento}, {_reais(m.no_rotativo)} vão para o rotativo, o crédito mais caro do cartão."]
    if not m.minimo_informado:
        linhas.append("Usei 15% da fatura como mínimo: confira o valor escrito na sua.")
    linhas.append(
        f"A taxa média do rotativo no Banco Central ({m.referencia}) é de {_numero(m.taxa_anual_pct, 2)}% ao ano. "
        f"Em um mês, os juros sobre essa parte seriam de cerca de {_reais(m.juros_do_mes)}: ela viraria "
        f"{_reais(m.proxima)}, sem contar compras novas."
    )
    paragrafos = [Paragrafo(linha, essencial=False) for linha in linhas]
    quando = ""
    if m.meses_ate_teto:
        quando = f" Sem pagar nada, esse limite chega em cerca de {_prazo(m.meses_ate_teto)}."
    paragrafos += [
        Paragrafo(
            "Os juros e encargos do rotativo não podem passar do valor original da dívida (Lei 14.690/2023, "
            f"art. 28, § 1º) [{{0}}]: {_reais(m.no_rotativo)} podem virar no máximo "
            f"{_reais(m.no_rotativo + m.teto_juros)}.{quando}",
            (_MARCA_DO_TETO,),
            essencial=False,
        ),
        Paragrafo(
            "Pagando a fatura inteira até o vencimento, nada vai para o rotativo. A conta não inclui IOF nem multa.",
            essencial=False,
        ),
        Paragrafo(
            "Em Dívidas, a tela Minha fatura refaz a conta com outro valor e mostra as parcelas dos próximos meses.",
            essencial=False,
        ),
    ]
    resumo = (
        f"Pagando o mínimo, {_reais(m.no_rotativo)} vão para o rotativo, com cerca de {_reais(m.juros_do_mes)} "
        "de juros em um mês."
    )
    return ("SE PAGAR SÓ O MÍNIMO", tuple(paragrafos)), resumo


# --- Fôlego sem salário ------------------------------------------------------------------------------

_TITULO_DO_FOLEGO = "QUANTO TEMPO O DINHEIRO DURA"
_FOLEGO_SEM_DADOS: Secao = (
    _TITULO_DO_FOLEGO,
    (
        Paragrafo(
            "Para fazer a conta, preciso de quanto você tem disponível hoje e de quanto custa um mês das despesas "
            "essenciais.",
            essencial=False,
        ),
        Paragrafo(
            "Abra Início, depois “Saí do emprego” e a aba Fôlego: preencha os dois valores e o seguro-desemprego, "
            "se houver.",
            essencial=False,
        ),
    ),
)


def folego(f: FolegoContexto) -> tuple[Secao, str]:
    """O prazo calculado pela API, com o que entrou na conta, e a versão falada."""
    com_seguro = bool(f.parcelas_do_seguro and f.parcela_do_seguro)
    partes = f"Com {_reais(f.caixa)} disponíveis e despesas essenciais de {_reais(f.essencial)} por mês"
    if com_seguro:
        parcelas = "parcela" if f.parcelas_do_seguro == 1 else "parcelas"
        partes += (
            f", mais {f.parcelas_do_seguro} {parcelas} de {_reais(f.parcela_do_seguro)} do seguro-desemprego"
        )
    if f.passa_do_teto:
        prazo = "mais de 10 anos"
    else:
        prazo = f"cerca de {_numero(f.meses, 0 if f.meses == int(f.meses) else 1)} {'mês' if f.meses <= 1 else 'meses'}"
    linhas = [f"{partes}, o dinheiro dura {prazo}, sem nenhum corte e sem contar rendimento."]
    if com_seguro:
        linhas.append(
            f"Enquanto o seguro entra, saem {_reais(f.sai_antes)} por mês do que está guardado. Depois dele, "
            f"{_reais(f.sai_depois)}."
        )
    if f.reavaliar_no_mes:
        linhas.append(
            f"Marque o mês {f.reavaliar_no_mes} para rever o plano: é o primeiro sem o seguro-desemprego."
        )
    if not com_seguro:
        linhas.append("Não contei seguro-desemprego. Se você for receber, informe as parcelas na tela.")
    linhas.append(
        "Os valores vieram do seu perfil e do seu extrato: confira. Em Início, “Saí do emprego”, aba Fôlego, dá "
        "para corrigir e testar cortes."
    )
    resumo = f"O seu dinheiro dura {prazo}, sem nenhum corte."
    return (_TITULO_DO_FOLEGO, tuple(Paragrafo(linha, essencial=False) for linha in linhas)), resumo


# --- Decisões grandes depois da saída ----------------------------------------------------------------

_OPCOES_DE_DECISAO = {
    "amortizar": re.compile(
        r"\b(?:amortiz\w+|abater|abato|quitar|quito)\b[^.?!]{0,50}?\b(?:financiamento|apartamento|casa|imovel)\b|"
        r"\b(?:financiamento|apartamento)\b[^.?!]{0,40}?\b(?:amortiz\w+|abater|quitar)\b"
    ),
    "previdencia": re.compile(r"\bprevidencia\b(?!\s+social)"),
    "negocio": re.compile(
        r"\bfranquia\b(?!\s+d[eo]s?\s+(?:seguro|carro|dados|internet|bagagem))|"
        r"\b(?:abr(?:ir|o)|mont(?:ar|o)|(?:entr(?:ar|o)|investir|invisto)\s+(?:em|num|no))\s+"
        r"(?:um\s+|uma\s+|meu\s+)?(?:proprio\s+)?(?:negocio|sociedade|empresa|loja)\b"
    ),
}
_RE_ESCOLHA = re.compile(r"\b(?:melhor|devo|vale\s+a\s+pena|compensa|ou)\b")
_RE_PEDE_OPINIAO = re.compile(r"\b(?:melhor|devo|vale\s+a\s+pena|compensa)\b")
_RE_DINHEIRO_DA_SAIDA = re.compile(
    r"\b(?:rescisao|rescisorias?|multa\s+(?:do\s+fgts|dos?\s+40|rescisoria)|indenizacao|"
    r"dinheiro\s+da\s+(?:demissao|saida))\b"
)


def comparacao_de_decisoes(consulta: str) -> Secao | None:
    """Como comparar o que fazer com um dinheiro grande, sem apontar uma saída. None fora desse caso."""
    norm = _normalizar_texto(consulta)
    opcoes = {nome for nome, padrao in _OPCOES_DE_DECISAO.items() if padrao.search(norm)}
    entre_opcoes = len(opcoes) >= 2 and _RE_ESCOLHA.search(norm)
    com_o_acerto = opcoes and _RE_DINHEIRO_DA_SAIDA.search(norm) and _RE_PEDE_OPINIAO.search(norm)
    if not (entre_opcoes or com_o_acerto):
        return None
    linhas = [
        (
            "Primeiro, garanta o dinheiro do tempo sem salário. O que vira parcela antecipada, plano com carência "
            "ou negócio pode não voltar quando você precisar."
        ),
        (
            "Faça as mesmas perguntas para cada opção: quanto do seu dinheiro vai nela? Quando ele volta? Dá para "
            "perder? Quais são as taxas? Com quantos meses de fôlego você fica?"
        ),
    ]
    if "amortizar" in opcoes:
        linhas.append(
            "Abater o financiamento diminui a parcela ou o prazo, mas o dinheiro entregue ao banco não paga o "
            "mercado do mês. Em geral, é decisão para depois de voltar a ter renda. Peça as contas por escrito."
        )
    if "previdencia" in opcoes:
        linhas.append(
            "Na previdência, peça por escrito a carência para resgatar, as taxas de administração e de "
            "carregamento e o imposto cobrado se tirar antes."
        )
    if "negocio" in opcoes:
        linhas.append(
            "No negócio, faça a conta supondo que o dinheiro não volta. Se for franquia, peça a Circular de Oferta "
            "de Franquia, fale com quem já tem uma unidade e leia com calma antes de pagar qualquer valor."
        )
    linhas.append(
        "Uma regra que protege: nenhuma decisão acima de R$ 5.000,00 nos primeiros 60 dias depois da saída. "
        "Oferta que vence em poucos dias é motivo para parar."
    )
    linhas.append(
        "No PANDORA, em Início, abra “Saí do emprego” e a aba Decisões: as opções passam pela mesma conta, com os "
        "seus números."
    )
    return ("COMPARE ANTES DE DECIDIR", tuple(Paragrafo(linha, essencial=False) for linha in linhas))


# --- Descontos no benefício --------------------------------------------------------------------------

_BENEFICIO = r"(?:beneficio|pensao|aposentadoria|inss)"
_RE_DESCONTO_NO_BENEFICIO = re.compile(
    rf"\bdescont\w+\b[^.?!]{{0,80}}?\b{_BENEFICIO}\b|\b{_BENEFICIO}\b[^.?!]{{0,80}}?\bdescont\w+\b"
)
_TITULO_DOS_DESCONTOS = "DESCONTOS NO BENEFÍCIO"


def pergunta_de_desconto_no_beneficio(consulta: str) -> bool:
    return bool(_RE_DESCONTO_NO_BENEFICIO.search(_normalizar_texto(consulta)))


def _lista(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _nome_do_desconto(descricao: str) -> str:
    return descricao.strip()


def descontos_no_beneficio(d: DescontosContexto | None) -> tuple[Secao, str]:
    """Os passos para contestar o que a pessoa não reconhece, com os números que a API achou no extrato."""
    paragrafos: list[Paragrafo] = []
    resumo = "Confira o extrato de empréstimo no Meu INSS, ou ligue 135, e peça ao banco o cancelamento."
    if d is not None:
        de = "Na conta de " + d.de if d.de else "No seu extrato"
        nomes = _lista([f"{_nome_do_desconto(x.descricao)} ({_reais(x.valor)})" for x in d.itens])
        paragrafos.append(
            Paragrafo(
                f"{de}, repetem-se por {d.meses} meses: {nomes}. Somam {_reais(d.mensal)} por mês e {_reais(d.total)} "
                "até agora. Eu só vejo que o desconto se repete: quem sabe se foi autorizado é a titular do benefício.",
                essencial=False,
            )
        )
        resumo = (
            f"Há descontos que se repetem, {_reais(d.mensal)} por mês. Confira no Meu INSS ou ligue 135 e peça o "
            "cancelamento ao banco."
        )
    paragrafos += [
        Paragrafo(
            "Comece pelo Extrato de Empréstimo Consignado no Meu INSS: ele mostra o que está ligado ao benefício e "
            "ajuda a achar o que a titular não reconhece [{0}]. Se preferir falar com uma pessoa, ligue 135 [{1}].",
            (
                ("inss-consignacao", "A consulta permite verificar os empréstimos vinculados ao benefício"),
                ("inss-consignacao", "Para consultar informações com segurança acesse o Meu INSS ou ligue 135."),
            ),
        ),
        Paragrafo(
            "Se não reconhece o contrato, entre em contato com a instituição financeira responsável, peça o "
            "cancelamento e a devolução dos valores, quando cabível, e guarde protocolos, contratos e mensagens [{0}].",
            (("inss-consignacao", "Solicite o cancelamento e a devolução dos valores"),),
        ),
        Paragrafo(
            "Peça ao banco a cópia do contrato: entre os documentos que ele envia ao INSS estão o contrato e a "
            "autorização do desconto [{0}].",
            (("inss-consignacao", "Entre eles estão o contrato"),),
            essencial=False,
        ),
        Paragrafo(
            "Bloqueie o benefício para novos empréstimos no Meu INSS: o próprio INSS recomenda mantê-lo bloqueado e "
            "liberar só quando houver intenção de contratar [{0}]. O bloqueio vale na hora [{1}].",
            (
                ("inss-consignacao", "A recomendação é manter o benefício bloqueado"),
                ("inss-bloqueio-consignado", "ocorrem de forma imediata"),
            ),
            essencial=False,
        ),
        Paragrafo(
            "Se não resolver, registre a reclamação no consumidor.gov.br [{0}]. Dá para procurar também o Procon, a "
            "Defensoria Pública e os Juizados Especiais Cíveis [{1}].",
            (
                ("inss-bloqueio-consignado", "A reclamação pode ser registrada no Portal do Consumidor"),
                ("inss-consignacao", "Também é possível buscar orientação junto aos órgãos de defesa do consumidor"),
            ),
            essencial=False,
        ),
        Paragrafo(
            "No PANDORA, a titular pode deixar quem cuida dela ver esses descontos, só para leitura: Início, depois "
            "Cuidado, aba Quem cuida de mim.",
            essencial=False,
        ),
    ]
    return (_TITULO_DOS_DESCONTOS, tuple(paragrafos)), resumo


# --- Pedido de dinheiro por telefone -----------------------------------------------------------------

_RE_CONTATO = r"(?:lig\w+|telefon\w+|mensagens?|whatsapp|zap|sms|e-?mail|recebi)"
_RE_COBRANCA = (
    r"(?:pix|transfer\w+|deposit\w+|pagar|pagamento|taxa|boleto|cortad\w+|cancelad\w+|bloquead\w+|suspens\w+|"
    r"perd\w+\s+(?:o\s+|a\s+)?(?:beneficio|pensao|aposentadoria))"
)
_RE_LIGACAO_DO_INSS = re.compile(
    rf"\b{_RE_CONTATO}\b[^.?!]{{0,80}}?\b(?:inss|previdencia)\b[^.?!]{{0,120}}?\b{_RE_COBRANCA}\b|"
    rf"\b(?:inss|previdencia)\b[^.?!]{{0,80}}?\b{_RE_CONTATO}\b[^.?!]{{0,120}}?\b{_RE_COBRANCA}\b"
)
_RE_PEDIDO_EM_NOME_DE_ALGUEM = re.compile(
    r"\b(?:pix|dinheiro|transferencia|transferir|deposit\w+|emprestimo|emprestar)\b[^.?!]{0,100}?"
    r"\b(?:urgente|urgencia|agora|rapido|hoje|imediatamente|socorro|emergencia)\b|"
    r"\b(?:urgente|urgencia|agora|rapido|hoje|imediatamente|socorro|emergencia)\b[^.?!]{0,100}?"
    r"\b(?:pix|dinheiro|transferencia|transferir|deposit\w+|emprestimo|emprestar)\b"
)
_RE_EM_NOME_DE = re.compile(
    r"\bem\s+nome\s+d[aeo]\s+\w+|\bdizendo\s+(?:que\s+)?(?:e|era|sou)\s+(?:a\s+|o\s+)?(?:minha|meu|filh|neto|neta|sobrinh)|"
    r"\bse\s+passando\s+por\b|\b(?:disse|falou)\s+(?:que\s+)?(?:e|era)\s+(?:a\s+|o\s+)?(?:minha|meu|filh|neto|neta)\b|"
    r"\bsou\s+(?:a\s+|o\s+)?(?:sua\s+|seu\s+)?(?:filh|net|sobrinh)"
)
_TITULO_DO_TELEFONE = "NÃO FAÇA O PIX"
_PIX_DA_NOITE = Paragrafo(
    "No aplicativo do banco, baixe o limite do Pix para a noite: entre 20h e 6h há um teto de R$ 1.000,00 para "
    "pagamentos a outras pessoas físicas [{0}], e um aumento que você pedir só vale depois de pelo menos 24 horas "
    "(Resolução BCB 142/2021, art. 2º) [{1}].",
    (
        ("bcb-142", "I - limite máximo de R$1.000,00"),
        ("bcb-142", "II - prazo mínimo de vinte e quatro horas"),
    ),
    essencial=False,
)


def pedido_por_telefone(consulta: str) -> str | None:
    """`inss` para a ligação de falso INSS, `parente` para pedido urgente em nome de alguém da família."""
    norm = _normalizar_texto(consulta)
    if _RE_LIGACAO_DO_INSS.search(norm):
        return "inss"
    if _RE_PEDIDO_EM_NOME_DE_ALGUEM.search(norm) and _RE_EM_NOME_DE.search(norm):
        return "parente"
    return None


def _palavra(p: PalavraContexto | None) -> Paragrafo:
    if p is not None and p.combinada:
        dica = f" O lembrete que vocês deixaram: “{p.dica}”." if p.dica else ""
        return Paragrafo(
            "Peça a palavra que a família combinou. Quem é da família sabe. Se a pessoa não souber, é golpe."
            + dica,
            essencial=False,
        )
    return Paragrafo(
        "Combinem em família uma palavra que só vocês conhecem e peçam por ela em qualquer pedido de dinheiro. No "
        "PANDORA, em Início, Cuidado, aba Quem cuida de mim, registre que ela existe e deixe uma dica. O app não "
        "guarda a palavra.",
        essencial=False,
    )


def pedido_de_dinheiro_por_telefone(tipo: str, palavra: PalavraContexto | None) -> tuple[Secao, str]:
    """Texto curto e calmo, para ler ou ouvir. A conta nunca é de quem liga: quem ouve desliga e confere."""
    if tipo == "inss":
        paragrafos = [
            Paragrafo("É golpe. Desligue o telefone agora e não faça nenhum Pix.", essencial=False),
            Paragrafo(
                "Ninguém do INSS pede senha, código nem pagamento por telefone: desconfie de quem pede senha do Gov.br "
                "ou códigos recebidos por SMS [{0}] e de quem cobra valores adiantados [{1}].",
                (
                    ("inss-consignacao", "Nunca forneça sua senha do Gov.br"),
                    ("inss-consignacao", "cobrem valores antecipados para liberar crédito"),
                ),
            ),
            Paragrafo(
                "Para conferir, ligue você mesma para o 135 ou abra o Meu INSS, nunca pelo número de quem ligou [{0}].",
                (("inss-consignacao", "Para consultar informações com segurança acesse o Meu INSS ou ligue 135."),),
            ),
            _palavra(palavra),
            _PIX_DA_NOITE,
            Paragrafo(
                "Se já fez o Pix, ligue agora para o seu banco e peça a devolução (MED). Guarde a hora, o valor e o "
                "comprovante, e registre boletim de ocorrência.",
                essencial=False,
            ),
        ]
        resumo = "É golpe. Desligue o telefone e não faça nenhum Pix. Para conferir, ligue você mesma para o 135."
    else:
        paragrafos = [
            Paragrafo("Pare. Não faça o Pix agora, mesmo que a história seja urgente.", essencial=False),
            _palavra(palavra),
            Paragrafo(
                "Desligue e ligue de volta para o número que você já tem da pessoa, ou fale com outra pessoa da "
                "família. Golpista cria pressa para você não conferir.",
                essencial=False,
            ),
            _PIX_DA_NOITE,
            Paragrafo(
                "Se já fez o Pix, ligue agora para o seu banco e peça a devolução (MED). Guarde a hora, o valor e o "
                "comprovante, e registre boletim de ocorrência.",
                essencial=False,
            ),
        ]
        resumo = "Pare. Não faça o Pix. Desligue e ligue de volta para o número que você já tem da pessoa."
    return (_TITULO_DO_TELEFONE, tuple(paragrafos)), resumo


# --- Custo do cuidado e saída do parcelamento ----------------------------------------------------------

_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_TITULO_DO_CUIDADO = "QUANTO CUSTA CUIDAR"
_RE_CUIDAR_DE_ALGUEM = re.compile(
    r"\bcuid\w+\s+(?:\w+\s+){0,3}?(?:minha|meu|da|do|de)\s+(?:mae|pai|avo|vo|vovo|sogr[ao]|idos[oa]|pais)\b|"
    r"\b(?:cuidadora|cuidador)\b"
)
_RE_SOBRECARGA = re.compile(
    r"\b(?:esgotad\w+|exaust\w+|sobrecarreg\w+|estafad\w+|burnout|cansad\w+|nao\s+aguento|sem\s+forcas|"
    r"nao\s+tenho\s+tempo\s+pra\s+mim)\b"
)


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _mes(mes: str) -> str:
    return f"{_MESES[int(mes[5:7]) - 1]}/{mes[:4]}"


_CEAF: tuple[Paragrafo, ...] = (
    Paragrafo(
        "Os remédios para Alzheimer podem vir do SUS: o Ministério da Saúde oferece donepezila, memantina, "
        "rivastigmina e galantamina, conforme o protocolo clínico da doença [{0}]. Quando a pessoa se encaixa, "
        "esse gasto sai da conta.",
        (("sus-alzheimer", "o SUS oferece outros medicamentos para o tratamento da doença"),),
    ),
    Paragrafo(
        "Eles são entregues pelo Componente Especializado da Assistência Farmacêutica (CEAF), que garante o "
        "tratamento conforme os protocolos [{0}]. O pedido é feito na unidade de dispensação definida pela "
        "Secretaria Estadual de Saúde, presencialmente ou pelo site dela [{1}].",
        (
            ("sus-ceaf-faq", "prevê a garantia do tratamento dos pacientes"),
            ("sus-ceaf-faq", "A solicitação e a renovação podem ser feitas presencialmente"),
        ),
    ),
    Paragrafo(
        "Os documentos podem vir de médico particular, desde que sigam o protocolo [{0}], e o laudo (LME) e a "
        "receita podem ser preenchidos por médico de qualquer especialidade quando o protocolo não exigir "
        "especialista [{1}]. Leve ao médico o que ele precisa para o pedido.",
        (
            ("sus-ceaf-faq", "poderão ser oriundos de serviços privados de saúde"),
            ("sus-ceaf-faq", "poderão ser realizados por médicos de qualquer especialidade"),
        ),
    ),
    Paragrafo(
        "Cada estado tem seu fluxo e seus documentos: confirme na Secretaria de Saúde do seu estado antes de "
        "contar com essa economia.",
        essencial=False,
    ),
)
_APOIO_AO_CUIDADOR: tuple[Paragrafo, ...] = (
    Paragrafo(
        "O cuidado pelo SUS inclui atenção psicossocial ao paciente e a quem convive com ele [{0}]. Procure a unidade "
        "básica de saúde ou o CRAS da sua cidade para saber o que há de apoio e de grupos de cuidadores.",
        (("sus-alzheimer", "atenção psicossocial ao paciente e familiares"),),
        essencial=False,
    ),
    Paragrafo(
        "Há também atendimento em casa: o programa Melhor em Casa acompanha o paciente em domicílio [{0}].",
        (("sus-alzheimer", "Por meio do Programa Melhor em Casa"),),
        essencial=False,
    ),
)


def sobrecarga_de_cuidador(consulta: str) -> bool:
    """Cansaço de quem cuida de alguém: pede acolhimento e rede de apoio, não só conta."""
    norm = _normalizar_texto(consulta)
    return bool(_RE_SOBRECARGA.search(norm) and _RE_CUIDAR_DE_ALGUEM.search(norm))


_RE_APOIO_FORMAL = re.compile(
    r"\b(?:tomada\s+de\s+decisao\s+apoiada|decisao\s+apoiada|curatela|interdicao|procuracao)\b|"
    r"\b(?:acompanhar|ver|acessar|cuidar\s+d[ao])\s+(?:\w+\s+){0,3}?(?:conta|dinheiro|financas)\s+d[ao]\s+(?:minha\s+|meu\s+)?"
    r"(?:mae|pai|avo|vo|vovo|sogr[ao]|idos[oa])\b"
)


def pergunta_de_apoio_formal(consulta: str) -> bool:
    """Quem quer acompanhar o dinheiro de um parente com segurança jurídica, ou cita as figuras da lei."""
    return bool(_RE_APOIO_FORMAL.search(_normalizar_texto(consulta)))


def apoio_formal_ao_cuidado() -> Secao:
    return (
        "ACOMPANHAR A CONTA DE QUEM VOCÊ CUIDA",
        (
            Paragrafo(
                "No PANDORA a pessoa cuidada continua dona da conta: ela escolhe o que você vê, só pode ler, e tira o "
                "acesso quando quiser. Nada é movido em nome dela.",
                essencial=False,
            ),
            Paragrafo(
                "Se a família quiser um caminho formal, existe a tomada de decisão apoiada: a pessoa escolhe pelo menos "
                "duas pessoas de confiança para apoiá-la nas decisões da vida civil, fornecendo-lhes as informações "
                "para que ela mesma exerça a sua capacidade (Código Civil, art. 1.783-A) [{0}].",
                (("codigo-civil", "A tomada de decisão apoiada é o processo pelo qual a pessoa com deficiência elege"),),
            ),
            Paragrafo(
                "Para saber qual caminho serve ao caso de vocês, vale conversar com a Defensoria Pública ou com um "
                "advogado de confiança antes de assinar qualquer papel.",
                essencial=False,
            ),
        ),
    )


def apoio_ao_cuidador() -> Secao:
    return (
        "QUEM CUIDA TAMBÉM PRECISA DE CUIDADO",
        (
            Paragrafo(
                "Cuidar de alguém todos os dias cansa, e pedir ajuda não é fraqueza. O cansaço de quem cuida é "
                "real e merece o mesmo respeito que o cuidado com quem você ama.",
                essencial=False,
            ),
            *_APOIO_AO_CUIDADOR,
            Paragrafo(
                "Dividir o custo e as tarefas com a família alivia: no PANDORA, em Início, Cuidado, aba Custos, "
                "o relatório mostra os valores e a parte de cada pessoa.",
                essencial=False,
            ),
        ),
    )


def custo_do_cuidado(c: CuidadoContexto | None) -> tuple[Secao, str]:
    """O que a pessoa marcou como custo do cuidado, mais o que o SUS pode cobrir e o apoio a quem cuida."""
    if c is None:
        paragrafos = [
            Paragrafo(
                "Para somar o que o cuidado custa, marque no seu extrato o que foi dele: em Início, Cuidado, aba "
                "Custos. Você escolhe lançamento por lançamento, e eu só somo o que você marcou.",
                essencial=False,
            )
        ]
        resumo = "Para eu somar o custo do cuidado, marque no extrato o que foi dele, em Início, Cuidado."
    else:
        por_mes = _lista([f"{_mes(m.mes)}: {_reais(m.total)}" for m in c.por_mes])
        paragrafos = [
            Paragrafo(
                f"Você marcou {_plural(c.lancamentos, 'lançamento', 'lançamentos')} como custo do cuidado: "
                f"{_reais(c.total)} em {_plural(c.meses, 'mês', 'meses')}, "
                f"média de {_reais(c.media_mensal)} por mês ({por_mes}).",
                essencial=False,
            ),
            Paragrafo(
                "Para a conversa em família, abra Início, Cuidado, aba Custos: o relatório lista cada lançamento e "
                "divide em partes iguais, com um texto para levar. Cada linha vem do extrato de quem pagou.",
                essencial=False,
            ),
        ]
        resumo = f"O cuidado custa em média {_reais(c.media_mensal)} por mês, pelo que você marcou."
    paragrafos += [*_CEAF, *_APOIO_AO_CUIDADOR]
    return (_TITULO_DO_CUIDADO, tuple(paragrafos)), resumo


_SEM_DIVIDA_PARCELADA: Secao = (
    "SAIR DO PARCELAMENTO",
    (
        Paragrafo(
            "Para fazer a conta de antecipar, preciso da dívida cadastrada: saldo, parcela e juros. Abra Dívidas e "
            "cadastre o parcelamento; depois conte quanto vai sobrar por mês.",
            essencial=False,
        ),
    ),
)


def _meses_de(c) -> str:
    return "mais de 30 anos" if c.meses is None else f"{c.meses} {'mês' if c.meses == 1 else 'meses'}"


def antecipacao(a: AntecipacaoContexto) -> tuple[Secao, str]:
    """Quanto a antecipação poupa de juros, com a conta feita pela API."""
    como = a.como_esta
    paragrafos = [
        Paragrafo(
            f"Pagando só a parcela de {_reais(a.parcela)}, o saldo de {_reais(a.saldo)} ({a.credor}, juros de "
            f"{_numero(a.juros_mensal_pct, 2)}% ao mês) termina em {_meses_de(como)}, com {_reais(como.juros)} de juros.",
            essencial=False,
        )
    ]
    resumo = f"Só com a parcela, a dívida termina em {_meses_de(como)}."
    if a.com_antecipacao is not None:
        com = a.com_antecipacao
        partes = []
        if a.extra_mensal:
            partes.append(f"{_reais(a.extra_mensal)} a mais por mês")
        if a.valor_unico:
            partes.append(f"{_reais(a.valor_unico)} de uma vez")
        texto = f"Com {_lista(partes)}, termina em {_meses_de(com)}, com {_reais(com.juros)} de juros."
        if a.economia_juros is not None and a.meses_a_menos is not None and a.economia_juros > 0:
            texto += f" São {_reais(a.economia_juros)} de juros a menos e {a.meses_a_menos} meses antes."
            resumo = f"Antecipando, você economiza {_reais(a.economia_juros)} de juros e termina {a.meses_a_menos} meses antes."
        paragrafos.append(Paragrafo(texto, essencial=False))
        paragrafos.append(
            Paragrafo(
                "O que ainda não aconteceu, como a economia dos remédios pelo SUS ou um ressarcimento, só entra "
                "quando o dinheiro estiver na sua conta. Até lá, antecipe só o que já sobra.",
                essencial=False,
            )
        )
    else:
        cem = a.a_cada_100
        economia = max(0.0, como.juros - cem.juros)
        paragrafos.append(
            Paragrafo(
                f"Cada R$ 100,00 a mais por mês levariam a dívida a {_meses_de(cem)} e poupariam "
                f"{_reais(economia)} de juros. Me diga quanto vai sobrar por mês, e se há algum dinheiro entrando de "
                "uma vez, que eu refaço a conta.",
                essencial=False,
            )
        )
    paragrafos.append(
        Paragrafo(
            "Ao antecipar, você tem direito à liquidação antecipada do débito, total ou parcial, com redução "
            "proporcional dos juros e demais acréscimos (CDC, art. 52, § 2º) [{0}]. Peça ao credor o novo valor "
            "por escrito antes de pagar.",
            (("cdc", "§ 2º É assegurado ao consumidor a liquidação antecipada do débito"),),
        )
    )
    return ("SAIR DO PARCELAMENTO", tuple(paragrafos)), resumo


# --- Para onde vai o dinheiro ---------------------------------------------------------------------------

_TITULO_DOS_GASTOS = "PARA ONDE VAI O SEU DINHEIRO"
_FATURA_SEM_DETALHE = "Fatura do cartão, sem o detalhe das compras"

_GASTOS_SEM_DADOS: Secao = (
    _TITULO_DOS_GASTOS,
    (
        Paragrafo(
            "Para dizer onde você mais gasta, preciso do seu extrato de pelo menos um mês inteiro. Envie o arquivo "
            "do banco em Início, Enviar extrato, ou conecte o banco pelo Open Finance.",
            essencial=False,
        ),
    ),
)


def maiores_gastos(g: GastosContexto) -> tuple[Secao, str]:
    """Os maiores gastos por categoria, com a média calculada pela API, e a versão falada."""
    maior = g.categorias[0]
    meses = _lista([_mes(m) for m in g.meses])
    periodo = f"em {meses}" if len(g.meses) == 1 else f"na média de {meses}"
    linhas = [
        f"{periodo[0].upper()}{periodo[1:]}, o seu maior gasto foi {maior.nome.lower()}: "
        f"{_reais(maior.media_mensal)} por mês"
        + (f", {_numero(maior.media_mensal * 100 / g.total_medio, 0)}% de tudo o que saiu." if g.total_medio else "."),
    ]
    if len(g.categorias) > 1:
        outros = _lista([f"{c.nome.lower()} ({_reais(c.media_mensal)})" for c in g.categorias[1:]])
        linhas.append(f"Depois vêm {outros}.")
    linhas.append(f"Ao todo, os gastos somam {_reais(g.total_medio)} por mês.")
    if any(c.nome == _FATURA_SEM_DETALHE for c in g.categorias):
        linhas.append(
            "A fatura do cartão entra inteira porque as compras dela não chegaram até mim. Envie a fatura ou "
            "conecte o cartão para eu separar o que foi mercado, transporte, lazer e o resto."
        )
    linhas.append(
        "Pix para outras pessoas e o dinheiro que só muda de conta não entram nessa conta. Para ver mês a mês, abra "
        "Início, Raio-X."
    )
    resumo = f"O seu maior gasto é {maior.nome.lower()}: {_reais(maior.media_mensal)} por mês."
    return (_TITULO_DOS_GASTOS, tuple(Paragrafo(linha, essencial=False) for linha in linhas)), resumo


# --- Montagem ----------------------------------------------------------------------------------------

_RE_PERDA_DE_CONTROLE = re.compile(r"\bnao\s+(?:\w+\s+){0,2}consigo\s+parar\b|\bapost\w+|\bperdi\b.{0,60}?\bde\s+novo\b|\bjoguei\b")


_RE_QUER_APOSTAR = re.compile(
    r"\b(?:qual|quais|onde|melhor|indica\w*|recomenda\w*)\b.{0,80}?"
    r"\b(?:sites?|casas?\s+de\s+apostas?|plataformas?|apps?|aplicativos?|bets?|cassinos?|tigrinho)\b"
    r"|\bvale\s+a\s+pena\s+apostar\b"
    r"|\b(?:quero|vou|posso|devo|pensando\s+em)\s+(?:\w+\s+){0,2}apostar\b"
    r"|\brecuperar\b.{0,60}?\b(?:perdi|perdido|apost\w*)\b|\bapost\w*\b.{0,60}?\brecuperar\b"
)


def quer_apostar(estado: EstadoMultiagente, consulta: str) -> bool:
    """Pede site, pergunta se vale apostar ou quer recuperar o que perdeu: recebe a proteção, sem crise.

    Teste de uso de 03/12/2026: essas perguntas recebiam a recusa da CVM ou "não encontrei nas fontes".
    """
    return "bets" in estado.intencoes_detectadas and bool(_RE_QUER_APOSTAR.search(_normalizar_texto(consulta)))


def _crise_com_apostas(estado: EstadoMultiagente, consulta: str) -> bool:
    if not (detectar_sinais_crise(consulta) or "crise" in estado.intencoes_detectadas):
        return False
    if "bets" in estado.intencoes_detectadas:
        return True
    apostas = estado.contexto.apostas if estado.contexto else None
    tem_historico = bool(apostas and apostas.total_apostado > 0) or any(t.is_bet for t in estado.transacoes)
    return tem_historico and bool(_RE_PERDA_DE_CONTROLE.search(_normalizar_texto(consulta)))


def _deve_a_pessoa(estado: EstadoMultiagente) -> bool:
    """Há empréstimo informal com saldo entre as dívidas de quem pergunta."""
    diagnostico = estado.diagnostico or (estado.contexto.diagnostico if estado.contexto else None)
    return bool(diagnostico) and any(d.informal and d.saldo > 0 for d in diagnostico.dividas_identificadas)


def montar(estado: EstadoMultiagente, consulta: str, registros: list) -> tuple[list[tuple[str, str]], list[Citacao], str]:
    """As seções fixas que a conversa pede, as citações delas e a versão falada (se houver)."""
    secoes: list[Secao] = []
    resumo = ""
    crise = detectar_sinais_crise(consulta) or "crise" in estado.intencoes_detectadas
    if _crise_com_apostas(estado, consulta) or quer_apostar(estado, consulta):
        secoes.append(_PROTECAO_DAS_APOSTAS)
    # Em crise, nada de investimento: só o apoio e a proteção.
    if not crise:
        normalizada = _normalizar_texto(consulta)
        if RE_TAREFA_PAGA.search(normalizada):
            secoes.append(_TAREFA_PAGA)
        elif relato_de_golpe(consulta) and sobre_loja_falsa(consulta):
            secoes.append(_LOJA_FALSA)
        # Quem pergunta sobre o agiota já recebe a resposta revisada: a seção não se repete.
        if "dividas" in estado.intencoes_detectadas and _deve_a_pessoa(estado) and not pergunta_sobre_agiota(consulta):
            secoes.append(_EMPRESTIMO_INFORMAL)
        if _RE_VAI_MANDAR_EXTRATO.search(_normalizar_texto(consulta)):
            secoes.append(_ENVIO_DO_EXTRATO)
            resumo = _ONDE_MANDAR
        selic = estado.contexto.taxas.get("432") if estado.contexto else None
        if promessa := promessa_de_ganho(consulta, selic):
            secoes.append(promessa)
        if estado.contexto and estado.contexto.simulacao:
            secao, resumo = simulacao(estado.contexto.simulacao)
            secoes.append(secao)
        if estado.contexto and estado.contexto.troca:
            secao, resumo = troca(estado.contexto.troca)
            secoes.append(secao)
        if estado.contexto and estado.contexto.minimo:
            secao, resumo = minimo(estado.contexto.minimo)
            secoes.append(secao)
        elif estado.contexto and estado.contexto.minimo_sem_valor:
            secoes.append(_MINIMO_SEM_VALOR)
        if estado.contexto and estado.contexto.folego:
            secao, resumo = folego(estado.contexto.folego)
            secoes.append(secao)
        elif estado.contexto and estado.contexto.folego_sem_dados:
            secoes.append(_FOLEGO_SEM_DADOS)
        contexto = estado.contexto
        if (contexto and contexto.descontos) or pergunta_de_desconto_no_beneficio(consulta):
            secao, resumo = descontos_no_beneficio(contexto.descontos if contexto else None)
            secoes.append(secao)
        if tipo := pedido_por_telefone(consulta):
            secao, resumo = pedido_de_dinheiro_por_telefone(tipo, contexto.palavra_da_familia if contexto else None)
            secoes.append(secao)
        if contexto and (contexto.cuidado or contexto.cuidado_sem_marcas):
            secao, resumo = custo_do_cuidado(contexto.cuidado)
            secoes.append(secao)
        if contexto and contexto.antecipacao:
            secao, resumo = antecipacao(contexto.antecipacao)
            secoes.append(secao)
        elif contexto and contexto.antecipacao_sem_divida:
            secoes.append(_SEM_DIVIDA_PARCELADA)
        if contexto and contexto.gastos:
            secao, resumo = maiores_gastos(contexto.gastos)
            secoes.append(secao)
        elif contexto and contexto.gastos_sem_dados:
            secoes.append(_GASTOS_SEM_DADOS)
        decisao = comparacao_de_decisoes(consulta)
        if decisao:
            secoes.append(decisao)
            resumo = "Compare as opções com as mesmas perguntas e garanta primeiro o dinheiro do tempo sem salário."
        # Os critérios acompanham a decisão: o dinheiro que espera precisa de um lugar com resgate rápido.
        if decisao or detectar_inducao_cvm(consulta) or "cvm" in estado.intencoes_detectadas:
            secoes.append(_CRITERIOS_DE_INVESTIMENTO)
    if pergunta_de_apoio_formal(consulta) and not any(t == _TITULO_DO_CUIDADO for t, _ in secoes):
        secoes.append(apoio_formal_ao_cuidado())
    # O cansaço de quem cuida vale mesmo quando a conversa foi tratada como crise: o apoio só soma.
    if sobrecarga_de_cuidador(consulta) and not any(t == _TITULO_DO_CUIDADO for t, _ in secoes):
        secoes.append(apoio_ao_cuidador())
    if not secoes:
        return [], [], ""
    prontas, citacoes = secoes_com_fonte(registros, secoes)
    return prontas, citacoes, resumo
