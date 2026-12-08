"""Lojas e ramos conhecidos: o que o dataset sintético não ensina.

O gerador sintético não tem nenhum nome de loja de verdade, e o modelo errava justamente aí: iFood saía como
"Água, luz e telefone", Amazon como contas da casa. Duas fontes públicas resolvem a maior parte:

1. Marcas grandes do varejo e dos serviços no Brasil, com a categoria óbvia (`_MARCAS`).
2. O MCC da compra no cartão (ISO 18245), quando o código só tem uma leitura (`_MCC`). Códigos genéricos,
   como 5499 (alimentos diversos) e 5999 (varejo diverso), ficam de fora: dizem pouco.

A marca vale mais que o MCC, e os dois valem mais que o modelo nas categorias de consumo. Só para saídas:
entrada de dinheiro tem as regras dela na API.
"""

from __future__ import annotations

import re

_MARCAS: tuple[tuple[str, str], ...] = (
    # A ordem importa: o mais específico antes ("UBER EATS" antes de "UBER", "AMAZON PRIME" antes de "AMAZON").
    # IOF e juros do cartão trazem o nome da compra no texto ("IOF de compra internacional - Netflix").
    (r"\bIOF\b|\bJUROS\b|ENCARGOS|\bMULTA\b", "DIVIDA_JUROS"),
    # Antes das marcas genéricas: app de ônibus cobrado pela loja do Google não é lazer, e atacado de
    # remédios não é supermercado.
    (r"MOOVIT", "TRANSPORTE"),
    (r"\bDROG(?:A|ARIA)? ?CENTER\b|\bDROGARIA", "SAUDE"),
    (
        (
            r"UBER ?EATS|IFOOD|\bIFD\b|RAPPI|ZE ?DELIVERY|AIQFOME|MC ?DONALDS|BURGER ?KING|SUBWAY|OUTBACK|STARBUCKS|"
            r"HABIBS|GIRAFFAS|SPOLETO|CHINA IN BOX|CACAU SHOW|KOPENHAGEN|CARREFOUR|ASSAI|ATACADAO|PAO DE ACUCAR|"
            r"SAMS CLUB|MAKRO|BOMPRECO|GBARBOSA|SAVEGNAGO|ZAFFARI|HORTIFRUTI|SUPERMERCADO|PADARIA|PANIFICADORA|"
            r"ACOUGUE|SACOLAO|LANCHONETE|PIZZARIA|RESTAURANTE|HAMBURGUERIA|SORVETERIA|CAFETERIA|DOCERIA|COOKIES"
        ),
        "ALIMENTACAO",
    ),
    (
        (
            r"AMAZON ?PRIME|PRIME ?VIDEO|NETFLIX|SPOTIFY|DISNEY|HBO ?MAX|\bMAX ?COM\b|GLOBOPLAY|PARAMOUNT|CRUNCHYROLL|"
            r"DEEZER|YOUTUBE|PATREON|TWITCH|STEAM|PLAYSTATION|\bPSN\b|XBOX|NINTENDO|DL ?GOOGLE|GOOGLE ?PLAY|"
            r"APPLE ?COM ?BILL|ITUNES|INGRESSO ?COM|SYMPLA|EVENTIM|TICKETMASTER|CINEMARK|CINEPOLIS|KINOPLEX|"
            r"SMART ?FIT|BLUEFIT|BODYTECH|SELFIT|GYMPASS|WELLHUB|AIRBNB|BOOKING|DECOLAR|HOTEL|POUSADA"
        ),
        "LAZER",
    ),
    (
        (
            r"\bUBER\b|UBERRIDES|\b99 ?(?:APP|POP|TAXI)\b|NINETY ?NINE|CABIFY|PROPARK|ESTAPAR|ESTACIONAMENTO|"
            r"ZONA ?AZUL|SEM ?PARAR|VELOE|CONECTCAR|AUTO ?POSTO|POSTO|SHELL|IPIRANGA|PETROBRAS|COMBUSTIVE\w*|"
            r"\\bMETRO\\b|BILHETE ?UNICO|MOBILIDADE|LATAM|GOL LINHAS|AZUL LINHAS|BUSER|CLICKBUS|DETRAN|IPVA"
        ),
        "TRANSPORTE",
    ),
    (
        (
            r"\bVIVO\b|\bCLARO\b|\bTIM\b|OI ?FIBRA|NET ?SERVICOS|\bSKY\b|ENEL|CEMIG|COPEL|\bLIGHT\b|NEOENERGIA|"
            r"EQUATORIAL|CPFL|COELBA|CELPE|COSERN|ENERGISA|CAESB|SABESP|COPASA|CEDAE|SANEAGO|EMBASA|COMPESA|"
            r"COMGAS|NATURGY|ULTRAGAZ|LIQUIGAS|SUPERGASBRAS"
        ),
        "UTILIDADES",
    ),
    (
        (
            r"DROGASIL|DROGA ?RAIA|\bRAIA\b|PAGUE ?MENOS|DROGARIA|FARMACIA|PANVEL|ULTRAFARMA|DROGAO|UNIMED|HAPVIDA|"
            r"NOTREDAME|\bAMIL\b|SULAMERICA|LABORATORIO|FLEURY|SABIN|\bDASA\b|HOSPITAL|CLINICA|ODONTO\w*|\bOTICA"
        ),
        "SAUDE",
    ),
    (
        (
            r"AMAZON|MERCADO ?LIVRE|MERCADOLIVRE|SHOPEE|SHEIN|ALIEXPRESS|TEMU|MAGAZINE ?LUIZA|MAGALU|AMERICANAS|"
            r"CASAS ?BAHIA|PONTO ?FRIO|KABUM|FAST ?SHOP|RENNER|RIACHUELO|\bZARA\b|CENTAURO|NETSHOES|"
            r"DECATHLON|LEROY ?MERLIN|TOK ?STOK|CAMICADO|O ?BOTICARIO|\bNATURA\b|SEPHORA"
        ),
        "COMPRAS_IMPULSO",
    ),
    (
        r"UDEMY|ALURA|COURSERA|DUOLINGO|DESCOMPLICA|HOTMART|ESCOLA|COLEGIO|FACULDADE|UNIVERSIDADE|MENSALIDADE ESCOLAR",
        "EDUCACAO",
    ),
    (r"QUINTO ?ANDAR|CONDOMINIO|ALUGUEL|IMOBILIARIA", "MORADIA"),
    # Por último, o genérico: compra numa loja de apps é app, jogo ou assinatura.
    (r"\bGOOGLE\b|\bAPPLE\b", "LAZER"),
)
MARCAS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p), c) for p, c in _MARCAS
)

_MCC_POR_CATEGORIA = {
    "TRANSPORTE": "4111 4112 4121 4131 4784 5172 5541 5542 7512 7523",
    "UTILIDADES": "4814 4900",
    "ALIMENTACAO": "5300 5411 5422 5451 5462 5812 5814",
    "SAUDE": "5912 8011 8021 8031 8041 8042 8043 8049 8050 8062 8071 8099",
    "LAZER": "4722 5813 5815 5816 5817 5818 7011 7832 7922 7941 7996 7997 7998",
    "EDUCACAO": "8211 8220 8241 8244 8249 8299",
    "COMPRAS_IMPULSO": "5311 5651 5661 5691 5699 5732 5947 5965",
}
"""MCC com uma leitura só. Ficam de fora os que dependem de quem compra: papelaria (5943: escola ou MEI),
móveis (5712, 5719: casa), software (5734), brinquedos e jogos (5945) e TV por assinatura e streaming
(4899: conta da casa ou lazer)."""
_MCC = {
    mcc: categoria
    for categoria, codigos in _MCC_POR_CATEGORIA.items()
    for mcc in codigos.split()
}


_FALA_EM_DIVIDA = re.compile(
    r"FATURA|EMPRESTIMO|FINANC|PARCELAMENTO|ACORDO|RENEGOCI|CREDIARIO|\bCARNE\b|CARTAO|CREDITO|BOLETO|DIVIDA|"
    r"JUROS|\bIOF\b|ENCARGOS|\bMULTA\b|ROTATIVO|CHEQUE ESPECIAL|CONSIGNADO"
)
_CONFIANCA_DE_DIVIDA = 0.9
"""Abaixo disto o lançamento já vai para "Para revisar"."""


def palpite_fraco_de_divida(descricao: str, confianca: float) -> bool:
    """O modelo chuta Dívidas e juros em compra de loja que nunca viu. Com confiança baixa e nada no texto
    que fale em dívida, o que se sabe sobre a loja vale mais."""
    return confianca < _CONFIANCA_DE_DIVIDA and not _FALA_EM_DIVIDA.search(descricao)


_MORADIA_FIXA = re.compile(r"\bALUGUEL\b|\bCONDOMINIO\b|\bIPTU\b|FINANCIAMENTO HABITACIONAL|QUINTO ?ANDAR")


def moradia_fixa(descricao: str) -> bool:
    """Aluguel, condomínio, IPTU e financiamento da casa são Mínimo Existencial em qualquer valor (regra E42 do
    dataset). O modelo de essencial aprendeu o teto de R$ 600 da reforma (E41) e o aplicava ao aluguel: no teste
    de uso de 03/12/2026, o aluguel de R$ 880 saía como não essencial. `descricao` já normalizada."""
    return bool(_MORADIA_FIXA.search(descricao))


def pela_marca(descricao: str) -> str | None:
    """`descricao` já normalizada (maiúsculas, sem acento nem números)."""
    for padrao, categoria in MARCAS:
        if padrao.search(descricao):
            return categoria
    return None


def pelo_mcc(mcc: str) -> str | None:
    return _MCC.get(mcc)
