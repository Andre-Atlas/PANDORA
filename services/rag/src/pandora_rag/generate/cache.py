"""Cache das perguntas repetidas ou reescritas (RNF08), em memória e só no processo do serviço.

Duas perguntas são a mesma quando o vetor delas (o embedding da busca, bge-m3) tem similaridade de cosseno de
pelo menos 0,95 **e** as palavras que mudam o sentido batem: negações, "com"/"sem", "antes"/"depois", números
e percentuais. Só a proximidade dos vetores não basta: "com justa causa" e "sem justa causa" ficam acima de
0,95. Sem embedder (testes, serviço montado sem ele), vale a comparação exata das palavras de conteúdo.

A chave também leva a versão do acervo, o modelo e as instruções: quando um deles muda, o cache deixa de valer.
Pergunta com dado pessoal não entra.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from pandora_rag.generate.answer import Resposta
from pandora_rag.generate.pii import mascarar

LIMIAR_SEMANTICO = 0.95

# Só artigos e contrações. Negações, "com", "sem", "por", "para" e tempos verbais mudam o sentido.
_SEM_EFEITO = frozenset("a o as os um uma uns umas de do da dos das em no na nos nas ao aos".split())
_PALAVRAS = re.compile(r"\w+(?:[.,]\d+)*%?")
# Palavras que invertem ou recortam o sentido: precisam ser as mesmas para o vetor parecido valer.
_DECISIVAS = frozenset(
    "nao nunca jamais nem nenhum nenhuma sem com exceto salvo antes depois apos mais menos maior menor "
    "acima abaixo minimo maximo pode posso podem deve devo".split()
)
# Verbos que viram o pedido ao contrário ("evitar" × "permitir"), em qualquer flexão.
_RAIZES_DECISIVAS = ("evit", "permit", "proib", "imped", "obrig", "autoriz", "cancel", "aument", "diminu", "reduz")


def normalizar_pergunta(pergunta: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", pergunta) if not unicodedata.combining(c))
    return " ".join(p for p in _PALAVRAS.findall(sem_acentos.lower()) if p not in _SEM_EFEITO)


def _decisiva(palavra: str) -> str | None:
    if palavra in _DECISIVAS or any(ch.isdigit() for ch in palavra):
        return palavra
    return next((r for r in _RAIZES_DECISIVAS if palavra.startswith(r)), None)


def decisivas(normalizada: str) -> tuple[str, ...]:
    """Com repetição: "não são inadimplentes e não são ER" não é o mesmo que um "não" só."""
    return tuple(sorted(d for d in map(_decisiva, normalizada.split()) if d))


@dataclass(frozen=True)
class Chave:
    particao: str  # versão do acervo, modelo, k, instruções
    exata: str  # palavras de conteúdo: o acerto sem vetor
    decisivas: tuple[str, ...]
    vetor: np.ndarray | None = None


@dataclass
class _Item:
    momento: float
    chave: Chave
    resposta: Resposta


class CacheDeRespostas:
    def __init__(self, maximo: int = 256, validade_s: float = 6 * 3600, relogio: Callable[[], float] = time.monotonic,
                 vetorizar: Callable[[str], np.ndarray | None] | None = None, limiar: float = LIMIAR_SEMANTICO):
        self.maximo, self.validade_s, self._relogio = maximo, validade_s, relogio
        self._vetorizar, self.limiar = vetorizar, limiar
        self._itens: OrderedDict[str, _Item] = OrderedDict()
        self._trava = threading.Lock()
        self.consultas = 0
        self.acertos = 0
        self.acertos_semanticos = 0

    def chave(self, pergunta: str, *partes: object) -> Chave | None:
        """None quando a pergunta não pode ser guardada (tem dado pessoal ou não sobra palavra)."""
        normalizada = normalizar_pergunta(pergunta)
        if not normalizada or mascarar(pergunta)[1]:
            return None
        particao = hashlib.sha256("\x1f".join(map(str, partes)).encode()).hexdigest()
        exata = hashlib.sha256(f"{particao}\x1f{normalizada}".encode()).hexdigest()
        vetor = None
        if self._vetorizar is not None:
            bruto = self._vetorizar(pergunta)
            if bruto is not None:
                v = np.asarray(bruto, dtype=np.float32).ravel()
                norma = float(np.linalg.norm(v))
                vetor = v / norma if norma else None
        return Chave(particao, exata, decisivas(normalizada), vetor)

    def _vigente(self, item: _Item) -> bool:
        return self._relogio() - item.momento <= self.validade_s

    def _procurar(self, chave: Chave) -> tuple[str, bool] | None:
        """(id do item, se foi por proximidade). Primeiro o igual; depois o mais próximo acima do limiar."""
        if chave.exata in self._itens:
            return chave.exata, False
        if chave.vetor is None:
            return None
        melhor, nota = None, self.limiar
        for ident, item in self._itens.items():
            outra = item.chave
            if outra.particao != chave.particao or outra.vetor is None or outra.decisivas != chave.decisivas:
                continue
            similaridade = float(np.dot(outra.vetor, chave.vetor))
            if similaridade >= nota:
                melhor, nota = ident, similaridade
        return (melhor, True) if melhor else None

    def obter(self, chave: Chave | None, contar: bool = True) -> Resposta | None:
        if chave is None:
            return None
        with self._trava:
            for ident in [i for i, item in self._itens.items() if not self._vigente(item)]:
                del self._itens[ident]
            achado = self._procurar(chave)
            if achado:
                self._itens.move_to_end(achado[0])
            if contar:
                self.consultas += 1
                self.acertos += bool(achado)
                self.acertos_semanticos += bool(achado and achado[1])
            return self._itens[achado[0]].resposta if achado else None

    def guardar(self, chave: Chave | None, resposta: Resposta) -> None:
        """Só respostas com fonte do acervo. Recusa e consulta à web podem mudar na próxima vez."""
        if chave is None or resposta.abstencao or not resposta.citacao_valida or resposta.origem_resposta != "corpus":
            return
        with self._trava:
            self._itens[chave.exata] = _Item(self._relogio(), chave, resposta)
            self._itens.move_to_end(chave.exata)
            while len(self._itens) > self.maximo:
                self._itens.popitem(last=False)

    def limpar(self) -> None:
        with self._trava:
            self._itens.clear()

    def estado(self) -> dict[str, int]:
        with self._trava:
            return {"entradas": len(self._itens), "consultas": self.consultas, "acertos": self.acertos}
