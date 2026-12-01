"""Cache das perguntas repetidas (RNF08), em memória e só no processo do serviço.

Duas perguntas são a mesma quando têm as mesmas palavras de conteúdo, na mesma ordem: mudam só
maiúsculas, acentos, pontuação, artigos e preposições sem efeito no sentido. Não há comparação por
proximidade de vetores, porque "com justa causa" e "sem justa causa" ficam próximas demais. A chave
também leva a versão do acervo, o modelo e as instruções: quando um deles muda, o cache deixa de valer.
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

from pandora_rag.generate.answer import Resposta
from pandora_rag.generate.pii import mascarar

# Só artigos e contrações. Negações, "com", "sem", "por", "para" e tempos verbais mudam o sentido.
_SEM_EFEITO = frozenset("a o as os um uma uns umas de do da dos das em no na nos nas ao aos".split())
_PALAVRAS = re.compile(r"\w+(?:[.,]\d+)*%?")


def normalizar_pergunta(pergunta: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", pergunta) if not unicodedata.combining(c))
    return " ".join(p for p in _PALAVRAS.findall(sem_acentos.lower()) if p not in _SEM_EFEITO)


class CacheDeRespostas:
    def __init__(self, maximo: int = 256, validade_s: float = 6 * 3600, relogio: Callable[[], float] = time.monotonic):
        self.maximo, self.validade_s, self._relogio = maximo, validade_s, relogio
        self._itens: OrderedDict[str, tuple[float, Resposta]] = OrderedDict()
        self._trava = threading.Lock()
        self.consultas = 0
        self.acertos = 0

    def chave(self, pergunta: str, *partes: object) -> str | None:
        """None quando a pergunta não pode ser guardada (tem dado pessoal ou não sobra palavra)."""
        normalizada = normalizar_pergunta(pergunta)
        if not normalizada or mascarar(pergunta)[1]:
            return None
        bruto = "\x1f".join([normalizada, *map(str, partes)])
        return hashlib.sha256(bruto.encode()).hexdigest()

    def obter(self, chave: str | None, contar: bool = True) -> Resposta | None:
        if chave is None:
            return None
        with self._trava:
            item = self._itens.get(chave)
            if item and self._relogio() - item[0] > self.validade_s:
                del self._itens[chave]
                item = None
            if item:
                self._itens.move_to_end(chave)
            if contar:
                self.consultas += 1
                self.acertos += bool(item)
            return item[1] if item else None

    def guardar(self, chave: str | None, resposta: Resposta) -> None:
        """Só respostas com fonte do acervo. Recusa e consulta à web podem mudar na próxima vez."""
        if chave is None or resposta.abstencao or not resposta.citacao_valida or resposta.origem_resposta != "corpus":
            return
        with self._trava:
            self._itens[chave] = (self._relogio(), resposta)
            self._itens.move_to_end(chave)
            while len(self._itens) > self.maximo:
                self._itens.popitem(last=False)

    def limpar(self) -> None:
        with self._trava:
            self._itens.clear()

    def estado(self) -> dict[str, int]:
        with self._trava:
            return {"entradas": len(self._itens), "consultas": self.consultas, "acertos": self.acertos}
