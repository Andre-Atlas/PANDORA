"""Dublês usados em mais de um teste. O código da aplicação nunca importa daqui."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pandora_api.dominio.divida import Serie
from pandora_api.dominio.erros import ConsultaIndisponivel, OpenFinanceIndisponivel
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, Transacao, TransacaoLida
from pandora_api.portas.ingestao import Classificacao, LeituraExtrato
from pandora_api.portas.open_finance import DividaNoBanco, ItemNoAgregador, LeituraDividas, SituacaoNoBanco

ESSENCIAIS = frozenset(
    {Categoria.MORADIA, Categoria.UTILIDADES, Categoria.ALIMENTACAO, Categoria.SAUDE, Categoria.EDUCACAO}
)
POR_MCC = {"5411": Categoria.ALIMENTACAO, "6513": Categoria.MORADIA, "7995": Categoria.APOSTAS_BETS}


class ClassificadorFalso:
    """Previsível: usa o rótulo do arquivo sintético e, sem ele, o MCC.

    O modelo de verdade é testado em `services/ml`; aqui o que interessa é o que a API faz com a resposta.
    """

    def classificar(self, transacoes: Sequence[TransacaoLida]) -> list[Classificacao]:
        resultado = []
        for t in transacoes:
            categoria = t.categoria_no_arquivo or POR_MCC.get(t.mcc or "", Categoria.TRANSFERENCIA)
            essencial = t.essencial_no_arquivo
            if essencial is None:
                essencial = t.valor_centavos < 0 and categoria in ESSENCIAIS
            resultado.append(Classificacao(categoria, 0.9, "falso", essencial))
        return resultado

    def essencial(self, transacao: Transacao, categoria: Categoria) -> bool:
        return transacao.valor_centavos < 0 and categoria in ESSENCIAIS


class OcrFalso:
    def __init__(self, leitura: LeituraExtrato | None = None) -> None:
        self.leitura = leitura
        self.erro: Exception | None = None
        self.antes_de_responder: Callable[[], None] = lambda: None
        self.chamadas = 0

    def ler(self, conteudo: bytes) -> LeituraExtrato:
        self.chamadas += 1
        self.antes_de_responder()
        if self.erro:
            raise self.erro
        assert self.leitura is not None
        return self.leitura


class AgendadorNaMao:
    """Guarda as tarefas até o teste mandar rodar."""

    def __init__(self) -> None:
        self.tarefas: list[Callable[[], None]] = []

    def agendar(self, tarefa: Callable[[], None]) -> None:
        self.tarefas.append(tarefa)

    def rodar(self) -> None:
        while self.tarefas:
            self.tarefas.pop(0)()


ITEM = UUID("6f1c2d3e-0000-4000-8000-000000000001")


def lancamento(
    identificador: str,
    valor_centavos: int,
    descricao: str = "SUPERMERCADO BOM PRECO",
    dia: int = 5,
    mcc: str | None = "5411",
    forma: FormaPagamento = FormaPagamento.PIX,
    item: UUID = ITEM,
    categoria: Categoria | None = None,
) -> TransacaoLida:
    return TransacaoLida(
        conta_id=f"openfinance:{item}:conta-1",
        data_hora=datetime(2026, 11, dia, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=valor_centavos,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        mcc=mcc,
        categoria_no_arquivo=categoria,
        id_externo=f"pluggy:{identificador}",
    )


class BancoFalso:
    """Agregador de mentira: um item por id, com a situação que o teste mandar."""

    def __init__(self) -> None:
        self.itens: dict[UUID, ItemNoAgregador] = {}
        self.lancamentos: list[TransacaoLida] = []
        self.avisos: tuple[str, ...] = ()
        self.situacoes: list[SituacaoNoBanco] = []
        """Se preenchida, cada consulta ao item consome uma: simula o banco terminando a busca."""
        self.tokens: list[tuple[str, UUID | None]] = []
        self.apagados: list[UUID] = []
        self.esperas: list[float] = []
        self.desde: date | None = None
        self.fora_do_ar = False
        self.antes_de_listar: Callable[[], None] = lambda: None
        self.dividas_no_banco: list[DividaNoBanco] = []
        self.dividas_fora_do_ar = False
        self.atualizados: list[UUID] = []
        self.precisa_da_pessoa = False
        """Simula o banco que não atualiza sozinho (senha, código ou consentimento novo)."""

    def criar_item(
        self, dono: str | None, item_id: UUID = ITEM, situacao: SituacaoNoBanco = SituacaoNoBanco.PRONTA, **extra
    ) -> UUID:
        self.itens[item_id] = ItemNoAgregador(item_id, dono, "Pluggy Bank", True, situacao, **extra)
        return item_id

    def _conferir(self) -> None:
        if self.fora_do_ar:
            raise OpenFinanceIndisponivel("fora do ar")

    def validar(self) -> None:
        self._conferir()

    def fechar(self) -> None:
        pass

    def token_de_conexao(self, dono: str, item_id: UUID | None = None) -> str:
        self._conferir()
        self.tokens.append((dono, item_id))
        return "token-de-conexao"

    def item(self, item_id: UUID) -> ItemNoAgregador | None:
        self._conferir()
        item = self.itens.get(item_id)
        if item and self.situacoes:
            return ItemNoAgregador(
                item.id, item.dono, item.instituicao, item.ambiente_de_testes, self.situacoes.pop(0), item.incompleto
            )
        return item

    def atualizar_item(self, item_id: UUID) -> bool:
        self._conferir()
        if self.precisa_da_pessoa:
            return False
        self.atualizados.append(item_id)
        return True

    def transacoes(self, item_id: UUID, desde: date) -> LeituraExtrato:
        self._conferir()
        self.antes_de_listar()
        self.desde = desde
        return LeituraExtrato(tuple(self.lancamentos), self.avisos)

    def dividas(self, item_id: UUID) -> LeituraDividas:
        self._conferir()
        if self.dividas_fora_do_ar:
            raise OpenFinanceIndisponivel("sem o produto de empréstimos")
        return LeituraDividas(tuple(self.dividas_no_banco))

    def apagar_item(self, item_id: UUID) -> None:
        self._conferir()
        self.apagados.append(item_id)
        self.itens.pop(item_id, None)

    def esperar(self, segundos: float) -> None:
        self.esperas.append(segundos)


def serie(codigo: str, valor: str, periodo: str = "a.m.", dia: date = date(2026, 10, 1)) -> Serie:
    return Serie(codigo, dia, Decimal(valor), f"série {codigo}", periodo)


class TaxasFalsas:
    """Valores publicados pelo BCB em outubro de 2026, fixados para o teste."""

    def __init__(self) -> None:
        self.series = {
            s.codigo: s
            for s in (
                serie("22022", "445.99", "a.a."),
                serie("25477", "15.19"),
                serie("25463", "7.42"),
                serie("25464", "6.54"),
                serie("25467", "1.77"),
                serie("432", "13.75", "a.a."),
                serie("12", "0.050788", "a.d."),
            )
        }
        self.ipca = [serie("433", "0.40", "a.m.", date(2025 + (m > 12), (m - 1) % 12 + 1, 1)) for m in range(11, 23)]
        self.fora_do_ar = False

    def ultimas(self, codigos: Sequence[str]) -> dict[str, Serie]:
        if self.fora_do_ar:
            return {}
        return {c: self.series[c] for c in codigos if c in self.series}

    def historico(self, codigo: str, quantos: int) -> list[Serie]:
        return [] if self.fora_do_ar or codigo != "433" else self.ipca[-quantos:]


class ConsultaFalsa:
    """Bases públicas de mentira: o teste diz o que consta; o registro mostra o que saiu para consulta."""

    def __init__(self) -> None:
        self.empresas: dict = {}
        self.dominios: dict = {}
        self.consultas: list[str] = []
        self.indisponivel = False

    def empresa(self, cnpj: str):
        return self._consultar(cnpj, self.empresas)

    def registro_do_dominio(self, dominio: str):
        return self._consultar(dominio, self.dominios)

    def _consultar(self, chave: str, base: dict):
        self.consultas.append(chave)
        if self.indisponivel:
            raise ConsultaIndisponivel("fora do ar")
        return base.get(chave)

