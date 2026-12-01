"""A conferência da rescisão e a leitura do extrato do FGTS (RF01, RF08; ficha da Fernanda).

O texto dos documentos é dado não confiável: aqui só se procuram rótulos conhecidos e os valores ao lado
deles. CPF, PIS e nomes não são lidos nem devolvidos. A conta é para demissão sem justa causa e compara
o que dá para calcular a partir do salário e das datas; o resto a pessoa confere com o sindicato.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.erros import RespostaInvalida

TOLERANCIA_CENTAVOS = 100
"""Diferença de até R$ 1,00 é arredondamento."""

MULTA_DO_FGTS = Decimal("0.40")
AVISO_MINIMO, AVISO_POR_ANO, AVISO_MAXIMO = 30, 3, 90
DIAS_QUE_VALEM_UM_MES = 15
MESES_ATE_VOLTAR_AO_SAQUE_RESCISAO = 25
MAXIMO_DE_TEXTO = 60_000
NOVO_PERIODO_DE_FERIAS = "O aviso completa um novo período de férias: confira esta linha com o sindicato."

_CLT = "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm"
_LEI_DO_13 = "https://www.planalto.gov.br/ccivil_03/leis/l4090.htm"
_CONSTITUICAO = "https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm"
_LEI_DO_AVISO = "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12506.htm"
_LEI_DO_FGTS = "https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm"


class CausaDaSaida(StrEnum):
    SEM_JUSTA_CAUSA = "sem_justa_causa"
    JUSTA_CAUSA = "justa_causa"
    PEDIDO_DE_DEMISSAO = "pedido_de_demissao"
    NAO_IDENTIFICADA = "nao_identificada"


class SituacaoDoItem(StrEnum):
    CONFERE = "confere"
    DIFERENTE = "diferente"
    NAO_CONFERIDO = "nao_conferido"


@dataclass(frozen=True)
class TermoLido:
    """O que se achou no termo de rescisão (TRCT). `None` é "não achei"."""

    admissao: date | None = None
    afastamento: date | None = None
    causa: CausaDaSaida = CausaDaSaida.NAO_IDENTIFICADA
    remuneracao_centavos: int | None = None
    aviso_dias: int | None = None
    saldo_salario_centavos: int | None = None
    aviso_centavos: int | None = None
    decimo_centavos: int | None = None
    ferias_centavos: int | None = None
    ferias_com_terco: bool = False
    ferias_vencidas_centavos: int | None = None
    terco_centavos: int | None = None
    bruto_centavos: int | None = None
    descontos_centavos: int | None = None
    liquido_centavos: int | None = None
    multa_centavos: int | None = None


@dataclass(frozen=True)
class FgtsLido:
    """O que se achou no extrato do FGTS."""

    saldo_centavos: int | None = None
    base_da_multa_centavos: int | None = None
    alienado_centavos: int | None = None
    multa_centavos: int | None = None
    saque_aniversario: bool | None = None


@dataclass(frozen=True)
class Informado:
    """O que a pessoa digitou. Vale mais que o que foi lido."""

    salario_centavos: int | None = None
    admissao: date | None = None
    afastamento: date | None = None
    causa: CausaDaSaida | None = None
    saque_aniversario: bool | None = None


@dataclass(frozen=True)
class Item:
    codigo: str
    titulo: str
    situacao: SituacaoDoItem
    no_documento_centavos: int | None
    esperado_centavos: int | None
    explicacao: str
    base_legal: str = ""
    link: str = ""


@dataclass(frozen=True)
class Paragrafo:
    texto: str
    base_legal: str
    link: str


@dataclass(frozen=True)
class Fgts:
    saque_aniversario: bool | None
    saldo_centavos: int | None
    alienado_centavos: int | None
    livre_centavos: int | None
    multa_centavos: int | None
    volta_valeria_em: date | None
    paragrafos: tuple[Paragrafo, ...]


@dataclass(frozen=True)
class Conferencia:
    causa: CausaDaSaida
    salario_centavos: int | None
    admissao: date | None
    afastamento: date | None
    anos_completos: int | None
    aviso_dias: int | None
    contrato_ate: date | None
    """Fim do contrato contando o aviso indenizado."""
    itens: tuple[Item, ...]
    a_menor_centavos: int
    """Soma do que aparece abaixo do esperado."""
    recebe_centavos: int | None
    """Líquido da rescisão mais a multa do FGTS."""
    fgts: Fgts | None
    avisos: tuple[str, ...]
    entradas: tuple[Entrada, ...]


# --- a leitura ---------------------------------------------------------------

_DINHEIRO = re.compile(r"(?<![\d.,/])((?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})(?![\d])(?!\s?%)")
_DATA = re.compile(r"(?<!\d)(\d{2})/(\d{2})/(\d{4})(?!\d)")
# No formulário oficial, cada campo começa pelo número dele ("51 COMISSOES"): é onde o campo anterior acaba.
_PROXIMO_CAMPO = re.compile(r"\s\d{2,3}(?:\.\d)?\s+(?!DIAS?\b|AVOS\b|HORAS?\b)(?=[A-Z])")


def _normalizar(texto: str) -> list[str]:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto[:MAXIMO_DE_TEXTO]) if not unicodedata.combining(c)
    )
    return [" ".join(linha.split()) for linha in sem_acento.upper().splitlines() if linha.strip()]


def _centavos(texto: str) -> int:
    return int(texto.replace(".", "").replace(",", ""))


@dataclass(frozen=True)
class _Achado:
    antes: str
    """O começo do campo: o que vem entre o valor anterior da linha e o rótulo."""
    campo: str
    """Do rótulo até o valor."""
    centavos: int


def _achados(linhas: Sequence[str], rotulo: str) -> list[_Achado]:
    achados = []
    for i, linha in enumerate(linhas):
        for m in re.finditer(rotulo, linha):
            anteriores = [d.end() for d in _DINHEIRO.finditer(linha) if d.end() <= m.start()]
            antes = linha[max(anteriores, default=0) : m.start()]
            resto = linha[m.end() :]
            corte = _PROXIMO_CAMPO.search(resto)
            trecho = resto[: corte.start()] if corte else resto
            valor = _DINHEIRO.search(trecho)
            if valor:
                achados.append(_Achado(antes, linha[m.start() : m.end() + valor.end()], _centavos(valor[1])))
                continue
            # Rótulo numa linha e o valor sozinho na de baixo.
            if not corte and i + 1 < len(linhas):
                abaixo = _DINHEIRO.findall(linhas[i + 1])
                if len(abaixo) == 1 and not re.search(r"[A-Z]{3,}", linhas[i + 1]):
                    achados.append(_Achado(antes, linha[m.start() :], _centavos(abaixo[0])))
    return achados


def _primeiro(linhas: Sequence[str], *rotulos: str) -> int | None:
    for rotulo in rotulos:
        achados = _achados(linhas, rotulo)
        if achados:
            return achados[0].centavos
    return None


def _soma(achados: Iterable[_Achado], fora: str = "") -> int | None:
    valem = [
        a.centavos for a in achados if not (fora and re.search(fora, a.antes)) and not re.search(_DESCONTO, a.antes)
    ]
    return sum(valem) if valem else None


_DESCONTO = r"ADIANT|DESCONT|DEDUC"


def _converter_data(dia: str, mes: str, ano: str) -> date | None:
    try:
        achada = date(int(ano), int(mes), int(dia))
    except ValueError:
        return None
    return achada if 1940 <= achada.year <= 2100 else None


def _data(linhas: Sequence[str], rotulo: str) -> date | None:
    for i, linha in enumerate(linhas):
        m = re.search(rotulo, linha)
        if not m:
            continue
        perto = _DATA.search(linha[m.end() : m.end() + 20])
        if perto:
            return _converter_data(*perto.groups())
        # Em tabela: os rótulos numa linha e as datas na de baixo, na mesma ordem.
        if i + 1 < len(linhas):
            datas = _DATA.findall(linhas[i + 1])
            rotulos = [r.start() for r in re.finditer(r"ADMISSAO|AVISO|AFASTAMENTO|NASCIMENTO", linha)]
            posicao = next((n for n, onde in enumerate(rotulos) if onde >= m.start()), None)
            if posicao is not None and len(datas) == len(rotulos):
                return _converter_data(*datas[posicao])
    return None


def _causa(tudo: str) -> CausaDaSaida:
    if re.search(r"SEM JUSTA CAUSA", tudo):
        return CausaDaSaida.SEM_JUSTA_CAUSA
    if re.search(r"PEDIDO DE DEMISSAO|INICIATIVA DO (?:EMPREGADO|TRABALHADOR)", tudo):
        return CausaDaSaida.PEDIDO_DE_DEMISSAO
    if re.search(r"JUSTA CAUSA", tudo):
        return CausaDaSaida.JUSTA_CAUSA
    return CausaDaSaida.NAO_IDENTIFICADA


def ler_termo(texto: str) -> TermoLido:
    linhas = _normalizar(texto)
    aviso = [
        a
        for a in _achados(linhas, r"\bAVISO[ -]+PREVIO(?:[ -]+INDENIZADO)?")
        # "13º salário (aviso prévio indenizado)" e "férias (aviso prévio)" entram nas contas deles.
        if not re.search(rf"SALARIO|FERIAS|DATA|\b13\s*O?\s*\(|{_DESCONTO}", a.antes)
    ]
    dias = next((int(d[1]) for a in aviso if (d := re.search(r"(?<!\d)(\d{2})\s*DIAS", a.campo))), None)
    decimo = _achados(linhas, r"\b13\s*[O°]?\.?\s*(?:SALARIO|SAL\b)")
    ferias = [
        a
        for a in _achados(linhas, r"\bFERIAS\s*(?:PROPORC\w*|PROP\b\.?|\(\s*AVISO)")
        if not re.search(r"1/3|TERCO|CONSTITUCIONAL", a.antes)
    ]
    termo = TermoLido(
        admissao=_data(linhas, r"ADMISSAO"),
        afastamento=_data(linhas, r"(?<!CODIGO DE )(?<!COD\. )AFASTAMENTO"),
        causa=_causa(" ".join(linhas)),
        remuneracao_centavos=_primeiro(
            linhas,
            r"REMUNERACAO\s*(?:P/|PARA)\s*(?:FINS\s*)?RESCIS\w*",
            r"(?:MAIOR|ULTIMA)\s+REMUNERACAO",
            r"REMUNERACAO(?:\s+MES\s+ANT\w*\.?|\s+BASE)?",
            r"SALARIO\s+BASE|ULTIMO\s+SALARIO",
        ),
        aviso_dias=dias,
        saldo_salario_centavos=_soma(
            _achados(linhas, r"\bSALDO\s+(?:DE\s+)?(?:\d+\s*/?\s*(?:DIAS?\s+)?(?:DE\s+)?)?SALARIOS?\b")
        ),
        aviso_centavos=_soma(aviso),
        decimo_centavos=_soma(decimo),
        ferias_centavos=_soma(ferias),
        ferias_com_terco=any(re.search(r"1/3|TERCO", a.campo) for a in ferias),
        ferias_vencidas_centavos=_soma(_achados(linhas, r"\bFERIAS\s+VENCIDAS")),
        terco_centavos=_soma(
            _achados(
                linhas,
                r"TERCO\s+CONSTITUCIONAL(?:\s+(?:DE\s+|DAS\s+|SOBRE\s+)?(?:AS\s+)?FERIAS)?"
                r"|(?<!\+ )(?<!\+)(?:\bTERCO|\b1/3)\s+(?:DE\s+|DAS\s+|SOBRE\s+)?(?:AS\s+)?FERIAS",
            )
        ),
        bruto_centavos=_primeiro(linhas, r"TOTAL\s+(?:BRUTO|DE\s+VENCIMENTOS|DAS\s+VERBAS)"),
        descontos_centavos=_primeiro(linhas, r"TOTAL\s+(?:DAS\s+|DE\s+)?(?:DEDUCOES|DESCONTOS)"),
        liquido_centavos=_primeiro(
            linhas,
            r"VALOR\s+(?:RESCISORIO\s+)?LIQUIDO|LIQUIDO\s+(?:A\s+RECEBER|RESCISORIO)|TOTAL\s+LIQUIDO",
        ),
        multa_centavos=_primeiro(linhas, r"MULTA\s+(?:RESCISORIA|(?:DE\s+)?40|DO\s+FGTS)"),
    )
    verbas = (
        termo.saldo_salario_centavos,
        termo.aviso_centavos,
        termo.decimo_centavos,
        termo.ferias_centavos,
        termo.liquido_centavos,
        termo.bruto_centavos,
    )
    if all(v is None for v in verbas):
        raise RespostaInvalida(
            "Não reconheci um termo de rescisão neste arquivo. Confira se é o TRCT, ou digite o salário e as datas."
        )
    return termo


def ler_fgts(texto: str) -> FgtsLido:
    linhas = _normalizar(texto)
    tudo = " ".join(linhas)
    escolhida = re.search(r"(?:SISTEMATICA|MODALIDADE|OPCAO)[^:]{0,40}:?\s*SAQUE[ -]*(ANIVERSARIO|RESCISAO)", tudo)
    if escolhida:
        aniversario: bool | None = escolhida[1] == "ANIVERSARIO"
    elif re.search(r"SAQUE[ -]*ANIVERSARIO", tudo):
        aniversario = True
    else:
        aniversario = False if re.search(r"SAQUE[ -]*RESCISAO", tudo) else None
    lido = FgtsLido(
        saldo_centavos=_primeiro(
            linhas,
            r"SALDO\s+(?:ATUAL|TOTAL|DA\s+CONTA)",
            r"\bSALDO\b(?!\s+(?:PARA|P/|BLOQUEADO|ALIENADO|DE\s+SALARIO|ANTERIOR))",
        ),
        base_da_multa_centavos=_primeiro(
            linhas,
            r"(?:BASE|SALDO|VALOR)\s+(?:PARA|P/)\s*(?:FINS\s+)?(?:RESCISORIOS?|(?:O\s+)?CALCULO\s+(?:DA\s+)?MULTA)",
        ),
        alienado_centavos=_primeiro(linhas, r"(?:ALIENAD[OA]|BLOQUEAD[OA]|CESSAO\s+FIDUCIARIA|\bBLOQUEIO)"),
        multa_centavos=_primeiro(linhas, r"MULTA\s+(?:RESCISORIA|(?:DE\s+)?40|DO\s+FGTS)"),
        saque_aniversario=aniversario,
    )
    if lido.saldo_centavos is None and lido.base_da_multa_centavos is None and lido.multa_centavos is None:
        raise RespostaInvalida("Não reconheci um extrato do FGTS neste arquivo. Baixe o extrato no app FGTS.")
    return lido


# --- as contas ---------------------------------------------------------------


def _somar_meses(dia: date, meses: int) -> date:
    total = dia.year * 12 + dia.month - 1 + meses
    ano, mes = divmod(total, 12)
    return date(ano, mes + 1, min(dia.day, calendar.monthrange(ano, mes + 1)[1]))


def anos_completos(admissao: date, afastamento: date) -> int:
    return afastamento.year - admissao.year - ((afastamento.month, afastamento.day) < (admissao.month, admissao.day))


def dias_de_aviso(anos: int) -> int:
    return min(AVISO_MAXIMO, AVISO_MINIMO + AVISO_POR_ANO * anos)


def avos_do_decimo(admissao: date, afastamento: date, ate: date) -> int:
    """Meses com 15 dias ou mais, do começo do ano do afastamento até o fim do contrato."""
    inicio = max(admissao, date(afastamento.year, 1, 1))
    avos, mes = 0, date(inicio.year, inicio.month, 1)
    while mes <= ate:
        ultimo = _somar_meses(mes, 1) - timedelta(days=1)
        avos += (min(ultimo, ate) - max(mes, inicio)).days + 1 >= DIAS_QUE_VALEM_UM_MES
        mes = _somar_meses(mes, 1)
    return avos


def avos_de_ferias(admissao: date, afastamento: date, ate: date) -> int:
    """Meses (ou fração de 15 dias ou mais) desde o último aniversário do contrato antes do afastamento."""
    aniversario = _somar_meses(admissao, 12 * anos_completos(admissao, afastamento))
    avos = 0
    for k in range(24):
        inicio = _somar_meses(aniversario, k)
        if inicio > ate:
            break
        fim = _somar_meses(aniversario, k + 1) - timedelta(days=1)
        avos += (min(fim, ate) - inicio).days + 1 >= DIAS_QUE_VALEM_UM_MES
    return avos


def _fracao(salario: int, parte: int, todo: int) -> int:
    return arredondar_centavos(Decimal(salario) * parte / todo)


def _dia(data: date) -> str:
    return data.strftime("%d/%m/%Y")


def _comparar(
    codigo: str,
    titulo: str,
    documento: int | None,
    esperado: int | None,
    explicacao: str,
    base: str = "",
    link: str = "",
    sem_conta: str = "",
) -> Item:
    if esperado is None:
        situacao = SituacaoDoItem.NAO_CONFERIDO
        explicacao = f"{explicacao} {sem_conta}".strip()
    elif documento is None:
        situacao = SituacaoDoItem.NAO_CONFERIDO
        explicacao = f"{explicacao} Não achei esta linha no documento.".strip()
    elif abs(documento - esperado) <= TOLERANCIA_CENTAVOS:
        situacao = SituacaoDoItem.CONFERE
    else:
        situacao = SituacaoDoItem.DIFERENTE
        lado = "a menos" if documento < esperado else "a mais"
        explicacao = (
            f"{explicacao} O documento traz {reais(abs(esperado - documento))} {lado}: peça a memória de cálculo "
            "antes de dar quitação."
        )
    return Item(codigo, titulo, situacao, documento, esperado, explicacao, base, link)


def conferir(termo: TermoLido | None, fgts: FgtsLido | None, informado: Informado, hoje: date) -> Conferencia:
    lido = termo or TermoLido()
    salario = informado.salario_centavos or lido.remuneracao_centavos
    admissao = informado.admissao or lido.admissao
    afastamento = informado.afastamento or lido.afastamento
    causa = informado.causa or lido.causa
    if salario is not None and salario <= 0:
        raise RespostaInvalida("O salário precisa ser maior que zero.")
    if admissao and afastamento and afastamento < admissao:
        raise RespostaInvalida("A data da saída vem antes da data de entrada. Confira as duas.")
    if termo is None and fgts is None and not (salario and admissao and afastamento):
        raise RespostaInvalida("Envie o termo de rescisão ou o extrato do FGTS, ou digite o salário e as datas.")

    avisos: list[str] = []
    com_direito = causa in (CausaDaSaida.SEM_JUSTA_CAUSA, CausaDaSaida.NAO_IDENTIFICADA)
    if causa is CausaDaSaida.NAO_IDENTIFICADA:
        avisos.append("Não achei o motivo da saída no documento. A conta supõe demissão sem justa causa.")
    elif not com_direito:
        avisos.append(
            "Esta conferência vale para demissão sem justa causa. Para outro motivo, os direitos mudam: "
            "leve o termo ao sindicato ou à Defensoria."
        )
    datas = admissao is not None and afastamento is not None
    anos = anos_completos(admissao, afastamento) if datas else None
    dias = dias_de_aviso(anos) if anos is not None else None
    indenizado = termo is None or lido.aviso_centavos is not None
    ate = None
    if datas and dias is not None:
        ate = afastamento + timedelta(days=dias) if indenizado and com_direito else afastamento

    falta = "Para calcular, informe o salário e as datas de entrada e de saída." if com_direito else ""
    itens: list[Item] = []
    if termo is not None or (salario and datas):
        itens += _verbas(lido, salario, admissao, afastamento, anos, dias, ate, com_direito, indenizado, falta)
    multa = _multa(lido, fgts, com_direito)
    if multa is not None:
        itens.append(multa)
    if ate is not None and termo is not None:
        avisos.append(
            "O pagamento deve sair em até 10 dias do fim do contrato; com atraso, há multa de um salário "
            "(CLT, art. 477, §§ 6º e 8º)."
        )
    if termo is not None and lido.descontos_centavos:
        avisos.append("O app não confere cada desconto (INSS, imposto de renda, adiantamentos). Peça o detalhamento.")

    valor_da_multa = lido.multa_centavos or (fgts.multa_centavos if fgts else None)
    if valor_da_multa is None and multa is not None:
        valor_da_multa = multa.esperado_centavos
    recebe = None
    if lido.liquido_centavos is not None:
        recebe = lido.liquido_centavos + (valor_da_multa or 0)

    a_menor = sum(
        i.esperado_centavos - i.no_documento_centavos
        for i in itens
        if i.situacao is SituacaoDoItem.DIFERENTE and i.esperado_centavos > i.no_documento_centavos
    )
    entradas = [Entrada("Termo de rescisão", "lido" if termo else "não enviado")]
    entradas.append(Entrada("Extrato do FGTS", "lido" if fgts else "não enviado"))
    if salario:
        origem = "digitado" if informado.salario_centavos else "do documento"
        entradas.append(Entrada("Salário usado", f"{reais(salario)} ({origem})"))
    if admissao:
        entradas.append(Entrada("Entrada na empresa", _dia(admissao)))
    if afastamento:
        entradas.append(Entrada("Saída", _dia(afastamento)))
    if dias is not None:
        entradas.append(Entrada("Aviso prévio", f"{dias} dias"))
    return Conferencia(
        causa=causa,
        salario_centavos=salario,
        admissao=admissao,
        afastamento=afastamento,
        anos_completos=anos,
        aviso_dias=dias,
        contrato_ate=ate,
        itens=tuple(itens),
        a_menor_centavos=a_menor,
        recebe_centavos=recebe,
        fgts=_explicar_fgts(fgts, informado.saque_aniversario, valor_da_multa, com_direito, hoje),
        avisos=tuple(avisos),
        entradas=tuple(entradas),
    )


def _verbas(
    lido: TermoLido,
    salario: int | None,
    admissao: date | None,
    afastamento: date | None,
    anos: int | None,
    dias: int | None,
    ate: date | None,
    com_direito: bool,
    indenizado: bool,
    falta: str,
) -> list[Item]:
    pode = com_direito and salario is not None and ate is not None
    itens = []

    esperado = None
    trabalhados = None
    if afastamento is not None:
        fim_do_mes = afastamento.day == calendar.monthrange(afastamento.year, afastamento.month)[1]
        trabalhados = 30 if fim_do_mes else min(30, afastamento.day)
    if com_direito and salario is not None and trabalhados is not None:
        esperado = _fracao(salario, trabalhados, 30)
    itens.append(
        _comparar(
            "saldo_salario",
            "Dias trabalhados no último mês",
            lido.saldo_salario_centavos,
            esperado,
            "O salário dos dias que você trabalhou no mês da saída"
            + (f": {trabalhados} de 30." if trabalhados else "."),
            "CLT, art. 457",
            _CLT,
            falta,
        )
    )

    if indenizado:
        esperado = _fracao(salario, dias, 30) if pode else None
        explicacao = "Aviso prévio pago em dinheiro: 30 dias, mais 3 por ano completo na empresa, até 90."
        if dias is not None:
            explicacao += f" Com {anos} {'ano' if anos == 1 else 'anos'}, são {dias} dias."
        if lido.aviso_dias is not None and dias is not None and lido.aviso_dias != dias:
            explicacao += f" O documento fala em {lido.aviso_dias} dias."
        itens.append(
            _comparar(
                "aviso_previo",
                f"Aviso prévio de {dias} dias" if dias else "Aviso prévio",
                lido.aviso_centavos,
                esperado,
                explicacao,
                "Lei 12.506/2011, art. 1º e parágrafo único",
                _LEI_DO_AVISO,
                falta,
            )
        )
    else:
        itens.append(
            Item(
                "aviso_previo",
                "Aviso prévio",
                SituacaoDoItem.NAO_CONFERIDO,
                None,
                None,
                "O termo não traz aviso prévio em dinheiro. Se você trabalhou o aviso, ele já está no salário; se não "
                "trabalhou nem recebeu, peça explicação.",
                "CLT, art. 487, § 1º",
                _CLT,
            )
        )

    conta_ate = ""
    if ate is not None and ate != afastamento:
        conta_ate = f" O aviso pago em dinheiro conta como tempo de casa, até {_dia(ate)} (CLT, art. 487, § 1º)."

    avos = avos_do_decimo(admissao, afastamento, ate) if pode else None
    itens.append(
        _comparar(
            "decimo_terceiro",
            f"13º salário proporcional ({avos}/12)" if avos is not None else "13º salário proporcional",
            lido.decimo_centavos,
            _fracao(salario, avos, 12) if avos is not None else None,
            "1/12 do salário para cada mês do ano com 15 dias ou mais de trabalho." + conta_ate,
            "Lei 4.090/1962, art. 1º, §§ 1º e 2º, e art. 3º",
            _LEI_DO_13,
            falta,
        )
    )

    avos = avos_de_ferias(admissao, afastamento, ate) if pode else None
    novo_periodo = avos is not None and avos > 12
    com_terco = lido.ferias_com_terco
    esperado = None
    if avos is not None and not novo_periodo:
        esperado = _fracao(salario, avos, 12)
        if com_terco:
            esperado = _fracao(salario * 4, avos, 36)
    itens.append(
        _comparar(
            "ferias_proporcionais",
            ("Férias proporcionais" + (" com 1/3" if com_terco else ""))
            + (f" ({avos}/12)" if avos is not None and not novo_periodo else ""),
            lido.ferias_centavos,
            esperado,
            "1/12 do salário por mês, ou fração de 15 dias ou mais, desde o último aniversário na empresa." + conta_ate,
            "CLT, art. 146, parágrafo único" if anos is None or anos >= 1 else "CLT, art. 147",
            _CLT,
            NOVO_PERIODO_DE_FERIAS if novo_periodo else falta,
        )
    )
    if lido.ferias_vencidas_centavos is not None:
        itens.append(
            Item(
                "ferias_vencidas",
                "Férias vencidas",
                SituacaoDoItem.NAO_CONFERIDO,
                lido.ferias_vencidas_centavos,
                None,
                "São férias de um período completo que você ainda não tirou. Depende do que você já usou: confira "
                "com o seu controle ou com o RH.",
                "CLT, art. 146",
                _CLT,
            )
        )

    if not com_terco:
        base_do_terco = None
        if lido.ferias_centavos is not None or lido.ferias_vencidas_centavos is not None:
            base_do_terco = (lido.ferias_centavos or 0) + (lido.ferias_vencidas_centavos or 0)
        elif esperado is not None:
            base_do_terco = esperado
        itens.append(
            _comparar(
                "terco_de_ferias",
                "Um terço a mais sobre as férias",
                lido.terco_centavos,
                _fracao(base_do_terco, 1, 3) if com_direito and base_do_terco is not None else None,
                "Toda férias paga tem um terço a mais, também na saída.",
                "Constituição Federal, art. 7º, XVII",
                _CONSTITUICAO,
                falta,
            )
        )

    if lido.liquido_centavos is not None:
        fecha = None
        if lido.bruto_centavos is not None and lido.descontos_centavos is not None:
            fecha = lido.bruto_centavos - lido.descontos_centavos
        explicacao = "O que entra na sua conta pela rescisão"
        if fecha is not None:
            bruto, descontos = reais(lido.bruto_centavos), reais(lido.descontos_centavos)
            explicacao += f": {bruto} de verbas menos {descontos} de descontos."
        else:
            explicacao += "."
        itens.append(
            _comparar(
                "liquido",
                "Valor líquido",
                lido.liquido_centavos,
                fecha,
                explicacao,
                sem_conta="Não achei o total das verbas e dos descontos para fechar a conta.",
            )
        )
    return itens


def _multa(lido: TermoLido, fgts: FgtsLido | None, com_direito: bool) -> Item | None:
    documento = lido.multa_centavos
    if documento is None and fgts is not None:
        documento = fgts.multa_centavos
    base = fgts.base_da_multa_centavos if fgts else None
    if documento is None and base is None:
        return None
    esperado = arredondar_centavos(base * MULTA_DO_FGTS) if com_direito and base is not None else None
    explicacao = "40% de tudo o que a empresa depositou no seu FGTS durante o contrato, com a correção."
    if base is not None:
        explicacao += f" O extrato mostra {reais(base)} como base."
    return _comparar(
        "multa_fgts",
        "Multa de 40% do FGTS",
        documento,
        esperado,
        explicacao,
        "Lei 8.036/1990, art. 18, § 1º",
        _LEI_DO_FGTS,
        "O saldo de hoje não serve de base, porque saques antigos não diminuem a multa: procure no extrato o "
        "valor para fins rescisórios."
        if com_direito
        else "",
    )


def _explicar_fgts(
    fgts: FgtsLido | None, informado: bool | None, multa: int | None, com_direito: bool, hoje: date
) -> Fgts | None:
    aniversario = informado if informado is not None else (fgts.saque_aniversario if fgts else None)
    if fgts is None and aniversario is None:
        return None
    saldo = fgts.saldo_centavos if fgts else None
    alienado = fgts.alienado_centavos if fgts else None
    livre = max(0, saldo - alienado) if saldo is not None and alienado is not None else None
    volta = None
    paragrafos: list[Paragrafo] = []

    def diz(texto: str, base: str) -> None:
        paragrafos.append(Paragrafo(texto, base, _LEI_DO_FGTS))

    if aniversario is None:
        diz(
            "Não achei no extrato qual é a sua forma de saque. Confira no app FGTS: no saque-rescisão a demissão sem "
            "justa causa libera o saldo; no saque-aniversário, só a multa.",
            "Lei 8.036/1990, art. 20-A",
        )
    elif not aniversario:
        if com_direito:
            diz(
                "Você está no saque-rescisão: a demissão sem justa causa libera o saldo da conta e a multa.",
                "Lei 8.036/1990, art. 20, I, e art. 18, § 1º",
            )
    else:
        if com_direito:
            diz(
                "Você está no saque-aniversário. Nesta demissão sai a multa de 40%"
                + (f" ({reais(multa)})" if multa else "")
                + ", mas o saldo da conta não: ele continua no FGTS, no seu nome.",
                "Lei 8.036/1990, art. 20-A, § 2º, II, e art. 20-D, § 7º",
            )
        if alienado:
            diz(
                f"{reais(alienado)} do seu saldo estão comprometidos com a antecipação do saque-aniversário no banco: "
                "esse valor fica reservado para pagar quem antecipou."
                + (f" Os outros {reais(livre)} não estão comprometidos, mas seguem na conta." if livre else ""),
                "Lei 8.036/1990, art. 20-D, §§ 3º a 5º",
            )
        volta = _somar_meses(date(hoje.year, hoje.month, 1), MESES_ATE_VOLTAR_AO_SAQUE_RESCISAO)
        diz(
            "Dá para pedir a volta ao saque-rescisão no app FGTS. Ela só vale no primeiro dia do 25º mês depois do "
            f"pedido: pedindo neste mês, a partir de {_dia(volta)}, e só sem antecipação ativa. Não libera o saldo "
            "desta demissão, porque vale a forma de saque do dia em que ela aconteceu.",
            "Lei 8.036/1990, art. 20-C, § 1º, I, e § 2º",
        )
        diz(
            "O saldo ainda pode sair em outras situações da lei, como aposentadoria, três anos seguidos fora do "
            "regime do FGTS ou uso no financiamento da casa própria (parte das prestações ou amortização, com "
            "condições). Se você tem um financiamento, pergunte ao banco o que vale para o seu contrato.",
            "Lei 8.036/1990, art. 20, III, V, VI e VIII",
        )
    return Fgts(aniversario, saldo, alienado, livre, multa, volta, tuple(paragrafos))
