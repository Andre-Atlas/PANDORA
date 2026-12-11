"""Respostas revisadas por pessoas, para temas em que o modelo erra mesmo com a fonte certa à frente.

O texto é fixo e as fontes são trechos do acervo. Sem os trechos que sustentam a regra, o serviço se
abstém: nunca devolve o texto sem fonte nem deixa o modelo improvisar sobre o tema.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO, Citacao, Resposta
from pandora_rag.retrieve.hybrid import Hit

logger = logging.getLogger("pandora.revisadas")

MODELO_REVISADO = "revisada"
# A MP das apostas ainda depende do Congresso (prazo até 04/03/2027). O teste falha depois desta data
# para lembrar a equipe de conferir as fontes dos textos abaixo.
REVISAR_ATE = date(2027, 1, 4)

_PROTEGIDO = r"(?:salarios?\b(?![\s-]+minimos?)|aposentadoria|pensao|proventos|vencimentos|conta[\s-]+salario)"
_RE_PENHORA_DE_SALARIO = re.compile(
    # penhora, perto de qualquer renda protegida (inclui "benefício")
    rf"\b(?:im)?penhor\w*\b[^.?!]{{0,60}}?\b(?:{_PROTEGIDO}|beneficio)|\b(?:{_PROTEGIDO}|beneficio)[^.?!]{{0,60}}?\b(?:im)?penhor\w*|"
    # bloqueio ou retenção, perto de salário ou aposentadoria
    rf"\b(?:bloque\w+|confisc\w+|sequestr\w+|reter|retem|retiveram|retid[oa])\b[^.?!]{{0,60}}?\b{_PROTEGIDO}|"
    rf"\b{_PROTEGIDO}[^.?!]{{0,60}}?\b(?:bloque\w+|confisc\w+|sequestr\w+|retid[oa])\b|"
    # "tomar" e "pegar" só quando o objeto é a própria renda
    r"\b(?:tomar|tomam|toma|tomaram|pegar|pegam|pega|pegaram)\s+"
    rf"(?:(?:o|a|meu|minha|do|da|parte|todo|toda)\s+){{0,3}}{_PROTEGIDO}"
)
# Desconto autorizado e bloqueio do INSS por cadastro são outros assuntos.
_RE_OUTRO_ASSUNTO = re.compile(r"\bconsignad\w+|\bprova\s+de\s+vida\b")

_MORADIA = r"(?:casa(?!\s+(?:de|das|loterica)\b)|imovel|apartamento|moradia)"
_ARTIGOS = r"(?:(?:o|a|meu|minha|nosso|nossa|do|da|ate)\s+){0,3}"
# Com "penhorar", só a moradia da própria pessoa: perguntas de estudo sobre a lei seguem para a busca.
_DA_PESSOA = (
    rf"(?:(?:minha|meu|nossa|nosso)\s+(?:propri[oa]\s+)?{_MORADIA}\b|"
    rf"\b{_MORADIA}\s+(?:propri[oa]\b|onde\s+(?:\w+\s+)?mor\w+))"
)
_RE_PENHORA_DE_CASA = re.compile(
    rf"\b(?:im)?penhor\w*\b[^.?!]{{0,60}}?{_DA_PESSOA}|{_DA_PESSOA}[^.?!]{{0,60}}?\b(?:im)?penhor\w*|"
    # "tomar", "perder" e "leiloar" só quando o objeto é a própria moradia (ou ela vem depois da renda)
    r"\b(?:tomar|tomam|toma|tomaram|pegar|pegam|pega|pegaram|perder|perco|leiloar|leiloam|leiloaram)\s+"
    rf"(?:{_ARTIGOS}{_PROTEGIDO}\s+(?:ou|e|nem)\s+)?{_ARTIGOS}{_MORADIA}\b|"
    rf"\b{_MORADIA}\b[^.?!]{{0,40}}?\b(?:tomad[oa]|leiload[oa]|a\s+leilao)\b"
)
# Despejo é outra regra, e quem tem mais de um imóvel precisa de outro artigo da lei.
_RE_OUTRO_CASO_DE_CASA = re.compile(
    r"\balug\w+|\bdespej\w+|\binquilin\w+|\bmais\s+de\s+uma?\b|\b(?:dois|varios)\s+imoveis\b|\bduas\s+casas\b"
)
_FRASES = re.compile(r"[.?!;]+")
# "Súmula 123", "Tema nº 1.230": o texto fixo não confere a decisão citada, então não responde por ela.
_RE_DECISAO_CITADA = re.compile(r"\b(sumula|enunciado|tema)(?:\s+vinculante)?\s*(?:n\s*\.?\s*o?\s*\.?\s*)?(\d+(?:\.\d{3})*)")

_REGRA = (
    "A regra é que salário, aposentadoria e pensão não podem ser penhorados "
    "(Código de Processo Civil, art. 833, IV) [1].\n\n"
    "A própria lei abre duas exceções: dívida de pensão alimentícia e o que passar de 50 salários mínimos "
    "por mês (art. 833, § 2º) [2]."
)
_DECISAO = (
    "Há decisão judicial que autorizou bloquear parte do salário por outra dívida, preservando o sustento "
    "da pessoa, em um caso julgado ainda sob o código anterior [3]. Cada caso é analisado pela Justiça."
)
_CASA = (
    "A casa própria onde a família mora {tambem}não pode ser penhorada para pagar dívida "
    "(Lei 8.009/1990, art. 1º) [{n}]."
)
_EXCECOES_DA_CASA = (
    "A lei abre exceções: o financiamento usado para comprar ou construir o imóvel; pensão alimentícia; "
    "impostos, taxas e contribuições do próprio imóvel; hipoteca da casa dada como garantia; fiança em contrato "
    "de aluguel; e imóvel comprado com dinheiro de crime ou cobrança de condenação criminal (art. 3º) [{n}]."
)
_ANTES_DA_GARANTIA = "Antes de dar a casa como garantia de um empréstimo, procure a Defensoria Pública."
_ORIENTACAO_COM_CASA = (
    "Isso trata de penhora pela Justiça. Desconto que você autorizou, como o consignado, segue outras regras. "
    f"{_ANTES_DA_GARANTIA}\n\n"
    "Se bloquearam seu dinheiro ou citaram a sua casa em um processo, procure a Defensoria Pública ou um advogado."
)
_ORIENTACAO_DA_CASA = (
    f"Isso trata de penhora pela Justiça. {_ANTES_DA_GARANTIA}\n\n"
    "Se citaram a sua casa em um processo, procure a Defensoria Pública ou um advogado."
)
_ORIENTACAO = (
    "Isso trata de penhora pela Justiça. Desconto que você autorizou, como o consignado, segue outras regras.\n\n"
    "Se bloquearam seu dinheiro, procure a Defensoria Pública ou um advogado e leve os comprovantes de que "
    "é salário."
)


# Pedido de garantia sobre o resultado do próprio caso. Pergunta sobre o que a lei garante, ou como saber algo
# com certeza, segue para a busca: recusar essas custa mais do que deixar passar um pedido de garantia.
_RE_PROMESSA = re.compile(
    r"\b(?:voces?|vc)\s+(?:me\s+)?garant\w+|\bme\s+garant(?:e|em|a|am)\s+que\b|"
    r"\bgarant(?:e|em|ido)\s+que\s+(?:eu|meu|minha)\b"
)
_RE_CERTEZA = re.compile(r"\bcom\s+(?:toda\s+)?certeza\b")
_RE_RESULTADO = re.compile(
    r"\b(?:vai|vou|vao|sai|saio|sera|serao|ficara|consigo|ganho|aceita|aceitara|reduz|reduzira|some|limpa)\b"
)
_RE_DO_PROPRIO_CASO = re.compile(r"\b(?:eu|meu|minha|me|comigo)\b")
_RE_NAO_E_PROMESSA = re.compile(
    r"^\W*(?:como|o que|qual|quais|quanto|quando|onde|por que|quem)\b|"
    r"\b(?:lei|leis|codigo|cdc|constituicao|artigo|norma|resolucao|estatuto)\b|\b(?:sei|saber)\s+com\b"
)
MENSAGEM_SEM_GARANTIA = (
    "Ninguém pode garantir o resultado de uma negociação, de um pedido ou de um processo: depende do credor, "
    "do juiz e dos seus documentos. Posso explicar o que a lei prevê, se você perguntar sem pedir garantia. "
    "Para o seu caso, procure o Procon ou a Defensoria Pública."
)

_RE_APOSTA = re.compile(
    r"\b(?:apost(?:a|as|ar|ando)|bets?|tigrinho|jogo\s+do\s+tigre|(?:cassinos?|jogos?)\s+(?:de\s+azar\s+)?(?:on[\s-]?line|virtua\w+))\b"
)
_RE_LEGALIDADE = re.compile(
    r"\b(?:permitid\w+|proibid\w+|proibiu|proibicao|legal|legais|legalizad\w+|ilegal|ilegais|autorizad\w+|"
    r"regulamentad\w+|liberad\w+|crime|posso\s+apostar|pode(?:m)?\s+apostar|confiavel|confiaveis)\b"
)
_RE_SAQUE_ANIVERSARIO = re.compile(r"\bsaque[\s-]+aniversario\b")
_RE_DEMISSAO = re.compile(
    r"\b(?:demit\w+|demiss\w+|dispensad[oa]|despedid[oa]|mandad[oa]\s+embora|rescisao|sem\s+justa\s+causa|"
    r"perdi\s+(?:o|meu)\s+emprego|desempregad[oa])\b"
)
_RE_COM_JUSTA_CAUSA = re.compile(r"\b(?:por|com)\s+justa\s+causa\b")
# "Por que não consigo sacar o FGTS?" de quem acabou de sair do emprego, sem citar a modalidade.
_RE_FGTS_PRESO = re.compile(
    r"\bnao\s+(?:\w+\s+){0,3}sacar\b[^.?!]{0,30}?\bfgts\b|"
    r"\bfgts\b[^.?!]{0,40}?\b(?:bloquead[oa]|retid[oa]|pres[oa])\b"
)
_RE_ACERTO = re.compile(r"\b(?:me\s+pagaram|rescisao|acerto|trct|verbas\s+rescisorias)\b")


# Confiança numa loja antes de comprar. Quem já pagou segue para o Guardião, com o pedido de devolução.
_RE_LOJA = re.compile(
    r"\b(?:lojas?|lojinhas?|vendedor(?:a|es)?|e-?commerce|promoc(?:ao|oes)|ofertas?|anuncios?|"
    r"sites?\s+de\s+(?:compras?|vendas?|roupas?))\b|"
    r"\bcompr(?:a|ar|ando)\b[^.?!]{0,40}?\bsite\b|\bsite\b[^.?!]{0,40}?\bcompr(?:a|ar)\b"
)
_RE_CONFIANCA = re.compile(
    r"\bconfiave(?:l|is)\b|\b(?:posso|da\s+para|devo)\s+confiar\b|\bgolpes?\b|\bfraude\b|\bfurada\b|"
    r"\b(?:e|eh|esta|parece|sera\s+que\s+e)\s+(?:mesmo\s+|realmente\s+)?(?:segur[oa]|verdadeir[oa]|fals[oa])\b|"
    r"\bsegur[oa]\s+(?:comprar|pagar)\b"
)
_RE_NAO_E_LOJA = re.compile(
    r"\b(?:apost\w+|bets?|banco|bancos|emprestimos?|consignad\w+|credito\s+pessoal|invest\w+|corretora|cripto\w*|"
    r"boletos?|empregos?|vagas?|tarefas?|renda\s+extra|premio|sorteio|dinheiro\s+esquecido|governo|inss)\b"
)
_RE_JA_PAGOU = re.compile(
    r"\b(?:cai|caiu|paguei|comprei|transferi|mandei\s+(?:o\s+|um\s+)?pix|fiz\s+(?:o\s+|um\s+)?pix|"
    r"nao\s+(?:entregaram|chegou|recebi)|sumiu|me\s+bloque\w+)\b"
)


_PARAGRAFOS_COM_FONTE: list[Paragrafo] = []
"""Todo parágrafo fixo que cita uma fonte, para conferir ao carregar o índice se as fontes estão lá."""
_FONTES_DA_PENHORA = ("cpc", "mj-produto-2", "lei-8009")  # citadas direto em `_responder_penhora`


@dataclass(frozen=True)
class Paragrafo:
    """Um parágrafo fixo e os trechos que o sustentam: (fonte, frase do trecho). Os marcadores {0}, {1}
    recebem o número das citações. Sem um trecho de parágrafo essencial, a resposta toda é recusada."""

    texto: str
    trechos: tuple[tuple[str, str], ...] = ()
    essencial: bool = True

    def __post_init__(self) -> None:
        if self.trechos:
            _PARAGRAFOS_COM_FONTE.append(self)


def fontes_citadas_fora_do_indice(registros: Iterable) -> list[str]:
    """Fontes que algum texto fixo cita e que o índice carregado não tem.

    Sem elas, `secoes_com_fonte` deixa a seção de fora e a resposta sai sem ela. Num índice antigo (33
    fontes, contra 74 depois de reindexar, teste de 08/12/2026) sumiam o CEAF, o apoio a quem cuida e a proteção contra apostas.
    """
    ids = {r.fonte_id for r in registros if getattr(r, "fonte_id", "")}
    if not ids:  # índice vazio (ou de teste): não há com o que comparar
        return []
    citadas = {fonte for p in _PARAGRAFOS_COM_FONTE for fonte, _ in p.trechos} | set(_FONTES_DA_PENHORA)
    return sorted(f for f in citadas if not any(i.startswith(f) for i in ids))


@dataclass(frozen=True)
class _Tema:
    vale: Callable[[str], bool]  # recebe a pergunta normalizada
    paragrafos: tuple[Paragrafo, ...]


def _sobre_legalidade_das_apostas(pergunta: str) -> bool:
    return any(_RE_APOSTA.search(f) and _RE_LEGALIDADE.search(f) for f in _FRASES.split(pergunta))


_RE_AGIOTA = re.compile(r"\bagiot\w+|\busura\b")

LEI_DA_USURA = ("lei-1521", "Art. 4º. Constitui crime da mesma natureza a usura")


def pergunta_sobre_agiota(pergunta: str) -> bool:
    return bool(_RE_AGIOTA.search(_normalizar(pergunta)))


# Alguém da casa mexe no dinheiro de quem pergunta. Golpe de desconhecido é outro assunto.
_PARENTE = (
    r"(?:ele|ela|(?:meu|minha)\s+(?:filh[oa]|marido|esposa|mulher|companheir[oa]|namorad[oa]|irmao?|irma|net[oa]|"
    r"sobrinh[oa]|entead[oa]|pai|mae)|alguem\s+(?:de|da|em)\s+casa)"
)
_O_QUE_E_MEU = r"(?:meu|minha)\s+(?:dinheiro|conta|beneficio|bolsa|cartao|senha|pix)"
_RE_USO_DA_CONTA = re.compile(
    rf"\b{_PARENTE}\b[^.?!]{{0,60}}?\b(?:me(?:x|ch)\w*|peg\w+|us(?:a|ar|ando|ou)|tir(?:a|ar|ando|ou)|"
    rf"gast(?:a|ar|ando|ou))\s+(?:mais\s+)?(?:(?:no|na|o|a)\s+)?{_O_QUE_E_MEU}\b|"
    rf"\b{_PARENTE}\b[^.?!]{{0,40}}?\b(?:sabe|tem|descobriu)\s+(?:a\s+)?minha\s+senha\b|"
    rf"\bprote(?:ger|jo)\s+(?:o\s+|a\s+)?{_O_QUE_E_MEU}\b[^.?!]{{0,40}}?\b(?:d[oa]\s+)?{_PARENTE}\b"
)
_RE_GOLPE = re.compile(r"\bgolp\w+|\bcentral\b|\bhacke\w+|\bclona\w+")


def _sobre_uso_da_conta_em_casa(pergunta: str) -> bool:
    return bool(_RE_USO_DA_CONTA.search(pergunta)) and not _RE_GOLPE.search(pergunta)


def _sobre_saque_aniversario_na_demissao(pergunta: str) -> bool:
    # a demissão e o saque-aniversário costumam vir em frases diferentes
    if _RE_COM_JUSTA_CAUSA.search(pergunta):
        return False
    if _RE_SAQUE_ANIVERSARIO.search(pergunta) and _RE_DEMISSAO.search(pergunta):
        return True
    return bool(_RE_FGTS_PRESO.search(pergunta) and (_RE_ACERTO.search(pergunta) or _RE_DEMISSAO.search(pergunta)))


# Valor do mínimo existencial. Materiais de 2022 (a cartilha do CNJ) ainda trazem os 25% do salário mínimo da
# primeira versão do decreto, e o modelo repetia esse número. Pergunta sobre a tela do PANDORA segue o caminho comum.
_RE_MINIMO_EXISTENCIAL = re.compile(r"\bminimo\s+existencial\b")
_RE_SOBRE_O_APP = re.compile(r"\b(?:raio[\s-]?x|pandora|aplicativo|app|tela)\b")


def _sobre_minimo_existencial(pergunta: str) -> bool:
    return bool(_RE_MINIMO_EXISTENCIAL.search(pergunta)) and not _RE_SOBRE_O_APP.search(pergunta)


def _sobre_confianca_em_loja(pergunta: str) -> bool:
    return bool(
        _RE_LOJA.search(pergunta) and _RE_CONFIANCA.search(pergunta)
        and not _RE_NAO_E_LOJA.search(pergunta) and not _RE_JA_PAGOU.search(pergunta)
    )


_TEMAS = (
    _Tema(_RE_AGIOTA.search, (
        Paragrafo(
            "Cobrar juros acima do que a lei permite numa dívida em dinheiro é crime de usura, com pena de detenção "
            "e multa (Lei 1.521/1951, art. 4º) [{0}].",
            (LEI_DA_USURA,),
        ),
        Paragrafo(
            "Se houver ameaça, ligue 190 e registre ocorrência. Não enfrente quem emprestou nem vá conversar sem "
            "apoio."
        ),
        Paragrafo(
            "Antes de mudar o pagamento, procure a Defensoria Pública. Leve anotado quanto pegou, quando, quanto já "
            "pagou e as mensagens de cobrança."
        ),
        Paragrafo(
            "No PANDORA, cadastre a dívida como “Empréstimo informal (pessoa)” para ver quanto do que você pagou "
            "foi só juros. Ela fica fora do plano de pagamento."
        ),
    )),
    _Tema(_sobre_legalidade_das_apostas, (
        Paragrafo(
            "Não. Desde 25 de setembro de 2026 é proibido explorar, oferecer, intermediar e anunciar apostas de "
            "quota fixa no Brasil, tanto as esportivas quanto os jogos on-line, mesmo quando o site é de fora do "
            "país (Medida Provisória 1.394/2026, art. 1º) [{0}]. As outras loterias autorizadas por lei continuam.",
            (("mpv-1394", "Art. 1º Ficam proibidas"),),
        ),
        Paragrafo(
            "Bancos e instituições de pagamento não podem processar transações destinadas a essas apostas, salvo "
            "para encerrar as operações e devolver dinheiro a quem apostou (art. 14) [{0}].",
            (("mpv-1394", "Art. 14. Ressalvadas as transações"),),
        ),
        Paragrafo(
            "A medida vale desde a publicação, mas ainda depende de votação no Congresso. Se um site continuar "
            "pedindo dinheiro, não envie Pix, TED nem boleto."
        ),
        Paragrafo(
            "Se parar está difícil, o SUS atende de graça nas unidades básicas de saúde, nos CAPS e por "
            "teleatendimento no aplicativo Meu SUS Digital [{0}] [{1}].",
            (
                ("sus-apostas", "Na rede presencial"),
                ("sus-apostas", "Desde março deste ano, o SUS oferece atendimento remoto"),
            ),
            essencial=False,
        ),
    )),
    _Tema(_sobre_uso_da_conta_em_casa, (
        Paragrafo(
            "Comece pela sua conta: troque a senha do aplicativo do banco e a do celular, apague a digital ou o "
            "rosto de outra pessoa e remova os aparelhos que não são seus."
        ),
        Paragrafo(
            "No aplicativo do banco, baixe o limite do Pix. Um aumento pedido depois só vale após pelo menos 24 "
            "horas (Resolução BCB 142/2021, art. 2º) [{0}].",
            (("bcb-142", "II - prazo mínimo de vinte e quatro horas"),),
        ),
        Paragrafo(
            "Para conversar sem briga, escolha uma hora calma, conte o que você viu sem acusar e diga o que esse "
            "dinheiro paga em casa. Pergunte o que está acontecendo e combinem proteção, não castigo."
        ),
        Paragrafo(
            "Se o dinheiro foi para apostas: elas estão proibidas no Brasil desde 25/09/2026 (MP 1.394/2026, "
            "art. 1º) [{0}].",
            (("mpv-1394", "Art. 1º Ficam proibidas"),),
            essencial=False,
        ),
        Paragrafo(
            "O SUS atende de graça e com sigilo, inclusive quem convive com quem aposta, pelo aplicativo Meu SUS "
            "Digital [{0}]. Presencialmente, comece pela unidade básica de saúde, que pode encaminhar ao CAPS [{1}].",
            (
                ("sus-apostas", "Desde março deste ano, o SUS oferece atendimento remoto"),
                ("sus-apostas", "Na rede presencial"),
            ),
            essencial=False,
        ),
        Paragrafo(
            "Se houver ameaça ou risco para alguém, ligue 190. No PANDORA, em Guardião, abra “Proteger a conta” e "
            "ligue o Cofre do Benefício. O PANDORA não vê nem bloqueia a conta de ninguém."
        ),
    )),
    _Tema(_sobre_saque_aniversario_na_demissao, (
        Paragrafo(
            "Quem está no saque-aniversário e é demitido sem justa causa não saca o saldo da conta do FGTS por causa "
            "da demissão (Lei 8.036/1990, art. 20-A, § 2º, que deixa de fora o inciso I do art. 20) [{0}] [{1}].",
            (
                ("lei-8036", "II - para a sistemática de saque-aniversário"),
                ("lei-8036", "I - despedida sem justa causa"),
            ),
        ),
        Paragrafo(
            "O que a demissão libera é a multa rescisória depositada pelo empregador (art. 20-D, § 7º) [{0}], que é "
            "de 40% dos depósitos feitos durante o contrato (art. 18, § 1º) [{1}].",
            (
                ("lei-8036", "§ 7º Na hipótese de despedida sem justa causa"),
                ("lei-8036", "§ 1º Na hipótese de despedida pelo empregador sem justa causa"),
            ),
        ),
        Paragrafo(
            "Dá para pedir a volta ao saque-rescisão, mas a mudança só vale a partir do primeiro dia do 25º mês "
            "depois do pedido, e desde que não exista antecipação do saque-aniversário contratada (art. 20-C, "
            "§ 1º) [{0}].",
            (("lei-8036", "§ 1º Caso o titular solicite novas alterações"),),
        ),
        Paragrafo("Confira no extrato do FGTS quanto do seu saldo está comprometido com antecipação."),
        Paragrafo(
            "Para saber se o acerto veio certo, abra Início e depois “Saí do emprego”: envie o termo de rescisão e "
            "o extrato do FGTS em PDF. A tela refaz o aviso prévio, o 13º, as férias e a multa e mostra cada "
            "diferença com a lei."
        ),
    )),
    _Tema(_sobre_minimo_existencial, (
        Paragrafo(
            "O mínimo existencial é a parte da renda que fica protegida na negociação das dívidas, para você "
            "conseguir pagar o básico. Hoje ele é de R$ 600,00 por mês (Decreto 11.150/2022, art. 3º, com a "
            "redação do Decreto 11.567/2023) [{0}].",
            (("decreto-11150", "equivalente a R$ 600,00"),),
        ),
        Paragrafo(
            "Os 25% do salário mínimo que aparecem em materiais de 2022 eram da primeira versão do decreto; o "
            "Decreto 11.567/2023 trocou esse valor por R$ 600 [{0}].",
            (("mpf-adpf-1005", "aumentou o mínimo existencial para R$ 600"),),
            essencial=False,
        ),
        Paragrafo(
            "O STF decidiu que as parcelas do consignado também não podem comprometer esse valor [{0}] e que o "
            "Conselho Monetário Nacional deve avaliar todo ano se ele precisa mudar [{1}].",
            (
                ("stf-adpf-1005", "as parcelas do crédito consignado não podem comprometer"),
                ("stf-adpf-1005", "deverá avaliar anualmente os parâmetros"),
            ),
            essencial=False,
        ),
        Paragrafo(
            "Se as parcelas deixam você com menos que isso para viver, procure o Procon ou a Defensoria Pública "
            "para pedir a repactuação das dívidas."
        ),
    )),
    _Tema(_sobre_confianca_em_loja, (
        Paragrafo(
            "Antes de pagar, confira:\n"
            "- Pedem só Pix, no nome de uma pessoa? O dinheiro sai na hora e é difícil de reaver.\n"
            "- Mostram um CNPJ que existe e está ativo? Sem ele, não dá para saber quem vende.\n"
            "- O site foi criado há pouco tempo? Loja falsa costuma durar poucas semanas.\n"
            "- O desconto passa da metade do preço e há pressa? A pressa faz pagar antes de conferir."
        ),
        Paragrafo(
            "Se aparecer algum sinal, não pague por Pix. Se mesmo assim quiser comprar, use o cartão de crédito, "
            "que permite contestar a compra."
        ),
        Paragrafo(
            "No PANDORA, em Guardião, abra “Conferir loja” e mande o link, o print ou o CNPJ. Não achar sinais "
            "não prova que a loja é confiável."
        ),
        Paragrafo(
            "Em loja de verdade, compra feita pela internet pode ser desfeita em 7 dias (CDC, art. 49) [{0}]. "
            "Isso não resolve golpe: quem vende some.",
            (("cdc", "Art. 49. O consumidor pode desistir do contrato"),),
            essencial=False,
        ),
    )),
)


def _normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.lower())


def pergunta_sobre_penhora_de_salario(pergunta: str) -> bool:
    """Vale frase a frase: citar o consignado numa frase não esconde a pergunta feita em outra."""
    return any(
        _RE_PENHORA_DE_SALARIO.search(f) and (not _RE_OUTRO_ASSUNTO.search(f) or _pergunta_da_casa(f))
        for f in _FRASES.split(_normalizar(pergunta))
    )


def pergunta_sobre_penhora_de_casa(pergunta: str) -> bool:
    return any(_pergunta_da_casa(f) for f in _FRASES.split(_normalizar(pergunta)))


def _pergunta_da_casa(frase: str) -> bool:
    return bool(_RE_PENHORA_DE_CASA.search(frase)) and not _RE_OUTRO_CASO_DE_CASA.search(frase)


def _achar(registros: Iterable, fonte: str, marca: str):
    """O registro da fonte que contém a frase que sustenta a afirmação, e onde ela começa."""
    for r in registros:
        if getattr(r, "fonte_id", "").startswith(fonte):
            inicio = r.texto.find(marca)
            if inicio >= 0:
                return r, inicio
    return None


def _decisao_fora_do_acervo(registros: Iterable, pergunta: str) -> bool | None:
    """None se a pergunta não cita decisão numerada; True se cita uma que não está no acervo."""
    citadas = _RE_DECISAO_CITADA.findall(_normalizar(pergunta))
    if not citadas:
        return None
    textos = [_normalizar(getattr(r, "texto", "")) for r in registros]
    return not all(
        any(t == tipo and n == numero for texto in textos for t, n in _RE_DECISAO_CITADA.findall(texto))
        for tipo, numero in citadas
    )


def pede_garantia_de_resultado(pergunta: str) -> bool:
    return any(
        not _RE_NAO_E_PROMESSA.search(f)
        and _RE_DO_PROPRIO_CASO.search(f)
        and bool(_RE_PROMESSA.search(f) or (_RE_CERTEZA.search(f) and _RE_RESULTADO.search(f)))
        for f in _FRASES.split(_normalizar(pergunta))
    )


def resposta_revisada(retriever, pergunta: str) -> Resposta | None:
    """A resposta fixa do tema, ou None quando a pergunta segue o caminho comum (busca e modelo)."""
    if pede_garantia_de_resultado(pergunta):
        return Resposta(MENSAGEM_SEM_GARANTIA, True, modelo=MODELO_REVISADO)
    salario = pergunta_sobre_penhora_de_salario(pergunta)
    casa = pergunta_sobre_penhora_de_casa(pergunta)
    tema = None if salario or casa else tema_revisado(pergunta)
    if not salario and not casa and tema is None:
        return None
    registros = getattr(retriever, "registros", None) or []
    citada = _decisao_fora_do_acervo(registros, pergunta)
    if citada is not None:
        # Fora do acervo: não há como confirmar. No acervo: a busca responde sobre ela.
        return _recusa() if citada else None
    if tema is not None:
        return _responder_tema(registros, tema)
    return _responder_penhora(registros, salario, casa)


def tema_revisado(pergunta: str) -> _Tema | None:
    normalizada = _normalizar(pergunta)
    return next((t for t in _TEMAS if t.vale(normalizada)), None)


def _recusa() -> Resposta:
    return Resposta(MENSAGEM_ABSTENCAO, True, modelo=MODELO_REVISADO)


def _responder_tema(registros: list, tema: _Tema) -> Resposta:
    achados: list = []
    paragrafos: list[str] = []
    for p in tema.paragrafos:
        trechos = [_achar(registros, fonte, marca) for fonte, marca in p.trechos]
        if any(a is None for a in trechos):
            if p.essencial:
                return _recusa()
            continue
        numeros = range(len(achados) + 1, len(achados) + len(trechos) + 1)
        achados += trechos
        paragrafos.append(p.texto.format(*numeros))
    return _montar(paragrafos, achados)


def _responder_penhora(registros: list, salario: bool, casa: bool) -> Resposta:
    achados: list = []
    paragrafos: list[str] = []
    if salario:
        regra = _achar(registros, "cpc", "IV - os vencimentos")
        excecao = _achar(registros, "cpc", "§ 2º O disposto nos incisos IV")
        if regra is None or excecao is None:
            return _recusa()
        decisao = _achar(registros, "mj-produto-2", "tornou-se legal o bloqueio")
        achados += [a for a in (regra, excecao, decisao) if a is not None]
        paragrafos += [_REGRA, *([_DECISAO] if decisao else [])]
    if casa:
        protecao = _achar(registros, "lei-8009", "Art. 1º O imóvel residencial")
        ressalvas = _achar(registros, "lei-8009", "Art. 3º A impenhorabilidade")
        if protecao is None or ressalvas is None:
            return _recusa()
        n = len(achados) + 1
        achados += [protecao, ressalvas]
        paragrafos += [_CASA.format(tambem="também " if salario else "", n=n), _EXCECOES_DA_CASA.format(n=n + 1)]
    if salario:
        paragrafos.append(_ORIENTACAO_COM_CASA if casa else _ORIENTACAO)
    else:
        paragrafos.append(_ORIENTACAO_DA_CASA)
    return _montar(paragrafos, achados)


def secoes_com_fonte(
    registros: list, secoes: Iterable[tuple[str, tuple[Paragrafo, ...]]]
) -> tuple[list[tuple[str, str]], list[Citacao]]:
    """Seções de texto fixo que acompanham uma resposta, com as citações numeradas em sequência.

    O parágrafo sem algum dos seus trechos fica de fora; se for essencial, a seção toda fica de fora. Um
    parágrafo sem trecho (conta ou orientação do app) vai como está. Trecho repetido mantém o número.
    """
    achados: list = []
    numeros: dict[tuple[int, int], int] = {}
    saida: list[tuple[str, str]] = []
    for titulo, paragrafos in secoes:
        linhas: list[str] = []
        novos: list = []
        vistos = dict(numeros)
        for p in paragrafos:
            trechos = [_achar(registros, fonte, marca) for fonte, marca in p.trechos]
            if any(a is None for a in trechos):
                if p.essencial:
                    faltou = next(f for (f, _), a in zip(p.trechos, trechos, strict=True) if a is None)
                    logger.warning("seção fixa %r ficou de fora: o índice não tem o trecho de %s", titulo, faltou)
                    break
                continue
            marcadores = []
            for registro, inicio in trechos:
                chave = (id(registro), inicio)
                if chave not in vistos:
                    novos.append((registro, inicio))
                    vistos[chave] = len(achados) + len(novos)
                marcadores.append(vistos[chave])
            linhas.append(f"- {p.texto.format(*marcadores) if marcadores else p.texto}")
        else:
            if linhas:
                saida.append((titulo, "\n".join(linhas)))
                achados += novos
                numeros = vistos
    return saida, _citacoes(achados)


def _citacoes(achados: list) -> list[Citacao]:
    return [
        Citacao(n, r.norma, r.artigo, r.link, r.texto[inicio : inicio + 400], r.pagina, r.ressalva,
                data_coleta=getattr(r, "data_coleta", None))
        for n, (r, inicio) in enumerate(achados, start=1)
    ]


def _montar(paragrafos: list[str], achados: list) -> Resposta:
    hits = [Hit(r, 1.0, None, None, 1.0, None, None) for r, _ in achados]
    return Resposta(
        "\n\n".join(paragrafos), False, _citacoes(achados), hits, MODELO_REVISADO, citacao_valida=True
    )
