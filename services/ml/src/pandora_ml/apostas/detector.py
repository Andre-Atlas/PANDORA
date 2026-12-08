from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any

from rapidfuzz import fuzz, process

from pandora_ml.apostas.operadoras import (
    carregar_apelidos_e_intermediadores,
    carregar_operadoras,
    normalizar_cnpj,
    normalizar_dominio,
    verificar_operadora_autorizada,
)


def normalizar_texto(texto):
    """Padroniza texto para facilitar comparações."""
    texto = str(texto or "").upper()

    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        caractere for caractere in texto
        if not unicodedata.combining(caractere)
    )

    texto = re.sub(r"[^A-Z0-9]", " ", texto)
    texto = re.sub(r"\s+", " ", texto)

    return texto.strip()


# Marcas que também são palavras do dia a dia: sozinhas, acusariam compras comuns de serem apostas.
_PALAVRAS_COMUNS = frozenset({
    "BIG", "BLAZE", "BRAVO", "ENERGIA", "FREE", "HILGARDO", "JOGA LIMPO", "JOGAO", "JOGO ONLINE", "JOGOS",
    "LANCE DE SORTE", "MERIDIAN", "PITACO", "PLAY", "REALS", "RECEBA", "SORTE ONLINE", "STAKE", "SUPER",
    "TRADICIONAL", "VERA", "VERT",
    # Marcas da lista que a vida real usa sem nada a ver com aposta ("Bingo da igreja", "Pinnacle Academia").
    "APOSTAR", "APOSTOU", "BINGO", "FANBIT", "HILLSIDE", "JOGO DE OURO", "KING PANDA", "LOTTU", "MATCHBOOK",
    "PAGOL", "PINNACLE", "PIX NA HORA", "RIVALO", "TROPINO", "VIVARO",
})
_INDICIO_NO_TEXTO = re.compile(r"\b(?:\w*BET|BETS?|APOSTAS?|CASSINO|CASINO)\b")
# Nome que termina em BET, BETS ou BETPLUS (PAGBET, ARENABETS, REDBETPLUS) ou é BET mais uma letra (BETX):
# padrão de marca de casa de aposta mesmo quando a casa não está na lista da SPA/MF.
# "BET" mais uma letra só vale com consoante (BETX, BETZ): BETA, BETO e BETE são palavra e nome de gente.
_TOKEN_COM_BET = re.compile(r"^(?:[A-Z0-9]+BET(?:S|PLUS)?|BET[BCDFGJKLMNPQRTVWXYZ])$")
_NOMES_PROPRIOS_COM_BET = frozenset({
    "BETO", "BETH", "BETE", "ELIZABET", "ELISABET", "ELIBET", "ALFABET", "ALPHABET", "SORBET", "SHERBET",
})
# Endereço de site (".COM") com palavra de jogo no nome: casa que não está na lista oficial.
_SITE_DE_JOGO = re.compile(
    r"\b\w*(?:SORTE|CRASH|SLOT|ROLETA|TIGRINHO|JOGAMAIS|GANHAFACIL|FORTUNE|LUCKY|JACKPOT|777)\w*\s+COM(?:\s+BR)?\b"
)
_CURTA = 4
_MINIMO_PARA_APROXIMAR = 8
"""Em nomes menores, uma letra de diferença já é outra palavra (7GAMES ≈ GAMES)."""
# Casas lotéricas usam o mesmo MCC, mas recebem contas e jogos da Caixa, não aposta de quota fixa.
_CASA_LOTERICA = re.compile(r"\bLOTERIC[AO]S?\b")


MCC_DE_APOSTA = frozenset({"7995", "7801", "7802"})
"""ISO 18245: 7995 apostas e jogos de azar, 7801 cassino on-line licenciado, 7802 corrida de cavalos e cães."""


def indicio_de_aposta_no_texto(descricao_normalizada: str) -> bool:
    """A descrição traz BET, APOSTA ou CASSINO como palavra (e não um nome próprio ou palavra que termina em BET)."""
    return any(
        achado.group(0) not in _NOMES_PROPRIOS_COM_BET
        for achado in _INDICIO_NO_TEXTO.finditer(descricao_normalizada)
    )


@lru_cache(maxsize=2048)
def _regex_termo(termo_normalizado: str) -> re.Pattern[str]:
    return re.compile(rf"\b{re.escape(termo_normalizado)}\b")


_PREFIXO_MINIMO = 10
"""Caracteres do trecho final que precisam casar: abaixo disso, qualquer palavra comum viraria operadora."""
_PALAVRAS_DO_FIM = 4


def _trechos_do_fim(descricao_normalizada: str) -> list[str]:
    """Os últimos 2 a 4 termos da descrição, com pelo menos `_PREFIXO_MINIMO` caracteres."""
    palavras = descricao_normalizada.split()
    trechos = [" ".join(palavras[-k:]) for k in range(2, min(_PALAVRAS_DO_FIM, len(palavras)) + 1)]
    return [t for t in trechos if len(t) >= _PREFIXO_MINIMO]


def _nome_cortado_pelo_banco(
    descricao_normalizada: str, operadoras: list[Any], apelidos: dict[str, str] | None
) -> dict[str, Any] | None:
    """Extratos cortam o campo de detalhes num tamanho fixo: `KAIZEN GAMING` chega como `KAIZEN GAMI`
    e `ANA GAMING BRASIL S.A.`, como `ANA GAMING`. O nome fica no fim da descrição e é o começo de um nome
    conhecido (razão social, marca ou apelido).

    Vale só com 2 termos ou mais e 10 caracteres ou mais, e nunca para marca curta ou palavra comum.
    """
    trechos = _trechos_do_fim(descricao_normalizada)
    if not trechos:
        return None

    def comeca_com_algum(nome_normalizado: str) -> bool:
        return not marca_ambigua(nome_normalizado) and any(
            nome_normalizado != t and nome_normalizado.startswith(t) for t in trechos
        )

    for operadora in operadoras:
        if isinstance(operadora, str):
            nomes = [operadora]
        else:
            nomes = [operadora.get("nome", ""), operadora.get("marca", ""), *operadora.get("marcas", [])]
        for nome in nomes:
            nome_normalizado = normalizar_texto(nome)
            if nome_normalizado and comeca_com_algum(nome_normalizado):
                return {
                    "tipo": "operadora",
                    "valor": nome,
                    "pontuacao": 85,
                    "motivo": "Nome de operadora cortado pelo banco no extrato (começo do nome confere).",
                }
    for apelido, canonica in (apelidos or {}).items():
        apelido_normalizado = normalizar_texto(apelido)
        if apelido_normalizado and comeca_com_algum(apelido_normalizado):
            return {
                "tipo": "apelido",
                "valor": apelido,
                "operadora": canonica,
                "pontuacao": 85,
                "motivo": f"Apelido de operadora cortado pelo banco no extrato ({canonica}).",
            }
    return None


def marca_ambigua(nome_normalizado: str) -> bool:
    """Curta demais (BZ, ICE, AI) ou palavra comum (SUPER, PLAY): precisa de outro indício."""
    if "BET" in nome_normalizado:
        return False
    return len(nome_normalizado.replace(" ", "")) <= _CURTA or nome_normalizado in _PALAVRAS_COMUNS


def detectar_aposta(
    mcc: str | int | None,
    descricao: str | None,
    operadoras: list[Any] | None = None,
    cnpj: str | None = None,
    dominio: str | None = None,
    apelidos: dict[str, str] | None = None,
    intermediadores: list[Any] | None = None,
) -> dict[str, Any]:
    """
    Identifica possíveis transações de apostas.

    Evidências:
    - MCC 7995
    - CNPJ de operadora cadastrada
    - Nome empresarial ou marca de operadora
    - Apelido conhecido de casa de aposta
    - Intermediador de pagamento conhecido por processar apostas
    - Correspondência aproximada com operadora
    """

    if operadoras is None:
        operadoras = carregar_operadoras()

    if apelidos is None or intermediadores is None:
        tabela = carregar_apelidos_e_intermediadores()
        if apelidos is None:
            apelidos = tabela["apelidos"]
        if intermediadores is None:
            intermediadores = tabela["intermediadores"]

    descricao_normalizada = normalizar_texto(descricao)
    mcc = str(mcc or "").strip()

    evidencias = []

    # Regra 1: MCC associado a apostas
    if mcc in MCC_DE_APOSTA and not _CASA_LOTERICA.search(descricao_normalizada):
        evidencias.append({
            "tipo": "mcc",
            "valor": mcc,
            "motivo": "MCC associado a apostas e jogos de azar."
        })

    # Endereço .bet.br na descrição: o domínio é reservado a casas de aposta.
    if re.search(r"\bBET BR\b", descricao_normalizada):
        evidencias.append({
            "tipo": "dominio_na_descricao",
            "valor": ".bet.br",
            "pontuacao": 100,
            "motivo": "Endereço .bet.br na descrição."
        })

    # Nome de casa de aposta por padrão (PAGBET*X, BETX, REDBETPLUS) e site de jogo fora da lista oficial.
    palavra_com_bet = next(
        (
            palavra
            for palavra in descricao_normalizada.split()
            if _TOKEN_COM_BET.match(palavra) and palavra not in _NOMES_PROPRIOS_COM_BET
        ),
        None,
    )
    if palavra_com_bet:
        evidencias.append({
            "tipo": "padrao_de_nome",
            "valor": palavra_com_bet,
            "pontuacao": 90,
            "motivo": "Nome no formato de casa de aposta (termina em BET)."
        })
    elif _SITE_DE_JOGO.search(descricao_normalizada):
        evidencias.append({
            "tipo": "padrao_de_nome",
            "valor": _SITE_DE_JOGO.search(descricao_normalizada).group(0),
            "pontuacao": 80,
            "motivo": "Endereço de site com palavra de jogo no nome."
        })

    # Regra 2: Identificação por CNPJ
    cnpj_normalizado = normalizar_cnpj(cnpj) if cnpj else None

    if cnpj_normalizado:
        for operadora in operadoras:
            if not isinstance(operadora, dict):
                continue

            cnpj_operadora = normalizar_cnpj(
                operadora.get("cnpj", "")
            )

            if cnpj_normalizado == cnpj_operadora:
                evidencias.append({
                    "tipo": "cnpj",
                    "valor": cnpj_normalizado,
                    "pontuacao": 100,
                    "motivo": "CNPJ correspondente a uma operadora cadastrada."
                })
                break

    # Regra 3: Identificação por nome ou marca
    com_indicio = mcc in MCC_DE_APOSTA or indicio_de_aposta_no_texto(descricao_normalizada)

    for operadora in operadoras:

        # Compatibilidade com listas de strings usadas nos testes
        if isinstance(operadora, str):
            nomes = [operadora]
        else:
            nomes = [
                operadora.get("nome", ""),
                operadora.get("marca", "")
            ]

            nomes.extend(operadora.get("marcas", []))

        for nome in nomes:
            nome_normalizado = normalizar_texto(nome)

            if not nome_normalizado or not descricao_normalizada:
                continue

            if marca_ambigua(nome_normalizado) and not com_indicio:
                continue

            # Correspondência exata
            if re.search(
                rf"\b{re.escape(nome_normalizado)}\b",
                descricao_normalizada
            ):
                evidencias.append({
                    "tipo": "operadora",
                    "valor": nome,
                    "pontuacao": 100,
                    "motivo": "Nome de operadora encontrado na descrição."
                })
                break

            # Correspondência aproximada (nomes curtos e palavras comuns só valem exatos)
            if len(nome_normalizado) < _MINIMO_PARA_APROXIMAR or marca_ambigua(nome_normalizado):
                continue

            palavras_descricao = descricao_normalizada.split()
            palavras_marca = nome_normalizado.split()

            tamanho = len(palavras_marca)

            trechos = [
                " ".join(
                    palavras_descricao[i:i + tamanho]
                )
                for i in range(
                    len(palavras_descricao) - tamanho + 1
                )
            ]

            resultado = process.extractOne(
                nome_normalizado,
                trechos,
                scorer=fuzz.ratio,
                score_cutoff=90
            )

            if resultado:
                _, pontuacao, _ = resultado

                evidencias.append({
                    "tipo": "operadora",
                    "valor": nome,
                    "pontuacao": pontuacao,
                    "motivo": "Possível correspondência aproximada com operadora."
                })
                break

    # Regra 4: Apelidos conhecidos de casas de aposta e intermediadores de pagamento
    if descricao_normalizada and apelidos:
        for apelido, operadora_canonica in apelidos.items():
            apelido_normalizado = normalizar_texto(apelido)
            if not apelido_normalizado:
                continue
            if marca_ambigua(apelido_normalizado) and not com_indicio:
                continue
            if _regex_termo(apelido_normalizado).search(descricao_normalizada):
                evidencias.append({
                    "tipo": "apelido",
                    "valor": apelido,
                    "operadora": operadora_canonica,
                    "pontuacao": 100,
                    "motivo": f"Apelido conhecido de operadora de apostas ({operadora_canonica}).",
                })
                break

    # Regra 4b: nome cortado pelo banco, só quando nada acima identificou a operadora
    if descricao_normalizada and not any(e["tipo"] in ("operadora", "apelido") for e in evidencias):
        cortado = _nome_cortado_pelo_banco(descricao_normalizada, operadoras, apelidos)
        if cortado:
            evidencias.append(cortado)

    # Intermediador sozinho não prova nada: ASTROPAY e afins também recebem Pix de loja e de gente comum.
    # Só conta junto de outro indício (MCC 7995 ou BET/APOSTA/CASSINO no texto); o Pix fracionado de
    # madrugada à mesma contraparte é pego à parte, em `contrapartes.py`.
    if descricao_normalizada and intermediadores and com_indicio:
        for item in intermediadores:
            termos = (
                [item]
                if isinstance(item, str)
                else [item.get("nome") or "", *(item.get("aliases") or [])]
            )
            encontrado = False
            for termo in termos:
                termo_normalizado = normalizar_texto(termo)
                if not termo_normalizado:
                    continue
                if _regex_termo(termo_normalizado).search(descricao_normalizada):
                    evidencias.append({
                        "tipo": "intermediador",
                        "valor": termo,
                        "pontuacao": 85,
                        "motivo": "Intermediador de pagamento conhecido por processar apostas.",
                    })
                    encontrado = True
                    break
            if encontrado:
                break

    # Regra 5: Identificação por domínio
    dominio_normalizado = normalizar_dominio(dominio) if dominio else None

    if dominio_normalizado:
        for operadora in operadoras:
            if not isinstance(operadora, dict):
                continue

            dominios = operadora.get("dominios", [])

            for dominio_operadora in dominios:
                dominio_cadastrado = normalizar_dominio(dominio_operadora)

                if dominio_normalizado == dominio_cadastrado:
                    evidencias.append({
                        "tipo": "dominio",
                        "valor": dominio_normalizado,
                        "pontuacao": 100,
                        "motivo": "Domínio correspondente a uma operadora cadastrada."
                    })
                    break
            else:
                continue

            break

    # Verifica se a operadora consta na base oficial
    operadoras_cadastradas = [
        operadora
        for operadora in operadoras
        if isinstance(operadora, dict)
    ]

    nome_identificado = next(
        (
            evidencia["valor"]
            for evidencia in evidencias
            if evidencia["tipo"] == "operadora"
        ),
        None
    ) or next(
        (
            evidencia["operadora"]
            for evidencia in evidencias
            if evidencia["tipo"] == "apelido"
        ),
        None
    )

    autorizacao = verificar_operadora_autorizada(
        nome=nome_identificado,
        cnpj=cnpj,
        dominio=dominio,
        operadoras=operadoras_cadastradas
    )

    return {
        "is_bet": bool(evidencias),
        "evidencias": evidencias,
        "autorizacao": autorizacao
    }
