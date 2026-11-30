"""Dublês usados em mais de um teste. O código da aplicação nunca importa daqui."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pandora_api.dominio.transacao import Categoria, Transacao, TransacaoLida
from pandora_api.portas.ingestao import Classificacao, LeituraExtrato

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
