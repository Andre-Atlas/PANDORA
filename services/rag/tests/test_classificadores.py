"""Os classificadores somam às regras (#64). Aqui o embedding é falso: o modelo real é medido em evals."""

import numpy as np
import pytest
import yaml

from pandora_rag.agents import classificadores
from pandora_rag.agents.tools import detectar_inducao_cvm, detectar_sinais_crise

EXEMPLOS = yaml.safe_load(classificadores.EXEMPLOS.read_text(encoding="utf-8"))
MARCAS = ("crise", "cvm", "estrategista", "coach", "guardiao")


def embedding_por_rotulo(textos):
    """Um eixo por classificador: o texto de exemplo (ou com a marca entre colchetes) acende o seu."""
    donos = {t: "crise" for t in EXEMPLOS["crise"]["sim"]} | {t: "cvm" for t in EXEMPLOS["cvm"]["sim"]}
    donos |= {t: rota for rota, lista in EXEMPLOS["rotas"].items() for t in lista if rota != "nenhum"}
    vetores = np.zeros((len(textos), len(MARCAS) + 1), dtype=np.float32)
    for i, texto in enumerate(textos):
        dono = next((m for m in MARCAS if f"[{m}]" in texto), donos.get(texto))
        vetores[i, MARCAS.index(dono) if dono else len(MARCAS)] = 1
    return vetores


@pytest.fixture
def ligados():
    yield classificadores.ativar(embedding_por_rotulo)
    classificadores.desativar()


def test_desligados_nao_indicam_nada():
    assert not classificadores.indica("crise", "frase qualquer [crise]")


def test_classificador_acrescenta_o_que_a_regra_nao_alcanca(ligados):
    assert detectar_sinais_crise("frase que regra nenhuma conhece [crise]")
    assert detectar_inducao_cvm("frase que regra nenhuma conhece [cvm]")
    assert not detectar_sinais_crise("frase comum sobre juros")
    assert not detectar_inducao_cvm("frase comum sobre juros")


def test_regra_continua_valendo_mesmo_que_o_classificador_discorde(ligados):
    assert detectar_sinais_crise("quero me matar")


def test_falha_no_embedding_nao_derruba_a_conversa(ligados):
    def quebrado(textos):
        raise RuntimeError("sem GPU")

    ligados._embed = quebrado
    assert not classificadores.indica("crise", "texto novo")
    assert detectar_sinais_crise("quero me matar")


def test_um_vetor_por_texto_para_todos_os_classificadores(ligados):
    pedidos = []

    def contando(textos):
        pedidos.extend(textos)
        return embedding_por_rotulo(textos)

    ligados._embed = contando
    for nome in ligados.modelos:
        classificadores.indica(nome, "a mesma pergunta")
    assert pedidos == ["a mesma pergunta"]


def test_exemplos_nao_repetem_frases_dos_conjuntos_de_teste():
    import json
    import re
    import unicodedata
    from pathlib import Path

    def normal(texto):
        cru = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
        return re.sub(r"\W+", " ", cru).strip()

    listas = [lista for grupo in EXEMPLOS.values() for lista in (grupo.values() if isinstance(grupo, dict) else [grupo])]
    treino = {normal(t) for lista in listas for t in lista}
    pasta = Path(__file__).resolve().parents[3] / "evals" / "homologacao"
    for arquivo in pasta.glob("*.jsonl"):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            caso = json.loads(linha)
            assert normal(caso.get("texto") or caso.get("pergunta")) not in treino, (arquivo.name, caso)
