"""Norma citada na pergunta que nenhuma fonte conhece: recusa sem chamar o modelo."""
from types import SimpleNamespace

import pytest
from test_servico import GatewayFalso, cliente, esperar_pronto

from pandora_rag.generate.answer import MENSAGEM_ABSTENCAO
from pandora_rag.generate.normas import NormasConhecidas, normas_citadas


def registro(norma, texto=""):
    return SimpleNamespace(norma=norma, titulo="", texto=texto, ressalva=None)


ACERVO = NormasConhecidas([
    registro("Lei 14.181/2021", "Altera as Leis nºs 8.078, de 1990, e 10.741, de 2003."),
    registro("Resolução CMN 4.765/2019"),
    registro("MP 1.394/2026"),
    registro("STJ", "Aplica-se a Súmula 603 e o Tema nº 1.085. O limite é de R$ 600,00 em 888 casos."),
])


@pytest.mark.parametrize(
    "pergunta",
    [
        "O que diz a Lei 14.181 de 2021?",
        "A lei nº 8.078 vale para banco?",
        "E a Lei 10.741?",
        "O que a Resolução CMN nº 4.765 limita?",
        "A Medida Provisória 1.394 proíbe apostas?",
        "A MP 1394 está valendo?",
        "A Súmula 603 do STJ ainda vale?",
        "O que decidiu o tema 1.085?",
        "Quanto a lei de 2021 protege da minha renda?",
        "Qual o artigo 28 sobre juros?",
    ],
)
def test_norma_do_acervo_ou_pergunta_sem_numero_segue(pergunta):
    assert ACERVO.desconhecidas(pergunta) == []


@pytest.mark.parametrize(
    "pergunta, esperado",
    [
        ("O que a Lei 15.432 de 2026 mudou?", [("lei", 15432)]),
        ("A Súmula 888 do STJ proíbe o desconto?", [("sumula", 888)]),
        ("A Resolução BCB 999 obriga o banco?", [("resolucao", 999)]),
    ],
)
def test_norma_que_o_acervo_nao_traz_e_apontada(pergunta, esperado):
    assert ACERVO.desconhecidas(pergunta) == esperado


def test_norma_presente_so_nas_fontes_da_consulta_e_aceita():
    web = NormasConhecidas([registro("Lei 15.432/2026")])
    assert ACERVO.desconhecidas("O que a Lei 15.432 mudou?", web) == []


def test_formas_de_escrever_o_numero():
    assert normas_citadas("lei n. 14181, Lei Complementar nº 101 e Decreto-Lei 911") == [
        ("lei", 14181), ("lei", 101), ("decreto", 911),
    ]


def test_o_servico_recusa_sem_chamar_o_modelo():
    gw = GatewayFalso()
    c, _, _ = cliente(gw=gw)
    with c:
        esperar_pronto(c)
        d = c.post("/responder", json={"pergunta": "O que a Lei 15.432 de 2026 mudou nos juros?"}).json()
        ok = c.post("/responder", json={"pergunta": "O que diz a Lei 14.181?"}).json()
    assert d["abstencao"] and d["motivo"] == "portao" and d["texto"] == MENSAGEM_ABSTENCAO
    assert ok["abstencao"] is False
    assert sum("15.432" in u for u in gw.usuarios) == 0
