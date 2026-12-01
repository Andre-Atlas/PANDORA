"""Classificadores por exemplos para crise, pedido de recomendação de investimento e roteamento (#64).

Somam às regras, nunca as substituem: uma regra que reconhece o texto basta. Cada um é uma regressão
logística sobre o mesmo embedding da busca, treinada na partida do serviço com `exemplos.yaml`. O limiar
sai da validação cruzada nos próprios exemplos: em crise vale reconhecer quase todos os pedidos de ajuda;
nos demais, errar pouco ao marcar. Sem `ativar` (testes, modo sem modelos), só as regras decidem.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

logger = logging.getLogger("pandora.classificadores")

EXEMPLOS = Path(__file__).with_name("exemplos.yaml")
RECALL_MINIMO_NA_CRISE = 0.95  # em crise, o pior erro é não reconhecer
PRECISAO_MINIMA = 0.92  # nos demais, marcar errado atrapalha quem só queria entender um assunto
PISO = 0.5  # com poucos exemplos, um limiar baixo marca qualquer coisa parecida
# Nas rotas as regras já acertam os conjuntos conhecidos: o classificador só acrescenta com mais certeza.
# Com 0,65 eles voltam ao acerto de antes (50/50 e 23/25); com 0,5 perdiam três casos.
PISO_DAS_ROTAS = 0.65
ROTAS = ("estrategista", "coach", "guardiao")
_C = 8.0
_DOBRAS = 6
_MAXIMO_DE_VETORES = 256

Embedding = Callable[[Sequence[str]], np.ndarray]


@dataclass(frozen=True)
class _Modelo:
    pesos: np.ndarray
    vies: float
    limiar: float

    def probabilidade(self, vetor: np.ndarray) -> float:
        return float(1 / (1 + np.exp(-(vetor @ self.pesos + self.vies))))


def _limiar(probabilidades: np.ndarray, rotulos: np.ndarray, por_recall: bool, piso: float) -> float:
    candidatos = np.unique(probabilidades)
    if por_recall:  # o maior limiar que ainda reconhece quase todos
        bons = [t for t in candidatos if (probabilidades[rotulos] >= t).mean() >= RECALL_MINIMO_NA_CRISE]
        return float(max(bons)) if bons else 0.5
    bons = [t for t in candidatos if rotulos[probabilidades >= t].mean() >= PRECISAO_MINIMA]
    return float(max(min(bons), piso)) if bons else piso


def _treinar(vetores: np.ndarray, rotulos: np.ndarray, por_recall: bool, piso: float) -> _Modelo:
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_predict

    def novo() -> LogisticRegression:
        return LogisticRegression(C=_C, class_weight="balanced", max_iter=2000)

    dobras = StratifiedKFold(n_splits=_DOBRAS, shuffle=True, random_state=7)
    fora = cross_val_predict(novo(), vetores, rotulos, cv=dobras, method="predict_proba")[:, 1]
    final = novo().fit(vetores, rotulos)
    return _Modelo(final.coef_[0].astype(np.float32), float(final.intercept_[0]), _limiar(fora, rotulos, por_recall, piso))


class Classificadores:
    def __init__(self, embed: Embedding, exemplos: dict) -> None:
        self._embed = embed
        self._vetores: OrderedDict[str, np.ndarray] = OrderedDict()
        self._trava = threading.Lock()
        self.modelos: dict[str, _Modelo] = {}
        crise, cvm, rotas, geral = (exemplos[g] for g in ("crise", "cvm", "rotas", "geral"))
        das_rotas = {rota: [t for outra, textos in rotas.items() if outra != rota for t in textos] for rota in rotas}
        # Falas sobre apostas ficam fora dos "não" da crise: quem não consegue parar está entre os dois.
        self._ajustar("crise", crise["sim"], [*crise["nao"], *cvm["sim"], *cvm["nao"], *das_rotas["coach"], *geral],
                      por_recall=True)
        self._ajustar("cvm", cvm["sim"], [*cvm["nao"], *crise["nao"], *(t for r in rotas.values() for t in r), *geral],
                      por_recall=False)
        for nome in ROTAS:
            self._ajustar(nome, rotas[nome], [*das_rotas[nome], *geral], por_recall=False, piso=PISO_DAS_ROTAS)

    def _ajustar(self, nome: str, sim: list[str], nao: list[str], por_recall: bool, piso: float = PISO) -> None:
        vetores = np.asarray(self._embed([*sim, *nao]), dtype=np.float32)
        rotulos = np.array([True] * len(sim) + [False] * len(nao))
        self.modelos[nome] = _treinar(vetores, rotulos, por_recall, piso)

    def _vetor(self, texto: str) -> np.ndarray:
        # A mesma pergunta passa por várias travas numa conversa: o vetor é calculado uma vez, só na memória.
        with self._trava:
            vetor = self._vetores.get(texto)
            if vetor is None:
                vetor = self._vetores[texto] = np.asarray(self._embed([texto]), dtype=np.float32)[0]
                while len(self._vetores) > _MAXIMO_DE_VETORES:
                    self._vetores.popitem(last=False)
            return vetor

    def indica(self, nome: str, texto: str) -> bool:
        modelo = self.modelos[nome]
        return modelo.probabilidade(self._vetor(texto)) >= modelo.limiar


_ativos: Classificadores | None = None


def ativar(embed: Embedding, caminho: Path = EXEMPLOS) -> Classificadores:
    global _ativos
    _ativos = Classificadores(embed, yaml.safe_load(caminho.read_text(encoding="utf-8")))
    return _ativos


def desativar() -> None:
    global _ativos
    _ativos = None


def indica(nome: str, texto: str) -> bool:
    """Falso quando desligados ou se algo falhar: as regras continuam valendo."""
    if _ativos is None or not texto.strip():
        return False
    try:
        return _ativos.indica(nome, texto.strip())
    except Exception as exc:  # o texto é pessoal: o log guarda só o tipo do erro
        logger.warning("classificador %s falhou: %s", nome, type(exc).__name__)
        return False
