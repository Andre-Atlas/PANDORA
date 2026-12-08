"""Modelo treinado, pronto para servir.

O LightGBM aprendeu o vocabulário do dataset sintético. Quando a descrição é quase toda desconhecida para
ele, a previsão não é confiável e valem as regras de base (`baseline.py`), quando alguma casa.

Marcar alguém por engano é o pior erro aqui: o modelo sozinho só marca aposta ou fraude quando conhece a
descrição e tem confiança alta, e nunca aposta numa marca conhecida de outra coisa. Sem isso, precisa de outro
indício (MCC 7995 ou termo de aposta no texto).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import joblib
import pandas as pd

from pandora_ml.apostas.detector import indicio_de_aposta_no_texto, normalizar_texto
from pandora_ml.classificador import baseline, conhecidos
from pandora_ml.classificador.config import CATEGORIAS_CONSUMO, NUNCA_ESSENCIAIS
from pandora_ml.classificador.features import quadro

SENSIVEIS = frozenset({"APOSTAS_BETS", "FRAUDE_SUSPEITA"})
_PARTE_CONHECIDA_MINIMA = 0.6
# No holdout, 0,7 não tira nenhum acerto de aposta e elimina os falsos positivos (medição no README).
_CONFIANCA_MINIMA_SENSIVEL = 0.7
_CONFIANCA_CONHECIDA = 0.95
_TROCAVEIS_PELA_MARCA = frozenset(CATEGORIAS_CONSUMO) | {"TRANSFERENCIA"}
_TROCAVEIS_PELO_MCC = frozenset(CATEGORIAS_CONSUMO) - {"INSUMO_MEI"}
"""A marca diz mais que o MCC: iFood não é insumo de ninguém, mas papelaria ou software pelo código, pode ser."""
_MCC_DE_COMER = frozenset({"5462", "5812", "5814"})
"""Padaria, restaurante e lanchonete: o que se compra ali é para comer, não insumo do negócio."""


@dataclass(frozen=True)
class Previsao:
    categoria: str
    confianca: float
    essencial: bool
    versao: str


class Classificador:
    def __init__(self, artefato: dict) -> None:
        self.versao: str = artefato["versao"]
        self._categorias = artefato["categorias"]
        self._essencial = artefato["essencial"]
        palavras = self._categorias.named_steps["preprocessamento"].named_transformers_["palavras"]
        self._vocabulario = frozenset(t for t in palavras.vocabulary_ if " " not in t)

    @classmethod
    def carregar(cls, caminho: Path) -> Classificador:
        """Carrega um artefato gerado por `pandora-ml treinar`.

        O formato é pickle: só carregue arquivos gerados por este projeto.
        """
        if not Path(caminho).is_file():
            raise FileNotFoundError(f"modelo não encontrado em {caminho}. Gere com `pandora-ml treinar`.")
        return cls(joblib.load(caminho))

    def classificar(self, transacoes: Sequence[Mapping[str, object]]) -> list[Previsao]:
        return self.classificar_quadro(quadro(transacoes)) if transacoes else []

    def classificar_quadro(self, X: pd.DataFrame) -> list[Previsao]:
        classes = [str(c) for c in self._categorias.classes_]
        probabilidades = self._categorias.predict_proba(X)
        decisoes = [
            _o_que_se_sabe(
                self._decidir(descricao, mcc, dict(zip(classes, linha, strict=True))), descricao, mcc, saida, pf
            )
            for descricao, mcc, saida, pf, linha in zip(
                X["descricao"], X["mcc"], X["saida"], X["pessoa_fisica"], probabilidades, strict=True
            )
        ]
        essenciais = self._avaliar_essencial(X, [categoria for categoria, _, _ in decisoes])
        return [
            Previsao(categoria, confianca, essencial, versao)
            for (categoria, confianca, versao), essencial in zip(decisoes, essenciais, strict=True)
        ]

    def conhece(self, descricao: str) -> bool:
        """A maior parte das palavras da descrição apareceu no treino?"""
        palavras = [p for p in descricao.split() if len(p) > 1]
        if not palavras:
            return False
        return sum(p.lower() in self._vocabulario for p in palavras) / len(palavras) >= _PARTE_CONHECIDA_MINIMA

    def _decidir(self, descricao: str, mcc: str, probabilidades: dict[str, float]) -> tuple[str, float, str]:
        categoria = max(probabilidades, key=probabilidades.__getitem__)
        conhecida = self.conhece(descricao)
        indicio = mcc == "7995" or indicio_de_aposta_no_texto(normalizar_texto(descricao))
        if not conhecida:
            regra = baseline.classificar_transacao({"description_masked": descricao, "mcc": mcc})
            achada = regra["saida"]["categoria"]
            # A regra de base também passa pela trava: aposta só com indício de verdade, nunca por um pedaço do nome.
            if achada != "NAO_CLASSIFICADO" and (achada != "APOSTAS_BETS" or indicio):
                return achada, float(regra["confianca"]), f"regras-{regra['versao']}"
        firme = conhecida and probabilidades[categoria] >= _CONFIANCA_MINIMA_SENSIVEL
        # "COMPRA DEBITO NETFLIX COM" parece conhecida (COMPRA, DEBITO e COM estão no treino, e os sites de aposta
        # do dataset terminam em .COM): saía aposta com 0,99 no teste de uso de 03/12/2026, e Apple com 0,84.
        outra_marca = categoria == "APOSTAS_BETS" and conhecidos.pela_marca(descricao) is not None
        if categoria in SENSIVEIS and not indicio and (not firme or outra_marca):
            categoria = max(probabilidades.keys() - SENSIVEIS, key=probabilidades.__getitem__)
        return categoria, float(probabilidades[categoria]), self.versao

    def essencial(self, transacao: Mapping[str, object], categoria: str) -> bool:
        """Reavalia o Mínimo Existencial com a categoria informada (correção da pessoa)."""
        return self._avaliar_essencial(quadro([transacao]), [categoria])[0]

    def _avaliar_essencial(self, X, categorias: list[str]) -> list[bool]:
        previsto = self._essencial.predict(X.assign(categoria=categorias))
        return [
            (bool(p) or (categoria == "MORADIA" and conhecidos.moradia_fixa(descricao)))
            and categoria not in NUNCA_ESSENCIAIS
            and saida > 0
            for p, categoria, descricao, saida in zip(previsto, categorias, X["descricao"], X["saida"], strict=True)
        ]


def _o_que_se_sabe(
    decisao: tuple[str, float, str], descricao: str, mcc: str, saida: float, pessoa_fisica: float
) -> tuple[str, float, str]:
    """Marca conhecida e MCC de leitura única valem mais que o modelo, que nunca viu loja de verdade.

    Só em saídas e nunca em Pix a pessoa. A marca também tira Pix a empresa de Transferência, e IOF ou juros
    viram Dívidas e juros mesmo com o nome da compra no texto. Um palpite fraco de Dívidas e juros, sem nada
    no texto que fale em dívida, também cede à marca e ao MCC. Renda, investimento e os sensíveis ficam com o
    modelo e suas travas.
    """
    categoria, confianca, versao = decisao
    if not saida or pessoa_fisica or categoria in SENSIVEIS:
        return decisao
    marca = conhecidos.pela_marca(descricao)
    fraco = categoria == "DIVIDA_JUROS" and conhecidos.palpite_fraco_de_divida(descricao, confianca)
    if marca and (categoria in _TROCAVEIS_PELA_MARCA or marca == "DIVIDA_JUROS" or fraco):
        return marca, max(confianca, _CONFIANCA_CONHECIDA), versao
    pelo_mcc = conhecidos.pelo_mcc(mcc)
    comer = categoria == "INSUMO_MEI" and mcc in _MCC_DE_COMER
    if not marca and pelo_mcc and (categoria in _TROCAVEIS_PELO_MCC or comer or fraco):
        return pelo_mcc, max(confianca, _CONFIANCA_CONHECIDA), versao
    return decisao
