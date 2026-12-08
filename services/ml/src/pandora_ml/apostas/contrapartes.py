"""Contrapartes que se comportam como casa de aposta, mesmo sem nome de operadora (RF04).

Parte das apostas passa por intermediadoras de pagamento (carteiras, "pagamentos rápidos") cujo nome
não diz nada. O que as entrega é o comportamento do Pix: vários envios fracionados, de madrugada, à
mesma contraparte, em mais de um dia. A regra olha só os lançamentos que a pessoa já tem; não consulta
ninguém e não usa o nome para acusar: sem repetição em mais de um dia, nada é marcado.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from pandora_ml.apostas.detector import normalizar_texto

JANELA_DA_RAJADA = timedelta(hours=3)
ENVIOS_NA_RAJADA = 3
DIAS_COM_RAJADA = 2
ENVIOS_NA_RAJADA_LONGA = 4
"""Uma rajada só, mas de 4 envios ou mais, também basta."""
NOITE_DE = 22
NOITE_ATE = 6
PALAVRA_CURTA = 2
"""Primeira palavra com até 2 caracteres ("V", "99") sozinha juntaria empresas sem relação; a chave leva a segunda."""
_RUIDO = re.compile(r"\b(?:PIX ENVIADO|PIX RECEBIDO|PIX|PREMIO|COMPRA DEBITO|COMPRA CARTAO|OPERADORA|LTDA|PAG)\b")
_REFERENCIA = re.compile(r"\bREF\d+\b")
_SO_PIX_OU_PAGADOR = re.compile(r"PIX|\*|\bPAG\b")
# "Transferência enviada pelo Pix|MARIA EDUARDA ..." (Open Finance) e "... Pix *** - *** - NU PAGAMENTOS" (extrato,
# com a pessoa mascarada): quem recebe vem depois da frase, e a frase nunca é a contraparte.
_TRANSFERENCIA_POR_PIX = re.compile(r"^\s*TRANSFER.NCIA\s+(?:ENVIADA|RECEBIDA)(?:\s+PELO\s+PIX)?\s*[|:\-]?\s*(.*)$")


def chave_da_contraparte(descricao: str) -> str:
    """Primeira palavra do nome da contraparte: `PAGBET*X`, `X *REF12` e `PIX ENVIADO X LTDA` viram `X`.

    Transferência para pessoa (`Transferência enviada pelo Pix|NOME SOBRENOME`) usa nome e sobrenome;
    mascarada, fica vazia."""
    texto = str(descricao or "").upper()
    transferencia = _TRANSFERENCIA_POR_PIX.match(texto)
    if transferencia:
        quem = transferencia.group(1)
        if quem.lstrip().startswith("*"):
            return ""  # destinatário mascarado: não dá para saber se é a mesma pessoa, então não agrupa
        # Pessoa física: nome e sobrenome, para "MARIA EDUARDA" e "MARIA JOSE" não virarem a mesma contraparte.
        return " ".join(normalizar_texto(quem).split()[:2])
    if "*" in texto:
        antes, depois = texto.split("*", 1)
        texto = antes if depois.strip().startswith("REF") else depois
    normal = _REFERENCIA.sub("", _RUIDO.sub(" ", normalizar_texto(texto)))
    palavras = normal.split()
    if not palavras:
        return ""
    if len(palavras[0]) <= PALAVRA_CURTA and len(palavras) > 1:
        return f"{palavras[0]} {palavras[1]}"  # "V-CONNECT X" e "99 TECNOLOGIA": uma letra ou um número não identificam
    return palavras[0]


PREFIXO_MINIMO = 8
"""Nome cortado pelo banco: chave de 2+ termos e 8+ caracteres cuja última palavra começa a mesma palavra de outra."""


def _e_nome_cortado(curta: str, longa: str) -> bool:
    """`LEGACY GAMI` é `LEGACY GAMING` cortado. Uma palavra só não vale: `PAGAMENTO` não é `PAGAMENTOS`."""
    if " " not in curta or len(curta) < PREFIXO_MINIMO or len(longa) <= len(curta):
        return False
    return longa.startswith(curta) and longa.split()[: len(curta.split()) - 1] == curta.split()[:-1]


def _unificar_chaves(chaves: Iterable[str]) -> dict[str, str]:
    """Liga cada chave à mais longa de que ela é o nome cortado.

    Exemplo: `LEGACY GAMI` (recebido) e `LEGACY GAMING` (enviado)."""
    unicas = sorted(set(chaves), key=len, reverse=True)
    return {c: next((o for o in unicas if _e_nome_cortado(c, o)), c) for c in unicas}


def _de_madrugada(momento: datetime) -> bool:
    return momento.hour >= NOITE_DE or momento.hour < NOITE_ATE


JANELA_DO_PREMIO = timedelta(hours=24)
"""Prêmio devolvido pela mesma contraparte até 24 horas depois de um envio fecha o ciclo da aposta."""
ENVIOS_PEQUENOS_NO_CICLO = 3
RETORNOS_NO_CICLO = 2
"""Ciclo de retorno: 3+ envios pequenos e redondos à mesma empresa e 2+ Pix recebidos dela em até 24 horas de um deles.
O retorno não precisa dizer "prêmio": o extrato de conta corrente só traz "Pix - Recebido" e o nome."""
_DEVOLUCAO = re.compile(r"DEVOLV|ESTORN|REEMBOLS")
_PESSOA = re.compile(r"\bCONTATO\b|[*•x]{3}\.?\d{3}\.?\d{3}-?[*•x]{2}", re.IGNORECASE)


def _parece_pessoa(descricao: str) -> bool:
    """Pix a pessoa: nome depois de "Transferência enviada pelo Pix", CPF mascarado ou contato da agenda."""
    return bool(_TRANSFERENCIA_POR_PIX.match(str(descricao or "").upper()) or _PESSOA.search(str(descricao or "")))


def contrapartes_com_rajada_noturna(lancamentos: Iterable[tuple[datetime, int, str]]) -> frozenset[str]:
    """Contrapartes que se comportam como casa de aposta. Dois comportamentos bastam:

    - rajada noturna: pelo menos 3 envios em 3 horas, a maioria de madrugada, em 2 dias ou mais (ou 4 envios
      quase todos de madrugada, num dia só);
    - ciclo do prêmio: um envio e, em até 24 horas, um "prêmio" pago pela mesma contraparte, a qualquer hora.

    Pessoa (Pix a um contato ou a um CPF) só entra com o ciclo do prêmio: madrugada de Pix para a família
    não é aposta.

    `lancamentos` traz (momento, valor, descrição); valor negativo é saída. Só entram envios por Pix,
    por carteira ou intermediadora: compra de cartão na mesma loja não conta.
    """
    itens = [(m, v, d, chave_da_contraparte(d)) for m, v, d in lancamentos]
    canonica = _unificar_chaves(c for *_, c in itens if c)
    envios: dict[str, list[datetime]] = defaultdict(list)
    premios: dict[str, list[datetime]] = defaultdict(list)
    retornos: dict[str, list[datetime]] = defaultdict(list)
    pequenos: dict[str, list[datetime]] = defaultdict(list)
    pessoas: set[str] = set()
    for momento, valor, descricao, bruta in itens:
        if not bruta:
            continue
        chave = canonica[bruta]
        if valor > 0 and e_premio_recebido(valor, descricao):
            premios[chave].append(momento)
        elif valor > 0 and e_retorno_de_pix(valor, descricao):
            retornos[chave].append(momento)
        elif valor < 0 and _SO_PIX_OU_PAGADOR.search(normalizar_texto(descricao) + ("*" if "*" in descricao else "")):
            envios[chave].append(momento)
            if _deposito_pequeno_e_redondo(valor):
                pequenos[chave].append(momento)
            if _parece_pessoa(descricao):
                pessoas.add(chave)
    com_ciclo = {
        chave
        for chave, momentos in premios.items()
        if any(timedelta(0) <= p - e <= JANELA_DO_PREMIO for p in momentos for e in envios.get(chave, ()))
    }
    com_retorno = {
        chave
        for chave, momentos in retornos.items()
        if chave not in pessoas
        and len(pequenos.get(chave, ())) >= ENVIOS_PEQUENOS_NO_CICLO
        and sum(any(timedelta(0) <= r - e <= JANELA_DO_PREMIO for e in pequenos[chave]) for r in momentos)
        >= RETORNOS_NO_CICLO
    }
    suspeitas = com_ciclo | com_retorno
    for chave, momentos in envios.items():
        momentos.sort()
        dias = set()
        rajada_longa = False
        for i, inicio in enumerate(momentos):
            fim = i
            while fim + 1 < len(momentos) and momentos[fim + 1] - inicio <= JANELA_DA_RAJADA:
                fim += 1
            janela = momentos[i : fim + 1]
            if len(janela) >= ENVIOS_NA_RAJADA and sum(_de_madrugada(m) for m in janela) >= 2:
                dias.add(inicio.date())
                rajada_longa = rajada_longa or (
                    len(janela) >= ENVIOS_NA_RAJADA_LONGA and sum(_de_madrugada(m) for m in janela) >= len(janela) - 1
                )
        if (len(dias) >= DIAS_COM_RAJADA or rajada_longa) and chave not in pessoas:
            suspeitas.add(chave)
    # quem consulta pela chave bruta (a API) precisa achar também a grafia cortada
    return frozenset(suspeitas | {bruta for bruta, chave in canonica.items() if chave in suspeitas})


JANELA_DO_DEPOSITO = timedelta(hours=2)
DEPOSITOS_NA_JANELA = 3
CONTRAPARTES_NA_JANELA = 2
DIAS_COM_DEPOSITOS = 2
"""Rajadas de depósito em 2 dias diferentes: um dia só (feira, festa, racha) não marca ninguém."""
DEPOSITOS_NA_RAJADA_FORTE = 6
CONTRAPARTES_NA_RAJADA_FORTE = 3
"""Uma rajada só basta se for forte: 6 envios ou mais, a 3 empresas ou mais, em 2 horas."""
DEPOSITO_MAXIMO_CENTAVOS = 10_000
"""Depósito de casa de aposta é pequeno: até R$ 100."""
DEPOSITO_MULTIPLO_CENTAVOS = 500
"""E redondo: múltiplos de R$ 5 (R$ 10, 20, 50). Compra comum raramente cai em valor redondo."""


def _deposito_pequeno_e_redondo(valor: int) -> bool:
    return valor < 0 and -valor <= DEPOSITO_MAXIMO_CENTAVOS and (-valor) % DEPOSITO_MULTIPLO_CENTAVOS == 0


def depositos_fracionados(lancamentos: Sequence[tuple[datetime, int, str]]) -> frozenset[int]:
    """Posições dos Pix pequenos e redondos que formam um depósito fracionado em empresas de pagamento.

    Quem aposta com frequência deposita em pedaços (R$ 10, 20, 50), e cada pedaço sai para uma
    intermediadora diferente, porque as casas giram a conta de recebimento. Por isso a regra não olha o
    nome nem a hora, e sim o comportamento. Uma rajada é 3 envios ou mais em 2 horas, a pelo menos 2
    empresas diferentes. Marca quando há rajadas em 2 dias diferentes, ou uma só rajada forte (6 envios ou
    mais, a 3 empresas ou mais): um dia isolado de compras pequenas (feira, festa) não acusa ninguém.
    Uma contraparte pega numa rajada leva junto os outros envios pequenos e redondos dela.

    `lancamentos` traz (momento, valor, descrição), com valor negativo na saída. Só contam Pix a empresa:
    o nome de pessoa chega mascarado e não forma chave; contato da agenda e CPF mascarado também ficam de fora.
    Vários envios à mesma contraparte
    (racha de conta) não bastam. Devolve as posições na sequência recebida.
    """
    candidatos: list[tuple[datetime, str, int]] = []
    for posicao, (momento, valor, descricao) in enumerate(lancamentos):
        if not _deposito_pequeno_e_redondo(valor) or "PIX" not in normalizar_texto(descricao).split():
            continue
        if _PESSOA.search(descricao):
            continue  # contato da agenda ou CPF mascarado é pessoa, não empresa de pagamento
        chave = chave_da_contraparte(descricao)
        if chave:
            candidatos.append((momento, chave, posicao))
    candidatos.sort()

    rajadas: list[tuple[object, frozenset[str], int]] = []  # (dia, contrapartes, envios)
    for i, (inicio, _, _) in enumerate(candidatos):
        janela = [c for c in candidatos[i:] if c[0] - inicio <= JANELA_DO_DEPOSITO]
        contrapartes = frozenset(c[1] for c in janela)
        if len(janela) >= DEPOSITOS_NA_JANELA and len(contrapartes) >= CONTRAPARTES_NA_JANELA:
            rajadas.append((inicio.date(), contrapartes, len(janela)))

    chaves: set[str] = set()
    if len({dia for dia, _, _ in rajadas}) >= DIAS_COM_DEPOSITOS:
        for _, contrapartes, _ in rajadas:
            chaves.update(contrapartes)
    for _, contrapartes, envios in rajadas:
        if envios >= DEPOSITOS_NA_RAJADA_FORTE and len(contrapartes) >= CONTRAPARTES_NA_RAJADA_FORTE:
            chaves.update(contrapartes)
    return frozenset(posicao for _, chave, posicao in candidatos if chave in chaves)


def e_retorno_de_pix(valor: int, descricao: str) -> bool:
    """Pix recebido que não é devolução nem estorno.

    Candidato a retorno de aposta quando vem de uma contraparte suspeita."""
    texto = normalizar_texto(descricao)
    return valor > 0 and "PIX" in texto.split() and _DEVOLUCAO.search(texto) is None


def e_premio_recebido(valor: int, descricao: str) -> bool:
    """Entrada cuja descrição diz que é prêmio: devolvida pela mesma contraparte que recebeu os envios."""
    return valor > 0 and re.search(r"\bPREMIO\b", normalizar_texto(descricao)) is not None
