"""Textos fixos dos temas em que o modelo não escreve.

Acompanham a crise ligada a apostas, a recusa de recomendação de investimento, a promessa de ganho alto, o
relato de golpe e a simulação, a troca de dívida e o pagamento mínimo pedidos na conversa. Toda afirmação sobre regra cita o trecho do acervo que a sustenta; sem o
trecho, o parágrafo fica de fora. Os números vêm da própria pergunta ou de quem chamou, que os calculou
(RNF03). Os textos estão reunidos em docs/entregas/07-escopo-completo/textos-legais-para-revisao.md.
"""
from __future__ import annotations

import re

from pandora_rag.agents.models import (
    EstadoMultiagente,
    MinimoContexto,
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


# --- Montagem ----------------------------------------------------------------------------------------

_RE_PERDA_DE_CONTROLE = re.compile(r"\bnao\s+(?:\w+\s+){0,2}consigo\s+parar\b|\bapost\w+|\bperdi\b.{0,60}?\bde\s+novo\b|\bjoguei\b")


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
    if _crise_com_apostas(estado, consulta):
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
        if detectar_inducao_cvm(consulta) or "cvm" in estado.intencoes_detectadas:
            secoes.append(_CRITERIOS_DE_INVESTIMENTO)
    if not secoes:
        return [], [], ""
    prontas, citacoes = secoes_com_fonte(registros, secoes)
    return prontas, citacoes, resumo
