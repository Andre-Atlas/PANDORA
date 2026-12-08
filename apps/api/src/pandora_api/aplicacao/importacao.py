"""Classifica e guarda lançamentos lidos de um arquivo ou do Open Finance, sem duplicar (RF01, RF02)."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pandora_api.dominio.apostas import Detector, DetectorDeContrapartes, marcar_aposta, marcar_contrapartes_de_aposta
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    NUNCA_APRENDIDAS,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
    TransacaoLida,
    chave_de_aprendizado,
    mes_local,
)
from pandora_api.portas.ingestao import Classificacao, ClassificadorTransacoes
from pandora_api.portas.repositorios import RepositorioTransacoes

PREFIXO_OPEN_FINANCE = "openfinance:"


@dataclass(frozen=True)
class Resultado:
    novas: int
    repetidas: int = 0
    atualizadas: int = 0
    parecidas_com_arquivo: int = 0
    """Vieram do banco, já estavam num arquivo enviado (mesmo dia e valor) e não entraram de novo."""
    parecidas_com_banco: int = 0
    """Vieram do arquivo, o banco (Open Finance) já tinha trazido (mesmo dia e valor) e não entraram de novo."""


class Importador:
    def __init__(
        self,
        transacoes: RepositorioTransacoes,
        classificador: ClassificadorTransacoes,
        detector: Detector | None = None,
        detector_de_contrapartes: DetectorDeContrapartes | None = None,
        pseudonimo: Callable[[UUID, str], str | None] | None = None,
    ) -> None:
        self._transacoes = transacoes
        self._classificador = classificador
        self._detector = detector
        self._contrapartes = detector_de_contrapartes
        self._pseudonimo = pseudonimo
        """Sem chave no servidor, nada é guardado sobre a contraparte."""

    def de_arquivo(self, usuario_id: UUID, lidas: Sequence[TransacaoLida]) -> Resultado:
        """Arquivo não tem identificador confiável: descarta o que já está no app, contando repetições.

        Dois cafés iguais no mesmo dia são duas transações. Se o mesmo extrato vier de novo, as duas já existem
        e nenhuma entra outra vez. O mesmo vale para o mesmo mês em outro formato (PDF e CSV), para um arquivo
        reenviado depois de a máscara mudar e para o que o banco (Open Finance) já trouxe: o texto muda, mas o
        dia, o valor e o sentido são os mesmos.
        """
        existentes = self._em_volta(usuario_id, lidas)
        ja_importadas = Counter(_chave(t) for t in existentes)
        restantes: list[TransacaoLida] = []
        for lida in lidas:
            chave = _chave(lida)
            if ja_importadas[chave] > 0:
                ja_importadas[chave] -= 1
            else:
                restantes.append(lida)
        sobrou = Counter(_chave(t) for t in existentes) - Counter(_chave(t) for t in lidas)
        livres = [t for t in existentes if _consumir(sobrou, _chave(t))]
        novas, achadas = _sem_as_mesmas(restantes, livres)
        do_banco = sum(1 for t in achadas if _do_banco(t))
        self._guardar_novas(usuario_id, novas, [uuid4() for _ in novas])
        return Resultado(len(novas), repetidas=len(lidas) - len(novas) - do_banco, parecidas_com_banco=do_banco)

    def do_open_finance(self, usuario_id: UUID, lidas: Sequence[TransacaoLida]) -> Resultado:
        """O banco dá um identificador por lançamento: o que mudou é atualizado no lugar."""
        por_id = {_id_estavel(usuario_id, lida): lida for lida in lidas}
        existentes = {t.id: t for t in self._transacoes.por_ids(usuario_id, list(por_id))}
        novas = {i: lida for i, lida in por_id.items() if i not in existentes}
        mudadas = {i: lida for i, lida in por_id.items() if i in existentes and _mudou(existentes[i], lida)}
        # Quem foi marcado só pela regra de base ganha uma segunda chance a cada atualização do banco.
        mudadas |= {
            i: lida for i, lida in por_id.items() if i in existentes and _marcada_pela_regra_de_base(existentes[i])
        }

        # O que um arquivo já trouxe não entra de novo pelo banco: a cópia do arquivo tem a descrição completa.
        de_arquivo = [t for t in self._em_volta(usuario_id, list(novas.values())) if not _do_banco(t)]
        restantes, achadas = _sem_as_mesmas(list(novas.values()), de_arquivo)
        parecidas = len(achadas)
        novas = {i: lida for i, lida in novas.items() if any(lida is r for r in restantes)}
        self._guardar_novas(usuario_id, list(novas.values()), list(novas))
        classificacoes = self._classificador.classificar(list(mudadas.values()))
        for (i, lida), classificacao in zip(mudadas.items(), classificacoes, strict=True):
            nova = _atualizada(existentes[i], lida, classificacao)
            nova = replace(nova, contraparte=self._contraparte(usuario_id, lida) or existentes[i].contraparte)
            if nova.origem_categoria == OrigemCategoria.MODELO:
                nova = self._com_apostas(nova)
            self._transacoes.atualizar(usuario_id, nova)
        # O que já estava salvo ganha só a contraparte, sem ser classificado de novo.
        sem_contraparte = [
            replace(existentes[i], contraparte=pseudonimo)
            for i, lida in por_id.items()
            if i in existentes
            and i not in mudadas
            and existentes[i].contraparte is None
            and (pseudonimo := self._contraparte(usuario_id, lida))
        ]
        self._transacoes.atualizar_em_lote(usuario_id, sem_contraparte)
        return Resultado(len(novas), atualizadas=len(mudadas), parecidas_com_arquivo=parecidas)

    def esquecer_contas(self, usuario_id: UUID, prefixo: str) -> int:
        return self._transacoes.remover_das_contas(usuario_id, prefixo)

    def _guardar_novas(self, usuario_id: UUID, lidas: list[TransacaoLida], ids: list[UUID]) -> None:
        if not lidas:
            return
        classificacoes = self._classificador.classificar(lidas)
        aprendidas = {
            chave_de_aprendizado(t): t
            for t in self._transacoes.corrigidas_pela_pessoa(usuario_id)
            if t.ensina_regra()
        }
        transacoes = [
            _como_a_pessoa_ensinou(
                self._com_apostas(replace(_transacao(i, lida, c), contraparte=self._contraparte(usuario_id, lida))),
                aprendidas,
            )
            for i, lida, c in zip(ids, lidas, classificacoes, strict=True)
        ]
        if self._contrapartes is not None:
            transacoes = marcar_contrapartes_de_aposta(transacoes, self._contrapartes)
        self._transacoes.adicionar(usuario_id, transacoes)

    def _contraparte(self, usuario_id: UUID, lida: TransacaoLida) -> str | None:
        if self._pseudonimo is None or not lida.documento_da_contraparte:
            return None
        return self._pseudonimo(usuario_id, lida.documento_da_contraparte)

    def _com_apostas(self, transacao: Transacao) -> Transacao:
        return transacao if self._detector is None else marcar_aposta(transacao, self._detector)

    def _em_volta(self, usuario_id: UUID, lidas: Sequence[TransacaoLida]) -> list[Transacao]:
        """Os meses dos lançamentos e os vizinhos de um dia: o banco pode datar no dia seguinte, virando o mês."""
        meses = {mes_local(t.data_hora + timedelta(days=d)) for t in lidas for d in (-1, 0, 1)}
        return self._transacoes.dos_meses(usuario_id, sorted(meses)) if meses else []


def _como_a_pessoa_ensinou(
    nova: Transacao, aprendidas: dict[tuple[bool, str, str | None], Transacao]
) -> Transacao:
    """A correção de um lançamento vale para os próximos com a mesma descrição (RF02)."""
    anterior = aprendidas.get(chave_de_aprendizado(nova))
    if anterior is None or nova.categoria in NUNCA_APRENDIDAS:
        return nova
    return nova.corrigida_pela_pessoa(anterior.categoria, anterior.essencial)


def _chave(t: Transacao | TransacaoLida) -> tuple:
    return (t.conta_id, t.data_hora, t.valor_centavos, t.descricao_mascarada)


DIAS_DE_DIFERENCA_DO_BANCO = 1
"""O banco às vezes data o Pix no dia seguinte ao do extrato (fuso ou horário de corte)."""


def _do_banco(t: Transacao) -> bool:
    return t.conta_id.startswith(PREFIXO_OPEN_FINANCE)


def _consumir(contador: Counter, chave: tuple) -> bool:
    if contador[chave] > 0:
        contador[chave] -= 1
        return True
    return False


def _sem_as_mesmas(
    lidas: Sequence[TransacaoLida], existentes: Sequence[Transacao]
) -> tuple[list[TransacaoLida], list[Transacao]]:
    """Separa as lidas que já estão no app com outro texto. Cada existente corresponde a uma lida só, para dois
    cafés iguais continuarem sendo dois."""
    disponiveis = list(existentes)
    novas: list[TransacaoLida] = []
    achadas: list[Transacao] = []
    for lida in lidas:
        igual = next((t for t in disponiveis if _mesmo_lancamento(lida, t)), None)
        if igual is None:
            novas.append(lida)
        else:
            disponiveis.remove(igual)
            achadas.append(igual)
    return novas, achadas


def _mesmo_lancamento(lida: TransacaoLida, t: Transacao) -> bool:
    """Mesmo valor e sentido, no mesmo dia, na mesma conta (cartão não é extrato da conta).

    Entre arquivo e banco o dia pode diferir em um e o texto do banco é outro. Entre dois arquivos o dia é o
    mesmo e o começo do texto também: PDF e CSV mudam só traço e máscara.
    """
    if t.valor_centavos != lida.valor_centavos or _no_cartao(t) != _no_cartao(lida):
        return False
    entre_fontes = _do_banco(t) != _de_banco(lida)
    distancia = abs((_dia_local(t) - _dia_local(lida)).days)
    if entre_fontes:
        return distancia <= DIAS_DE_DIFERENCA_DO_BANCO
    return distancia == 0 and _comeco_do_texto(t.descricao_mascarada) == _comeco_do_texto(lida.descricao_mascarada)


def _no_cartao(t: Transacao | TransacaoLida) -> bool:
    return t.forma_pagamento == FormaPagamento.CARTAO_CREDITO


def _comeco_do_texto(descricao: str) -> tuple[str, ...]:
    """As quatro primeiras palavras, sem acento, número, máscara nem dados de agência e conta."""
    texto = _maiusculas_sem_acento(descricao)
    texto = re.sub(r"AGENCIA.*$|\(\d+\).*$", " ", texto)
    return tuple(re.sub(r"[^A-Z ]+", " ", texto).split()[:4])


def _de_banco(lida: TransacaoLida) -> bool:
    return lida.conta_id.startswith(PREFIXO_OPEN_FINANCE)


def _dia_local(t: Transacao | TransacaoLida) -> date:
    return t.data_hora.astimezone(FUSO_DA_PESSOA).date()


def _id_estavel(usuario_id: UUID, lida: TransacaoLida) -> UUID:
    if not lida.id_externo:
        raise ValueError("lançamento do Open Finance sem identificador")
    return uuid5(NAMESPACE_URL, f"pandora:transacao:{usuario_id}:{lida.id_externo}")


def _mudou(atual: Transacao, lida: TransacaoLida) -> bool:
    return _chave(atual) != _chave(lida) or atual.mcc != lida.mcc or atual.parcela != lida.parcela


FORA_DO_ESSENCIAL = frozenset({Categoria.RENDA, Categoria.TRANSFERENCIA, Categoria.INVESTIMENTO})
"""Quando a regra muda a categoria para uma destas, a marca de essencial do modelo deixa de valer."""

_CATEGORIAS_DE_CONSUMO = frozenset(
    {
        Categoria.MORADIA,
        Categoria.UTILIDADES,
        Categoria.ALIMENTACAO,
        Categoria.SAUDE,
        Categoria.TRANSPORTE,
        Categoria.EDUCACAO,
        Categoria.LAZER,
        Categoria.PET,
        Categoria.COMPRAS_IMPULSO,
        Categoria.INSUMO_MEI,
    }
)
_NAO_E_RENDA = re.compile(r"\b(?:ESTORNO|DEVOLUCAO|REEMBOLSO|FATURA|CARTAO|VALOR ADICIONADO|RESGATE|CASHBACK)\b")


_PREVIDENCIA = re.compile(r"\b(?:PREVIDENCIA|PGBL|VGBL|CONT(?:RIBUICAO)? DEFINIDA|FUNDO DE PENSAO)\b")
"""Contribuição para previdência privada é aplicação. O modelo, sem exemplos dela no treino, a punha em
Água, luz e telefone, como essencial, e ela inflava o Mínimo Existencial."""


def _maiusculas_sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.upper()) if unicodedata.category(c) != "Mn")


def _categoria(lida: TransacaoLida, categoria: Categoria) -> Categoria:
    entrada = lida.valor_centavos > 0
    # Entrada no cartão de crédito é pagamento de fatura ou estorno, nunca renda.
    if lida.forma_pagamento == FormaPagamento.CARTAO_CREDITO and entrada and categoria == Categoria.RENDA:
        return Categoria.TRANSFERENCIA
    if entrada and categoria in _CATEGORIAS_DE_CONSUMO | {Categoria.RENDA}:
        # O treino não tem entrada de dinheiro como transferência: Pix recebido saía como Saúde ou Alimentação,
        # categorias de gasto, e a entrada sumia do Raio-X. Entrada é renda, salvo estorno, fatura e saldo emprestado.
        if _NAO_E_RENDA.search(_maiusculas_sem_acento(lida.descricao_mascarada)):
            return Categoria.TRANSFERENCIA
        return Categoria.RENDA
    if not entrada and _PREVIDENCIA.search(_maiusculas_sem_acento(lida.descricao_mascarada)):
        return Categoria.INVESTIMENTO
    return categoria


_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_RAMOS_PELO_NOME: tuple[tuple[re.Pattern[str], Categoria, bool], ...] = tuple(
    (re.compile(rf"\b(?:{palavras})\b"), categoria, essencial)
    for palavras, categoria, essencial in (
        (r"FARMACIAS?|DROGARIAS?|DROGAS|HOSPITAL|CLINICAS?|LABORATORIO|ODONTO\w*|OTICAS?", Categoria.SAUDE, True),
        (
            r"SUPERMERCADOS?|MERCADOS?|MERCEARIA|ATACAD\w*|HORTIFRUTI|PADARIA|PANIFICADORA|ACOUGUE|SACOLAO",
            Categoria.ALIMENTACAO,
            True,
        ),
        (r"RESTAURANTES?|LANCHONETE|PIZZARIA|HAMBURGUERIA|CAFETERIA|BAR", Categoria.ALIMENTACAO, False),
        (r"PET|PETSHOP|VETERINARI\w*|AGROPET", Categoria.PET, False),
        (r"AUTO POSTO|POSTO|COMBUSTIVEIS|ESTACIONAMENTO", Categoria.TRANSPORTE, False),
        (r"ESCOLA|COLEGIO|FACULDADE|UNIVERSIDADE|CURSOS?|ENSINO", Categoria.EDUCACAO, True),
        (r"CONDOMINIO|IMOBILIARIA|ALUGUEIS|ALUGUEL", Categoria.MORADIA, True),
        (r"SANEAMENTO|ENERGIA|TELECOM|TELEFONICA|INTERNET", Categoria.UTILIDADES, True),
        (r"CINEMAS?|TEATRO|INGRESSOS", Categoria.LAZER, False),
        (r"LOJAS?|MAGAZINE|MODAS?|CALCADOS|VESTUARIO|ELETRONICOS|MOVEIS", Categoria.COMPRAS_IMPULSO, False),
    )
)
"""Primeiro ramo que aparece no nome vence; a ordem põe na frente o que é mais específico."""


def _ramo_da_empresa(lida: TransacaoLida) -> tuple[Categoria, bool] | None:
    """Pix enviado a uma empresa (CNPJ na descrição): o ramo sai do nome dela, sem consulta externa.

    Pix a empresa é compra, não transferência entre pessoas; mas sem uma palavra conhecida no nome não
    dá para dizer o quê, e o lançamento continua transferência.
    """
    if lida.valor_centavos >= 0 or lida.forma_pagamento != FormaPagamento.PIX:
        return None
    # O CNPJ só existe no texto original: a máscara o troca por `***`. O texto é lido em memória e nada sai.
    descricao = _maiusculas_sem_acento(lida.descricao_original or lida.descricao_mascarada)
    achado = _CNPJ.search(descricao)
    if achado is None:
        return None
    # "Transferência enviada pelo Pix - NOME - CNPJ - BANCO": o nome é o trecho logo antes do CNPJ.
    nome = descricao[: achado.start()].rstrip(" -").rsplit(" - ", 1)[-1]
    for padrao, categoria, essencial in _RAMOS_PELO_NOME:
        if padrao.search(nome):
            return categoria, essencial
    return None


_PET = re.compile(r"\b(?:COBASI|PETZ|PETLOVE|PET ?SHOP|PETS?|AGROPET|VETERINARI\w*|VETS?|VETRK|CENTRO VET\w*)\b")
_MCC_DE_PET = frozenset({"0742", "5995"})
"""0742: veterinário; 5995: pet shop."""


def _e_de_pet(lida: TransacaoLida) -> bool:
    return lida.mcc in _MCC_DE_PET or bool(_PET.search(_maiusculas_sem_acento(lida.descricao_mascarada)))


_FALA_EM_DIVIDA = re.compile(r"\b(?:FATURA|EMPRESTIMO|FINANCIAMENTO|PARCELAMENTO|JUROS|IOF|MULTA|ENCARGOS)\b")


def _pode_virar_pet(lida: TransacaoLida, c: Classificacao) -> bool:
    """Consumo, ou um palpite fraco de Dívidas e juros num texto que não fala em dívida: o modelo chutava
    isso em compra grande de ração."""
    if c.categoria in _CATEGORIAS_DE_CONSUMO:
        return True
    return (
        c.categoria == Categoria.DIVIDA_JUROS
        and c.confianca < 0.9
        and not _FALA_EM_DIVIDA.search(_maiusculas_sem_acento(lida.descricao_mascarada))
    )


def _transacao(id_: UUID, lida: TransacaoLida, c: Classificacao) -> Transacao:
    if c.categoria == Categoria.TRANSFERENCIA and (ramo := _ramo_da_empresa(lida)) is not None:
        c = replace(c, categoria=ramo[0], essencial=ramo[1])
    # O modelo não conhece Pet: ração, pet shop e veterinário saíam como contas da casa, essenciais.
    if lida.valor_centavos < 0 and _e_de_pet(lida) and _pode_virar_pet(lida, c):
        c = replace(c, categoria=Categoria.PET, essencial=False)
    return Transacao(
        id=id_,
        conta_id=lida.conta_id,
        data_hora=lida.data_hora,
        valor_centavos=lida.valor_centavos,
        forma_pagamento=lida.forma_pagamento,
        descricao_mascarada=lida.descricao_mascarada,
        mcc=lida.mcc,
        categoria=(categoria := _categoria(lida, c.categoria)),
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=c.confianca,
        versao_modelo=c.versao_modelo,
        essencial=c.essencial and categoria not in FORA_DO_ESSENCIAL,
        parcela=lida.parcela,
    )


def _marcada_pela_regra_de_base(t: Transacao) -> bool:
    return (
        t.origem_categoria == OrigemCategoria.MODELO
        and t.categoria == Categoria.APOSTAS_BETS
        and (t.versao_modelo or "").startswith("regras-")
    )


def _atualizada(atual: Transacao, lida: TransacaoLida, c: Classificacao) -> Transacao:
    nova = _transacao(atual.id, lida, c)
    if atual.origem_categoria == OrigemCategoria.PESSOA:  # a correção da pessoa vence (RF10)
        return replace(
            nova,
            categoria=atual.categoria,
            origem_categoria=OrigemCategoria.PESSOA,
            confianca_categoria=None,
            versao_modelo=atual.versao_modelo,
            essencial=atual.essencial,
        )
    return nova
