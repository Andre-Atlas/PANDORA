"""Penhora de salário: quando o texto revisado entra, com que fontes, e quando o serviço se abstém."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.generate.revisadas import (
    pergunta_sobre_penhora_de_salario,
    resposta_revisada,
)
from pandora_rag.servico.app import criar_app


def registro(fonte, texto, artigo=None):
    return SimpleNamespace(
        fonte_id=fonte, texto=texto, norma=f"Norma {fonte}", artigo=artigo, link=f"https://exemplo.gov.br/{fonte}",
        pagina=None, ressalva=None, versao_corpus="v1",
    )


REGISTROS = [
    registro("cpc", "Art. 833. São impenhoráveis:\nI - os bens;\nIV - os vencimentos, os salários, ressalvado o § 2º ;", "Art. 833"),
    registro("cpc", "Art. 833 (continuação)\n§ 2º O disposto nos incisos IV e X do caput não se aplica", "Art. 833"),
    registro("mj-produto-2-cenario", "entenderam que tornou-se legal o bloqueio em percentual limitado a 30% do saldo"),
]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Podem bloquear meu salário por dívida de cartão?",
        "O banco pode tomar meu salário?",
        "Podem penhorar minha aposentadoria?",
        "Bloquearam minha conta salário, pode?",
        "Meu salário é impenhorável?",
        "O juiz pode penhorar meu benefício do INSS?",
        "Meu salário foi bloqueado na Justiça",
        "Podem reter todo o meu salário?",
    ],
)
def test_perguntas_de_penhora_de_salario(pergunta):
    assert pergunta_sobre_penhora_de_salario(pergunta)


@pytest.mark.parametrize(
    "pergunta",
    [
        "Qual é o limite do consignado descontado no salário?",
        "Meu benefício foi bloqueado por falta de prova de vida",
        "Posso pegar um empréstimo usando meu salário?",
        "Quanto do salário mínimo é o mínimo existencial?",
        "Bloquearam meu cartão, o que faço?",
        "Podem penhorar minha casa?",
        "Meu salário atrasou. Meu cartão foi bloqueado.",
        "Existe limite para os juros do rotativo do cartão?",
    ],
)
def test_outros_assuntos_seguem_o_caminho_comum(pergunta):
    assert not pergunta_sobre_penhora_de_salario(pergunta)


def test_o_texto_cita_a_regra_a_excecao_e_a_decisao():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS), "Podem penhorar meu salário?")
    assert not r.abstencao and r.citacao_valida and r.modelo == "revisada"
    assert "não podem ser penhorados" in r.texto and "50 salários mínimos" in r.texto
    assert [c.n for c in r.citacoes] == [1, 2, 3]
    assert r.citacoes[0].trecho.startswith("IV - os vencimentos")
    assert "§ 2º" in r.citacoes[1].trecho


def test_sem_a_decisao_no_acervo_o_paragrafo_sai():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS[:2]), "Podem penhorar meu salário?")
    assert [c.n for c in r.citacoes] == [1, 2] and "[3]" not in r.texto


def test_sem_a_lei_no_acervo_ha_abstencao():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS[2:]), "Podem penhorar meu salário?")
    assert r.abstencao and r.citacoes == []


class RetrieverComLei(RetrieverFalso):
    embedder = None

    def __init__(self):
        super().__init__()
        self.registros = REGISTROS


@pytest.mark.parametrize(("rota", "campo"), [("/responder", "pergunta"), ("/agente", "mensagem")])
def test_o_servico_nao_chama_o_modelo_neste_tema(rota, campo):
    retriever, gateway = RetrieverComLei(), GatewayFalso()
    with TestClient(criar_app(lambda: retriever, lambda: gateway, "qwen25-14b", 0.02)) as c:
        esperar_pronto(c)
        r = c.post(rota, json={campo: "Podem bloquear meu salário por dívida de cartão?"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["modelo"] == "revisada" and not d["abstencao"]
    assert "art. 833" in d["texto"] and [x["n"] for x in d["citacoes"]] == [1, 2, 3]
    assert gateway.usuarios == []
