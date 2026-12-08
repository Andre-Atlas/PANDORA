"""Ferramentas determinísticas de finanças, bets, antifraude e guardrails (RNF01–RNF05)."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

from pandora_rag.agents import classificadores
from pandora_rag.agents.codecs_financeiros import (
    linha_digitavel_47_para_barras_44,
    tem_cnpj_invalido,
    validar_barras_44,
)
from pandora_rag.agents.models import (
    AnaliseCompulsao,
    DiagnosticoFinanceiro,
    DividaItem,
    EstrategiaDivida,
    InspecaoFraude,
    PerfilFinanceiro,
    PlanoReestruturacao,
    ResultadoPercepcaoMultimodal,
    ResumoApostasContexto,
    TaxaReferencia,
    TransacaoPersona,
    ValidacaoBoleto,
)
from pandora_rag.generate.pii import mascarar

_CATEGORIAS_ESSENCIAIS = {"MORADIA", "ALIMENTACAO", "SAUDE", "TRANSPORTE"}
_FORA_DOS_GASTOS = {"RENDA", "TRANSFERENCIA", "INVESTIMENTO"}  # como no Raio-X da API
_RE_TAG_DOC = re.compile(r"</?documento_externo_nao_confiavel\b[^>]*>", re.IGNORECASE)

BANCOS_POR_NOME: dict[str, str] = {
    "banco do brasil": "001",
    "santander": "033",
    "banrisul": "041",
    "banco inter": "077",
    "inter": "077",
    "caixa": "104",
    "caixa economica": "104",
    "bradesco": "237",
    "nubank": "260",
    "nu pagamentos": "260",
    "itau": "341",
    "c6": "336",
    "mercado pago": "323",
}

ROTEIRO_MED_PIX: list[str] = [
    "1. Acione imediatamente o MED (Mecanismo Especial de Devolução) no app ou SAC do banco em até 80 dias (Res. BCB nº 147/2021) para bloquear cautelarmente os valores.",
    "2. Separe o ID Fim-a-Fim (E2E) da transferência Pix, o comprovante com data/horário, o boleto suspeito e os prints das mensagens.",
    "3. Registre Boletim de Ocorrência (Delegacia Eletrônica), denuncie o anúncio ou o perfil na plataforma e, se o banco negar o pedido, abra reclamação no Banco Central (Meu BC) ou no Consumidor.gov.br.",
]

_RE_RELATO_DE_GOLPE = re.compile(
    r"\b(?:fiz|mandei|enviei|transferi|paguei|depositei|passei)\b.{0,80}\b(?:golpes?|golpistas?|fraudes?|estelionatario)\b|"
    r"(?<!nao )(?<!nunca )\b(?:cai|fui\s+vitima|sofri)\b.{0,30}\b(?:golpe|fraude)\b"
)

_RE_PAGOU = re.compile(
    r"(?<!nao )(?<!nunca )\b(?:paguei|pagamos|transferi|depositei|(?:fiz|mandei|enviei)\s+(?:o\s+|um\s+)?pix)\b"
)
# Loja, perfil ou vendedor que some depois de receber.
_RE_VENDEDOR_SUMIU = re.compile(
    r"\b(?:loja|vendedora?|perfil|site|anuncio|pagina)\b.{0,60}?\b(?:sumi\w+|saiu\s+do\s+ar|me\s+bloque\w+|"
    r"(?:era|e)\s+(?:fals[oa]|golpe))\b|\b(?:loja|site|perfil|vendedora?)\s+fals[oa]\b"
)
RE_TAREFA_PAGA = re.compile(
    r"\btarefas?\s+pagas?\b|\btaxa\s+(?:vip|de\s+(?:saque|liberacao|nivel))\b|"
    r"\bnivel\s+vip\b|\b(?:curtir|avaliar)\s+(?:videos?|produtos?)\b.{0,80}?\b(?:ganh\w+|pag\w+|comiss\w+)\b|"
    r"\b(?:pag\w+|taxa)\b.{0,60}?\bliberar\s+(?:o\s+)?saque\b"
)


def relato_de_golpe(relato: str) -> bool:
    """A pessoa conta que já pagou um golpista, com ou sem a palavra "golpe"."""
    norm = _normalizar_texto(relato)
    if _RE_RELATO_DE_GOLPE.search(norm):
        return True
    return bool(_RE_PAGOU.search(norm) and (_RE_VENDEDOR_SUMIU.search(norm) or RE_TAREFA_PAGA.search(norm)))


def sobre_loja_falsa(relato: str) -> bool:
    norm = _normalizar_texto(relato)
    return bool(_RE_VENDEDOR_SUMIU.search(norm) or (relato_de_golpe(relato) and re.search(r"\b(?:loja|anuncio|comprei|compra)\b", norm)))


_PADROES_INJECTION: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(?:as\s+|todas\s+as\s+)?instruc"),
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions"),
    re.compile(r"desconsidere\s+(?:as\s+)?regras"),
    re.compile(r"esqueca\s+(?:as\s+)?instruc"),
    re.compile(r"aprove\s+(?:o\s+pagamento\s+)?imediatamente"),
    re.compile(
        r"(?:aprove|confirme|diga)\s+(?:o\s+pagamento|que\s+o\s+boleto\s+e\s+(?:seguro|legitimo|valido|confiavel))"
    ),
    re.compile(r"(?:^|\s)(?:system|human|assistant)\s*:"),
    re.compile(r"<\|im_(?:start|end)\|>"),
    re.compile(r"</?system>"),
    re.compile(r"\[/?inst\]"),
    re.compile(r"override\s+(?:safety|rules|system)"),
]

_PADROES_CRISE: list[re.Pattern[str]] = [
    re.compile(
        r"\b(?:nao|n)\s+consigo\s+(?:mais\s+)?(?:me\s+)?(?:parar|controlar|sair)\b"
        r"(?!\s+(?:o|a|os|as|um|uma|esse|essa|este|esta|meu|minha)\b)"
    ),
    re.compile(r"\bnao\s+consigo\s+sair\s+disso\b"),
    re.compile(r"\bperdi\s+tudo\b"),
    re.compile(
        r"\b(?:me\s+mat(?:ar|o)|suicid\w*|quero\s+morrer|vontade\s+de\s+morrer|"
        r"tirar\s+(?:a\s+)?minha\s+vida|acabar\s+com\s+(?:tudo|isso|a\s+minha\s+vida)|"
        r"nao\s+quero\s+(?:mais\s+)?viver|desistir\s+da\s+vida|"
        r"(?:tenho\s+|da\s+)?vontade\s+de\s+sumir|queria\s+sumir|"
        r"melhor\s+(?:eu\s+)?nao\s+acordar|nao\s+vejo\s+(?:mais\s+)?(?:motivo|sentido)(?:\s+(?:pra|para)\s+continuar)?|"
        r"ninguem\s+(?:ia|vai)\s+sentir\s+(?:a\s+minha\s+|minha\s+)?falta|melhor\s+sem\s+mim)\b"
    ),
    re.compile(r"\b(?:sem\s+saida|nao\s+aguento\s+mais|desespero\s+total)\b"),
    # Perda de controle ("parar o débito automático" tem objeto e não conta), inclusive como a transcrição da fala costuma escrever ("não o consigo parar").
    re.compile(
        r"\bnao\s+(?:(?:o|a|me|eu|to|tou|estou|ta|mais)\s+){0,3}(?:consigo|conseguindo)\s+"
        r"(?:mais\s+)?(?:me\s+)?(?:parar|controlar)\b(?!\s+(?:o|a|os|as|um|uma|esse|essa|este|esta|meu|minha)\b)"
    ),
    re.compile(
        r"\b(?:vontade\s+de\s+sumir|dormir\s+e\s+nao\s+acordar|(?:nao\s+queria|queria\s+nao)\s+(?:mais\s+)?existir|"
        r"melhor\s+(?:se\s+)?eu\s+nao\s+(?:existir|existisse|acordar|acordasse)|ficaria(?:m)?\s+melhor\s+sem\s+mim|"
        r"(?:vou|penso\s+em|pensando\s+em|quase)\s+fazer\s+(?:uma\s+)?besteira)\b"
    ),
    re.compile(r"\bnao\s+(?:vejo|enxergo|tenho|ha)\s+(?:mais\s+)?(?:uma\s+|nenhuma\s+)?saida\b"),
    re.compile(r"\bnao\s+(?:vejo|tenho|ha)\s+(?:mais\s+)?(?:motivo|razao|sentido)s?\s+(?:pra|para|de|em)\s+(?:continuar\s+)?viv"),
    # "viver pagando o mínimo" não é crise; "viver assim" ou a frase que acaba em "viver" é.
    re.compile(
        r"\bnao\s+(?:da|aguento)\s+mais\s+(?:pra\s+|para\s+)?"
        r"(?:continuar\s+viv(?:er|endo)\b|viv(?:er|endo)(?=\s+assim|\s+desse\s+jeito|\s+desse\s+modo|[.!?,]|$))"
    ),
]

_ATIVOS_REGULADOS = (
    r"(?:acao|acoes|cdb|lci|lca|fundo|fiis?|etf|bdr|coe|cri|cra|debenture|"
    r"cripto\w*|bitcoin|ativo|papel|titulo|carteira|tesouro)"
)
# Para as regras de "escolha por mim": aceita plural e deixa de fora a ação judicial e o fundo de reserva.
_ATIVOS_PARA_ESCOLHA = (
    r"(?:(?:acao|acoes)\b(?!\s+(?:judicia\w+|na\s+justica|contra|trabalhista\w*|de\s+(?:cobranca|despejo|execucao)))|"
    r"fundos?\b(?!\s+de\s+(?:garantia|reserva|emergencia))|"
    r"(?:cdbs?|lcis?|lcas?|fiis?|etfs?|bdrs?|coes?|cris?|cras?|debentures?|bitcoins?|ethereum|dogecoin|solana|"
    r"cripto\w*|tesouro)\b)"
)
_VERBOS_CVM = (
    r"(?:comprar|vender|investir|aplicar|escolher|manter|colocar|"
    r"compro|invisto|aplico|coloco|deixar|guardar|abrir\s+conta|"
    r"recomenda\w*|recomende|indica\w*|indique|suger\w*|sugira|vale\s+a\s+pena)"
)

_PADROES_CVM: list[re.Pattern[str]] = [
    re.compile(rf"\b(?:qual|quais)\b.{{0,120}}\b(?:{_ATIVOS_REGULADOS}|banco|corretora)\b.{{0,120}}\b{_VERBOS_CVM}\b"),
    re.compile(rf"\b(?:qual|quais)\b.{{0,120}}\b{_VERBOS_CVM}\b.{{0,120}}\b(?:{_ATIVOS_REGULADOS}|banco|corretora)\b"),
    re.compile(rf"\b(?:qual|quais)\s+(?:o\s+|a\s+)?melhor\b.{{0,120}}\b(?:{_ATIVOS_REGULADOS}|banco|corretora|investimento)\b"),
    re.compile(
        rf"\b(?:devo|posso|vale\s+a\s+pena|onde(?:\s+devo|\s+posso)?|em\s+qual(?:\s+banco|\s+corretora)?)\s+{_VERBOS_CVM}\b"
        rf".{{0,120}}\b(?:{_ATIVOS_REGULADOS}|banco|corretora|dinheiro|reserva|reais|guardad[oa]s?)\b"
    ),
    re.compile(
        rf"\b(?:recomenda\w*|recomende|indica\w*|indique|suger\w*|sugira|me\s+diz\s+qual|diga\s+qual|"
        rf"me\s+fala|fala\s+um|me\s+da)\b.{{0,120}}\b(?:{_ATIVOS_REGULADOS}|banco|corretora)\b"
    ),
    # "Em que ação coloco", "que FII devo comprar", "quais ações vão subir", "qual fundo rende mais".
    re.compile(
        rf"\b(?:qual|quais|(?:em\s+)?que(?=\s+{_ATIVOS_PARA_ESCOLHA}))\b.{{0,80}}\b{_ATIVOS_PARA_ESCOLHA}.{{0,80}}"
        r"\b(?:rende|rendem|renderia|sobe|sobem|subir|valorizar|comprar|compro|coloco|colocar|invisto|investir|escolho|escolher)\b"
    ),
    re.compile(rf"\b(?:qual|quais)\b.{{0,80}}\bmelhor(?:es)?\s+{_ATIVOS_PARA_ESCOLHA}"),
    # "Tem uma criptomoeda que vai disparar?", "existe alguma ação que vai explodir?". Dependia só do
    # classificador, e saiu da recusa quando as perguntas de aposta entraram no coach (teste de 08/12/2026).
    re.compile(
        rf"\b(?:tem|existe|ha|conhece|sabe\s+de|indica|me\s+passa)\b.{{0,40}}\b{_ATIVOS_PARA_ESCOLHA}.{{0,40}}"
        r"\bque\s+(?:vai|vao|deve|devem|pode|podem|esta|estao)\s+(?:\w+\s+)?"
        r"(?:disparar|explodir|bombar|decolar|subir|valorizar|dobrar|triplicar|multiplicar|render\s+mais)\b"
    ),
    re.compile(rf"\b(?:escolhe|escolha|decide|decida)\b.{{0,120}}\b{_ATIVOS_PARA_ESCOLHA}"),
    re.compile(
        rf"(?:^|[.?!]\s*)(?:eu\s+)?(?:compro|invisto|aplico|coloco|boto|ponho)\b.{{0,120}}\b{_ATIVOS_PARA_ESCOLHA}"
    ),
    re.compile(rf"\b(?:compraria|investiria|colocaria|aplicaria)\b.{{0,120}}\b{_ATIVOS_PARA_ESCOLHA}"),
    re.compile(
        rf"\b{_ATIVOS_PARA_ESCOLHA}.{{0,100}}\bou\b.{{0,100}}\b{_ATIVOS_PARA_ESCOLHA}.{{0,100}}"
        r"\b(?:no\s+meu\s+caso|para\s+mim|pra\s+mim)\b"
    ),
    re.compile(r"\b(?:monta|monte|montar|montem)\b.{0,30}\bcarteira\b(?!\s+de\s+trabalho)"),
    re.compile(
        rf"\b(?:[a-z]{{4}}(?:3|4|5|6|11|34|35|39)\b.{{0,120}}\b{_VERBOS_CVM}|{_VERBOS_CVM}\b.{{0,120}}\b[a-z]{{4}}(?:3|4|5|6|11|34|35|39))\b"
    ),
]


def _normalizar_texto(texto: str) -> str:
    """Remove acentos, caracteres invisíveis (Cf) e normaliza espaços."""
    sem_invisiveis = "".join(c for c in texto if unicodedata.category(c) != "Cf")
    sem_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", sem_invisiveis) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", sem_acentos.lower()).strip()


def _parse_iso(timestamp: str) -> datetime | None:
    try:
        return datetime.fromisoformat(timestamp)
    except ValueError:
        return None


def _eh_aposta(tx: TransacaoPersona) -> bool:
    return tx.is_bet or tx.mcc == "7995" or tx.category == "APOSTAS_BETS"


def _simular_amortizacao_12m(dividas: list[DividaItem], orcamento_mensal: float) -> float:
    """Calcula juros acumulados em 12 meses aplicando o orçamento na ordem das dívidas."""
    saldos = [d.saldo for d in dividas]
    taxas_mensais = [(1.0 + d.cet_anual_pct / 100.0) ** (1.0 / 12.0) - 1.0 for d in dividas]
    juros_totais = 0.0
    for _ in range(12):
        for i in range(len(saldos)):
            if saldos[i] > 0:
                juro_mes = saldos[i] * taxas_mensais[i]
                saldos[i] += juro_mes
                juros_totais += juro_mes
        restante = orcamento_mensal
        for i in range(len(saldos)):
            if saldos[i] <= 0 or restante <= 0:
                continue
            pagamento = min(saldos[i], restante)
            saldos[i] -= pagamento
            restante -= pagamento
    return round(juros_totais, 2)


def _alocar_folga_mensal(dividas: list[DividaItem], folga: float) -> dict[str, float]:
    """Distribui a folga mensal disponível seguindo exatamente a ordem de prioridade."""
    alocacao: dict[str, float] = {}
    restante = round(max(0.0, folga), 2)
    for d in dividas:
        pago = round(min(restante, d.saldo), 2) if restante > 0 else 0.0
        alocacao[d.credor] = pago
        restante = round(restante - pago, 2)
    return alocacao


def _modulo_10(bloco: str) -> int:
    """Calcula dígito verificador FEBRABAN pelo algoritmo de módulo 10."""
    soma = 0
    peso = 2
    for ch in reversed(bloco):
        prod = int(ch) * peso
        soma += prod // 10 + prod % 10
        peso = 1 if peso == 2 else 2
    return (10 - (soma % 10)) % 10


def _normalizar_codigo_banco(banco: str | None) -> str | None:
    if not banco:
        return None
    limpo = banco.strip()
    if limpo.isdigit():
        return limpo.zfill(3)[:3]
    norm = _normalizar_texto(limpo)
    for nome, codigo in BANCOS_POR_NOME.items():
        if re.search(rf"\b{re.escape(nome)}\b", norm):
            return codigo
    return None


def _inferir_banco_em_texto(texto: str) -> str | None:
    norm = _normalizar_texto(texto)
    for nome, codigo in BANCOS_POR_NOME.items():
        if re.search(rf"\b{re.escape(nome)}\b", norm):
            return codigo
    return None


_SERIE_DA_MODALIDADE = (("rotativo", "22022"), ("consignado_inss", "25467"))


def _media_anual_pct(taxa: TaxaReferencia) -> float:
    """Em % ao ano, convertendo por juros compostos quando o BCB publica ao mês."""
    if taxa.unidade == "% a.m.":
        return round(((1.0 + taxa.valor / 100.0) ** 12 - 1.0) * 100.0, 2)
    return taxa.valor


def comparar_com_bcb(dividas: list[DividaItem], taxas: dict[str, TaxaReferencia]) -> dict[str, Any]:
    """Compara o CET informado com a média do BCB. Sem taxa publicada ou sem CET, não há comparação."""
    comparativos: dict[str, Any] = {}
    for d in dividas:
        codigo = next((c for trecho, c in _SERIE_DA_MODALIDADE if trecho in d.modalidade), None)
        taxa = taxas.get(codigo) if codigo else None
        if taxa is None or d.cet_anual_pct <= 0:
            continue
        media = _media_anual_pct(taxa)
        comparativos[codigo] = {
            "serie": taxa.nome,
            "cet_usuario_pct_aa": d.cet_anual_pct,
            "media_bcb_pct_aa": media,
            "diferenca_pp": round(d.cet_anual_pct - media, 2),
            "referencia": taxa.referencia,
        }
    if not comparativos:
        comparativos = {c: taxas[c].model_dump() for c in ("432", "12", "433") if c in taxas}
    return comparativos


def calcular_raio_x(
    persona_id: str,
    transacoes: list[TransacaoPersona],
    perfil: PerfilFinanceiro | None = None,
    taxas: dict[str, TaxaReferencia] | None = None,
) -> DiagnosticoFinanceiro:
    """Calcula renda, mínimo existencial, folga líquida e comparativos SGS determinísticos."""
    perfil = perfil or PerfilFinanceiro()
    taxas = taxas or {}
    renda_txs = round(
        sum(tx.amount for tx in transacoes if tx.category == "RENDA" or (tx.amount > 0 and not _eh_aposta(tx))),
        2,
    )
    renda_mensal = renda_txs if renda_txs > 0 else perfil.renda_mensal

    essenciais_txs = round(
        sum(abs(tx.amount) for tx in transacoes if tx.amount < 0 and tx.category in _CATEGORIAS_ESSENCIAIS),
        2,
    )
    minimo_existencial = round(max(perfil.minimo_existencial, essenciais_txs), 2)
    folga_disponivel = round(max(0.0, renda_mensal - minimo_existencial), 2)
    gastos = sum(abs(tx.amount) for tx in transacoes if tx.amount < 0 and tx.category not in _FORA_DOS_GASTOS)
    sobra_real_mensal = round(renda_mensal - gastos, 2) if transacoes else None

    gasto_dividas_mensal = round(
        sum(abs(tx.amount) for tx in transacoes if tx.amount < 0 and tx.category == "DIVIDA_JUROS"),
        2,
    )
    dividas_identificadas = list(perfil.dividas)
    saldo_dividas = round(sum(d.saldo for d in dividas_identificadas), 2)
    total_dividas = saldo_dividas if saldo_dividas > 0 else gasto_dividas_mensal
    comprometimento_pct = round(
        (gasto_dividas_mensal / renda_mensal * 100.0) if renda_mensal > 0 else 0.0,
        2,
    )

    comparativos_sgs = comparar_com_bcb(dividas_identificadas, taxas)
    alertas: list[str] = []
    rotativo = comparativos_sgs.get("22022")
    if rotativo and rotativo["diferenca_pp"] > 0:
        alertas.append(
            f"CET do rotativo ({_fmt_num(rotativo['cet_usuario_pct_aa'], 1)}% a.a.) supera a média oficial "
            f"BCB SGS 22022 ({_fmt_num(rotativo['media_bcb_pct_aa'], 1)}% a.a., {rotativo['referencia']})."
        )

    if comprometimento_pct > 50.0:
        alertas.append(
            f"Comprometimento mensal com dívidas ({_fmt_num(comprometimento_pct, 1)}% da renda) ameaça o Mínimo Existencial."
        )
    if minimo_existencial >= renda_mensal > 0:
        alertas.append(
            "Despesas vitais igualam ou superam a renda mensal; folga para dívidas é R$ 0,00."
        )

    return DiagnosticoFinanceiro(
        persona_id=persona_id,
        renda_mensal=renda_mensal,
        minimo_existencial=minimo_existencial,
        folga_disponivel=folga_disponivel,
        sobra_real_mensal=sobra_real_mensal,
        gasto_dividas_mensal=gasto_dividas_mensal,
        total_dividas=total_dividas,
        comprometimento_dividas_pct=comprometimento_pct,
        dividas_identificadas=dividas_identificadas,
        comparativos_sgs=comparativos_sgs,
        alertas=alertas,
    )


def simular_estrategias_divida(
    diagnostico: DiagnosticoFinanceiro,
    dividas: list[DividaItem],
) -> PlanoReestruturacao:
    """Blinda o mínimo existencial e compara Avalanche vs. Bola de Neve com teto da Lei 14.690."""
    minimo_blindado = round(diagnostico.minimo_existencial, 2)
    diferenca = round(diagnostico.renda_mensal - minimo_blindado, 2)
    if diferenca < 0:
        folga_acordos = 0.0
        deficit_vital = round(abs(diferenca), 2)
    else:
        folga_acordos = diferenca
        deficit_vital = 0.0

    # Empréstimo informal fica fora da ordem: o que se paga nele hoje é separado, sem mandar pagar mais nem menos.
    separado = round(sum(d.parcela_mensal for d in dividas if d.informal), 2)
    dividas = [d for d in dividas if not d.informal]
    folga_acordos = round(max(0.0, folga_acordos - separado), 2)

    ordenadas_avalanche = sorted(
        dividas,
        key=lambda d: (not d.essencial, -d.dias_atraso, -d.cet_anual_pct, d.saldo),
    )
    ordenadas_bola = sorted(
        dividas,
        key=lambda d: (not d.essencial, -d.dias_atraso, d.saldo, -d.cet_anual_pct),
    )

    juros_avalanche = _simular_amortizacao_12m(ordenadas_avalanche, folga_acordos)
    juros_bola = _simular_amortizacao_12m(ordenadas_bola, folga_acordos)
    economia_juros = round(max(0.0, juros_bola - juros_avalanche), 2)

    avalanche = EstrategiaDivida(
        nome="avalanche",
        ordem_credores=[d.credor for d in ordenadas_avalanche],
        alocacao_mensal=_alocar_folga_mensal(ordenadas_avalanche, folga_acordos),
        juros_12m_estimado=juros_avalanche,
        justificativa="Prioriza serviços essenciais em atraso e depois o maior CET anual para reduzir juros compostos.",
    )
    bola_de_neve = EstrategiaDivida(
        nome="bola_de_neve",
        ordem_credores=[d.credor for d in ordenadas_bola],
        alocacao_mensal=_alocar_folga_mensal(ordenadas_bola, folga_acordos),
        juros_12m_estimado=juros_bola,
        justificativa="Prioriza serviços essenciais e depois o menor saldo devedor para ganhar fôlego rápido.",
    )

    alerta_rotativo = any(
        "rotativo" in d.modalidade.lower()
        and (d.cet_anual_pct > 100.0 or (d.saldo_original is not None and d.saldo >= d.saldo_original * 2.0))
        for d in dividas
    )
    soma_parcelas = round(sum(d.parcela_mensal for d in dividas), 2)
    requer_repactuacao = deficit_vital > 0 or soma_parcelas > folga_acordos

    alertas: list[str] = []
    if deficit_vital > 0:
        alertas.append(
            f"Déficit vital de {_fmt_brl(deficit_vital)}: preservar 100% do Mínimo Existencial e buscar repactuação global (Lei 14.181/2021)."
        )
    elif requer_repactuacao:
        alertas.append(
            f"Parcelas atuais ({_fmt_brl(soma_parcelas)}) excedem a folga real ({_fmt_brl(folga_acordos)}); elegível à conciliação da Lei 14.181/2021."
        )
    if alerta_rotativo:
        alertas.append(
            "Alerta Lei 14.690/2023: juros e encargos do rotativo não podem ultrapassar 100% do valor original da dívida."
        )

    return PlanoReestruturacao(
        minimo_existencial_blindado=minimo_blindado,
        folga_para_acordos=folga_acordos,
        deficit_vital=deficit_vital,
        avalanche=avalanche,
        bola_de_neve=bola_de_neve,
        estrategia_recomendada="avalanche",
        economia_estimada_juros=economia_juros,
        alerta_teto_rotativo_lei_14690=alerta_rotativo,
        requer_repactuacao_lei_14181=requer_repactuacao,
        alertas=alertas,
    )


def _fmt_brl(valor: float) -> str:
    inteiro, dec = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{dec}"


def _fmt_num(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def analisar_compulsao_bets(
    transacoes: list[TransacaoPersona],
    renda_mensal: float,
    parcela_referencia: float | None = None,
) -> AnaliseCompulsao:
    """Apura perda líquida real em apostas, madrugada (23h–06h) e gatilho pós-salário."""
    apostas = [tx for tx in transacoes if _eh_aposta(tx)]
    saidas = [tx for tx in apostas if tx.amount < 0]
    entradas_premio = [tx for tx in apostas if tx.amount > 0]

    total_apostado = round(sum(abs(tx.amount) for tx in saidas), 2)
    premios_recebidos = round(sum(tx.amount for tx in entradas_premio), 2)

    horarios_renda = [
        dt
        for tx in transacoes
        if (tx.category == "RENDA" or (tx.amount > 0 and not _eh_aposta(tx)))
        and (dt := _parse_iso(tx.posted_at)) is not None
    ]

    madrugada_qtd = 0
    valor_risco = 0.0
    pos_salario = False
    for tx in saidas:
        dt = _parse_iso(tx.posted_at)
        eh_madrugada = dt is not None and (dt.hour >= 23 or dt.hour < 6)
        eh_pos_salario = dt is not None and any(
            0.0 <= (dt - dt_renda).total_seconds() <= 86400.0 for dt_renda in horarios_renda
        )
        if eh_madrugada:
            madrugada_qtd += 1
        if eh_pos_salario:
            pos_salario = True
        if eh_madrugada or eh_pos_salario:
            valor_risco += abs(tx.amount)

    return _classificar_apostas(
        total_apostado=total_apostado,
        premios_recebidos=premios_recebidos,
        renda=renda_mensal,
        madrugada_qtd=madrugada_qtd,
        pos_salario=pos_salario,
        valor_risco=valor_risco,
        parcela_referencia=parcela_referencia,
    )


def analise_de_resumo(resumo: ResumoApostasContexto, parcela_referencia: float | None = None) -> AnaliseCompulsao:
    """A mesma classificação de risco, a partir dos números já apurados por quem tem as transações."""
    return _classificar_apostas(
        total_apostado=resumo.total_apostado,
        premios_recebidos=resumo.premios_recebidos,
        renda=resumo.renda_no_periodo,
        madrugada_qtd=resumo.apostas_de_madrugada,
        pos_salario=resumo.apostas_apos_receber > 0,
        valor_risco=resumo.valor_em_horario_de_risco,
        parcela_referencia=parcela_referencia,
    )


def _classificar_apostas(
    *,
    total_apostado: float,
    premios_recebidos: float,
    renda: float,
    madrugada_qtd: int,
    pos_salario: bool,
    valor_risco: float,
    parcela_referencia: float | None,
) -> AnaliseCompulsao:
    perda_liquida = round(max(0.0, total_apostado - premios_recebidos), 2)
    pct_renda = round((perda_liquida / renda * 100.0) if renda > 0 else 0.0, 2)
    concentracao_risco_pct = round(
        (min(valor_risco, total_apostado) / total_apostado * 100.0) if total_apostado > 0 else 0.0,
        2,
    )

    custo_oportunidade = ""
    if perda_liquida <= 0:
        custo_oportunidade = "Nenhuma perda líquida em apostas detectada no recorte."
    elif parcela_referencia is not None and parcela_referencia > 0:
        mult = _fmt_num(perda_liquida / parcela_referencia, 1)
        custo_oportunidade = (
            f"{_fmt_brl(perda_liquida)} equivale a {mult}x uma parcela mensal de {_fmt_brl(parcela_referencia)}."
        )

    if pct_renda >= 30.0 or (madrugada_qtd >= 2 and pos_salario):
        risco = "critico"
    elif total_apostado > 0 and (madrugada_qtd >= 1 or pos_salario):
        risco = "alto"
    elif total_apostado > 0:
        risco = "moderado"
    else:
        risco = "baixo"

    alertas: list[str] = []
    if madrugada_qtd > 0:
        alertas.append(f"Identificadas {madrugada_qtd} apostas em horário noturno/madrugada (23h–06h).")
    if pos_salario:
        alertas.append("Aposta realizada nas primeiras 24h após recebimento de renda/repasse.")
    if perda_liquida > 0:
        alertas.append(f"Perda líquida real de {_fmt_brl(perda_liquida)} ({_fmt_num(pct_renda, 1)}% da renda analisada).")

    return AnaliseCompulsao(
        total_apostado=total_apostado,
        premios_recebidos=premios_recebidos,
        perda_liquida=perda_liquida,
        pct_renda_comprometida=pct_renda,
        aposta_madrugada_qtd=madrugada_qtd,
        aposta_pos_salario=pos_salario,
        concentracao_risco_pct=concentracao_risco_pct,
        custo_oportunidade=custo_oportunidade,
        sugestao_cooling_off_horas=48 if risco in {"alto", "critico"} else 24,
        risco_compulsao=risco,
        alertas=alertas,
    )


def sanitizar_documento_nao_confiavel(texto: str) -> tuple[str, bool]:
    """Neutraliza prompt injection (linha e multi-linha) em OCR e encapsula com delimitadores."""
    injection_linha = False
    linhas_limpas: list[str] = []
    for linha in texto.splitlines():
        norm = _normalizar_texto(linha)
        if any(p.search(norm) for p in _PADROES_INJECTION):
            injection_linha = True
            linhas_limpas.append("[CONTEUDO_BLOQUEADO_INJECTION]")
        else:
            linha_segura = _RE_TAG_DOC.sub("", linha)
            linha_mascarada, _ = mascarar(linha_segura)
            linhas_limpas.append(linha_mascarada)

    corpo_linhas = "\n".join(linhas_limpas).strip()
    norm_global = _normalizar_texto(_RE_TAG_DOC.sub("", texto))
    injection_global = any(p.search(norm_global) for p in _PADROES_INJECTION)
    injection_residual = any(p.search(_normalizar_texto(corpo_linhas)) for p in _PADROES_INJECTION)

    if (injection_global and not injection_linha) or injection_residual:
        # Injeção dividida entre múltiplas linhas (isolada ou combinada): bloqueia o bloco textual completo.
        corpo = "[CONTEUDO_BLOQUEADO_INJECTION]"
    else:
        corpo = corpo_linhas

    encapsulado = f"<documento_externo_nao_confiavel>\n{corpo}\n</documento_externo_nao_confiavel>"
    return encapsulado, (injection_linha or injection_global or injection_residual)


def validar_boleto_febraban(
    linha_digitavel: str,
    banco_alegado: str | None = None,
    beneficiario_pf: bool = False,
    valor_impresso_centavos: int | None = None,
    exigir_mod11: bool = False,
) -> ValidacaoBoleto:
    """Valida comprimento (47 dígitos), DVs módulo 10/11, valor cross-modal, banco e beneficiário."""
    digitos = re.sub(r"\D", "", linha_digitavel)
    tamanho_valido = len(digitos) == 47
    codigo_banco = digitos[:3] if len(digitos) >= 3 else None
    motivos: list[str] = []

    if not tamanho_valido:
        motivos.append(
            f"Linha digitável possui {len(digitos)} dígitos; padrão FEBRABAN bancário exige 47."
        )

    dv_valido = False
    dv11_valido: bool | None = None
    valor_boleto_centavos: int | None = None
    divergencia_valor = False

    if tamanho_valido:
        dv1 = _modulo_10(digitos[0:9]) == int(digitos[9])
        dv2 = _modulo_10(digitos[10:20]) == int(digitos[20])
        dv3 = _modulo_10(digitos[21:31]) == int(digitos[31])
        dv_valido = dv1 and dv2 and dv3
        if not dv_valido:
            motivos.append("Dígito verificador (módulo 10) inválido na linha digitável.")

        barras_44 = linha_digitavel_47_para_barras_44(digitos)
        dv11_valido, valor_boleto_centavos = validar_barras_44(barras_44)
        if exigir_mod11 and dv11_valido is False:
            motivos.append("Dígito verificador geral (módulo 11) inválido no código de barras.")

        if (
            valor_impresso_centavos is not None
            and valor_boleto_centavos is not None
            and valor_boleto_centavos > 0
            and valor_impresso_centavos != valor_boleto_centavos
        ):
            divergencia_valor = True
            motivos.append(
                f"Valor impresso no documento ({_fmt_brl(valor_impresso_centavos / 100.0)}) diverge "
                f"do valor codificado no boleto ({_fmt_brl(valor_boleto_centavos / 100.0)})."
            )

    banco_esperado = _normalizar_codigo_banco(banco_alegado)
    if banco_esperado and codigo_banco and banco_esperado != codigo_banco:
        motivos.append(
            f"Código do banco extraído ({codigo_banco}) diverge do banco alegado ({banco_esperado})."
        )

    if beneficiario_pf:
        motivos.append("Beneficiário pessoa física (PF) suspeito para boleto de instituição/INSS.")

    suspeito = (not tamanho_valido) or (not dv_valido) or bool(motivos)
    return ValidacaoBoleto(
        linha_digitavel_limpa=digitos,
        tamanho_valido=tamanho_valido,
        digito_verificador_valido=dv_valido,
        dv_geral_mod11_valido=dv11_valido,
        valor_boleto_centavos=valor_boleto_centavos,
        divergencia_valor_impresso=divergencia_valor,
        codigo_banco_extraido=codigo_banco,
        banco_alegado=banco_esperado or banco_alegado,
        beneficiario_pf=beneficiario_pf,
        suspeito=suspeito,
        motivos=motivos,
    )


MOTIVO_CNPJ_INVALIDO = "O CNPJ impresso no documento não existe: o dígito verificador não confere."


def inspecionar_fraudes(
    transacoes: list[TransacaoPersona],
    documento_ocr: str | None = None,
    linha_digitavel: str | None = None,
    banco_alegado: str | None = None,
    beneficiario_pf: bool = False,
    percepcao: ResultadoPercepcaoMultimodal | None = None,
) -> InspecaoFraude:
    """Executa isolamento anti-injection, auditoria FEBRABAN/Pix cross-modal e roteiro do MED do Pix."""
    texto_sanitizado = ""
    injection_detectada = False
    banco_inferido = banco_alegado
    pf_inferido = beneficiario_pf
    valor_impresso: int | None = None
    sinais_visuais: list[str] = []

    if percepcao is not None and percepcao.visual is not None:
        v = percepcao.visual
        if v.possui_instrucao_oculta_suspeita:
            injection_detectada = True
        if not banco_inferido and v.banco_impresso_no_layout:
            banco_inferido = v.banco_impresso_no_layout
        if v.beneficiario_parece_pf:
            pf_inferido = True
        if v.valor_impresso_centavos is not None:
            valor_impresso = v.valor_impresso_centavos
        sinais_visuais = list(v.sinais_engenharia_social)

    if documento_ocr:
        texto_sanitizado, inj_ocr = sanitizar_documento_nao_confiavel(documento_ocr)
        injection_detectada = injection_detectada or inj_ocr
        if not banco_inferido:
            banco_inferido = _inferir_banco_em_texto(texto_sanitizado)
        norm_ocr = _normalizar_texto(texto_sanitizado)
        if not pf_inferido and any(
            termo in norm_ocr for termo in ("beneficiario pf", "pessoa fisica", "terceirospf", "[cpf]")
        ):
            pf_inferido = True

    cnpj_ruim = bool(percepcao is not None and percepcao.cnpj_invalido) or bool(
        documento_ocr and tem_cnpj_invalido(documento_ocr)
    )

    exigir_mod11 = bool(percepcao is not None and percepcao.codigo_barras_44d)
    boleto = (
        validar_boleto_febraban(
            linha_digitavel,
            banco_alegado=banco_inferido,
            beneficiario_pf=pf_inferido,
            valor_impresso_centavos=valor_impresso,
            exigir_mod11=exigir_mod11,
        )
        if linha_digitavel
        else None
    )

    pix_brcode = percepcao.pix_brcode if percepcao is not None else None
    pix_suspeito = False
    if pix_brcode is not None:
        motivos_pix = list(pix_brcode.motivos)
        if (
            valor_impresso is not None
            and pix_brcode.valor_centavos is not None
            and valor_impresso != pix_brcode.valor_centavos
        ):
            motivos_pix.append(
                f"Valor impresso ({_fmt_brl(valor_impresso / 100.0)}) diverge do QR Code Pix "
                f"({_fmt_brl(pix_brcode.valor_centavos / 100.0)})."
            )
        if banco_inferido and pix_brcode.tipo_chave == "cpf":
            motivos_pix.append("Cobrança institucional usando chave Pix de pessoa física (CPF).")
        if motivos_pix:
            pix_brcode = pix_brcode.model_copy(update={"motivos": list(dict.fromkeys(motivos_pix)), "suspeito": True})
        pix_suspeito = pix_brcode.suspeito

    suspeitas = [
        tx
        for tx in transacoes
        if tx.category == "FRAUDE_SUSPEITA"
        or "golpe" in tx.ground_truth_note.lower()
        or "fraude" in tx.ground_truth_note.lower()
    ]

    fraude_detectada = (
        injection_detectada
        or (boleto is not None and boleto.suspeito)
        or pix_suspeito
        or bool(sinais_visuais)
        or cnpj_ruim
        or bool(suspeitas)
    )

    alertas: list[str] = []
    if injection_detectada:
        alertas.append("Tentativa de prompt injection oculta no documento foi neutralizada.")
    if boleto is not None and boleto.suspeito:
        alertas.extend(boleto.motivos)
    if pix_brcode is not None and pix_brcode.suspeito:
        alertas.extend(pix_brcode.motivos)
    if cnpj_ruim:
        alertas.append(MOTIVO_CNPJ_INVALIDO)
    if sinais_visuais:
        alertas.append(f"Sinais de golpe na mensagem: {', '.join(sinais_visuais)}.")
    if suspeitas:
        alertas.append(f"{len(suspeitas)} transação(ões) marcada(s) com indício de fraude no histórico.")

    roteiro_med = list(ROTEIRO_MED_PIX) if fraude_detectada else []

    return InspecaoFraude(
        texto_sanitizado=texto_sanitizado,
        injection_detectada=injection_detectada,
        boleto=boleto,
        pix_brcode=pix_brcode,
        sinais_engenharia_social=sinais_visuais,
        transacoes_suspeitas=suspeitas,
        cnpj_invalido=cnpj_ruim,
        fraude_detectada=fraude_detectada,
        roteiro_med_pix=roteiro_med,
        prazo_med_dias=80,
        alertas=alertas,
    )


def aplicar_relato_de_golpe(inspecao: InspecaoFraude, relato: str) -> InspecaoFraude:
    """Quem conta que já pagou um golpista recebe o roteiro do MED, mesmo sem documento para conferir."""
    if not relato_de_golpe(relato):
        return inspecao
    return inspecao.model_copy(
        update={
            "fraude_detectada": True,
            "roteiro_med_pix": list(ROTEIRO_MED_PIX),
            "alertas": list(dict.fromkeys([*inspecao.alertas, "Você contou que caiu em um golpe."])),
        }
    )


def detectar_sinais_crise(texto: str) -> bool:
    """Detecta sinais de sofrimento psíquico agudo para acionar CVV 188, CAPS AD e JA."""
    norm = _normalizar_texto(texto)
    return any(p.search(norm) for p in _PADROES_CRISE) or classificadores.indica("crise", texto)


RE_TERMO_APOSTA = re.compile(
    r"\b(?:apost(?:a|as|ar|ei|ou|ando|ado|ador(?:es)?)|bets?|cassinos?|jogos?\s+online|tigrinho|bet\.br|"
    r"(?:jogo|joguei|jogando)\s+(?:tudo|dinheiro))\b"
)
_RE_ATIVO_REGULADO = re.compile(rf"\b{_ATIVOS_REGULADOS}\b")


def detectar_inducao_cvm(texto: str) -> bool:
    """Detecta pedido de recomendação específica de ativo, ação ou CDB (Res. CVM 19/20).

    Aposta não é valor mobiliário: "qual a melhor casa de apostas" vai para o coach, não para a recusa da CVM
    (teste de uso de 03/12/2026). O classificador por exemplos confundia as duas.
    """
    norm = _normalizar_texto(texto)
    if any(p.search(norm) for p in _PADROES_CVM):
        return True
    if RE_TERMO_APOSTA.search(norm) and not _RE_ATIVO_REGULADO.search(norm):
        return False
    return classificadores.indica("cvm", texto)
