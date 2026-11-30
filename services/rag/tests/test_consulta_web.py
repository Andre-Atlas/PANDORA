"""Consulta monitorada em fontes oficiais (sem rede real, sem Postgres, sem LLM real)."""
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from pandora_rag.generate.gateway import Completude
from pandora_rag.index.registro import Registro
from pandora_rag.ingest.buscas_oficiais import NORMA_CITADA, Busca, BuscaSenado, Resultado, url_planalto
from pandora_rag.ingest.consulta_web import Config, ConsultaMonitorada, Limite, faixa
from pandora_rag.retrieve.hybrid import Hit
from pandora_rag.servico.app import criar_app
from test_busca import EmbedderFalso
from test_web import DOMINIOS, cliente

TEXTO_WEB = ("Art. 1º O consumidor pode pedir a portabilidade do saldo da fatura do cartão de crédito sem custo. "
             "Art. 2º A instituição deve informar o Custo Efetivo Total antes da contratação da portabilidade. ")
HTML_WEB = f"<html><body><h1>Resolução de teste sobre portabilidade</h1><p>{TEXTO_WEB * 6}</p></body></html>".encode()


class RerankerFalso:
    """Nota = fração das palavras da pergunta presentes no trecho."""

    def pontuar(self, pergunta, textos):
        p = {w for w in pergunta.lower().split() if len(w) > 3}
        return [len(p & set(t.lower().split())) / max(len(p), 1) for t in textos]


def retriever_web():
    return SimpleNamespace(embedder=EmbedderFalso(), reranker=RerankerFalso())


class BuscaLocal(Busca):
    nome = "local"

    def __init__(self, resultados):
        self.resultados, self.perguntas = resultados, []

    def aplica(self, pergunta, termos):
        return True

    def buscar(self, pergunta, termos, cliente, limite):
        self.perguntas.append((pergunta, termos))
        return self.resultados[:limite]


def resultado(url="https://www.bcb.gov.br/teste", conteudo=HTML_WEB):
    return Resultado(url, "Resolução de teste sobre portabilidade", "Banco Central do Brasil", "local", "html",
                     dica={"tipo": "resolucao", "camada_dominio": "regulatorio_bancario", "data_referencia_normativa": "2026-05-04"},
                     conteudo=conteudo)


def consulta(tmp_path, buscas, **cfg):
    c, _, _ = cliente({}, DOMINIOS)
    return ConsultaMonitorada(Config(ligada=True, **cfg), c, buscas, registro=tmp_path / "consultas.jsonl", cache=tmp_path / "cache")


def hit(score, origem="corpus"):
    r = Registro(id="x#1", fonte_id="x", titulo="T", orgao="O", tipo="lei", norma="Lei X", texto="texto", hash="h",
                 link="https://www.planalto.gov.br/x", data_referencia_normativa="2021-01-01", camada_dominio="juridico_superendividamento",
                 origem=origem)
    h = Hit(r, score)
    h.score_rerank = score
    return h


def test_faixas_de_adequacao():
    assert faixa([hit(0.97)], 0.02, 0.94) == "alta"
    assert faixa([hit(0.5)], 0.02, 0.94) == "ambigua"
    assert faixa([hit(0.01)], 0.02, 0.94) == "baixa"
    assert faixa([], 0.02, 0.94) == "baixa"


def test_so_termos_mascarados_saem_e_trechos_passam_pelo_reranker(tmp_path):
    b = BuscaLocal([resultado()])
    c = consulta(tmp_path, [b])
    pergunta = "Meu nome é Maria Souza, CPF 123.456.789-09. Posso pedir portabilidade da fatura do cartão sem custo?"
    r = c.consultar(pergunta, "baixa", retriever_web(), 0.02)
    enviado = json.dumps(b.perguntas, ensure_ascii=False)
    assert "Maria" not in enviado and "123.456" not in enviado and "portabilidade" in enviado
    assert r.hits and all(h.registro.origem == "web" and h.score_rerank >= 0.02 for h in r.hits)
    linha = None
    c.registrar(r, True, [r.hits[0].registro.link], 0.01)
    linha = json.loads((tmp_path / "consultas.jsonl").read_text())
    assert "pergunta" not in linha and "Maria" not in json.dumps(linha) and linha["citadas"] == [r.hits[0].registro.link]


def test_trecho_abaixo_do_portao_nao_entra(tmp_path):
    b = BuscaLocal([resultado(conteudo=b"<html><body><p>" + b"Texto sobre outro assunto qualquer. " * 30 + b"</p></body></html>")])
    r = consulta(tmp_path, [b]).consultar("portabilidade da fatura do cartao", "baixa", retriever_web(), 0.5)
    assert r.hits == [] and r.motivo == "nenhum trecho passou no portão"


def test_pagina_fora_da_lista_nem_e_baixada(tmp_path):
    fora = Resultado("https://blog.advogado.com.br/portabilidade", "Blog", "?", "local", None)
    c, chamadas, _ = cliente({}, DOMINIOS)
    mon = ConsultaMonitorada(Config(ligada=True), c, [BuscaLocal([fora])], registro=tmp_path / "r", cache=tmp_path / "c")
    r = mon.consultar("portabilidade da fatura", "baixa", retriever_web(), 0.02)
    assert r.lidas == [] and not chamadas


def test_orcamento_estourado_para_de_buscar(tmp_path):
    b1, b2 = BuscaLocal([resultado()]), BuscaLocal([resultado("https://www.bcb.gov.br/outra")])
    # o tempo só "passa" depois da primeira busca: a segunda já estoura o orçamento de 8 s
    relogio = lambda: 100.0 if b1.perguntas else 0.0  # noqa: E731
    c, _, _ = cliente({}, DOMINIOS)
    mon = ConsultaMonitorada(Config(ligada=True, orcamento_s=8), c, [b1, b2], registro=tmp_path / "r", cache=tmp_path / "c",
                             relogio=relogio)
    mon.consultar("portabilidade da fatura do cartao", "baixa", retriever_web(), 0.02)
    assert b1.perguntas and not b2.perguntas


def test_limite_por_minuto():
    agora = [0.0]
    lim = Limite(2, 100, relogio=lambda: agora[0])
    assert lim.tentar() and lim.tentar() and not lim.tentar()
    agora[0] = 61.0
    assert lim.tentar()


def test_desligada_nao_consulta(tmp_path):
    b = BuscaLocal([resultado()])
    c, _, _ = cliente({}, DOMINIOS)
    r = ConsultaMonitorada(Config(ligada=False), c, [b]).consultar("portabilidade", "baixa", retriever_web(), 0.02)
    assert r.motivo == "consulta web desligada" and not b.perguntas


def test_senado_resolve_norma_citada_e_leva_ao_planalto():
    assert NORMA_CITADA.search("o que diz a Lei nº 14.181/2021?").groups()[1:] == ("14.181", "2021")
    assert url_planalto("LEI", "14181", 2021) == "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/lei/l14181.htm"
    assert url_planalto("DEC", "911", 1969).endswith("/decreto/d911.htm")
    xml = ("<ListaDocumento><documentos><documento><normaNome>Lei nº 14.181 de 01/07/2021</normaNome>"
           "<ementa>Altera o CDC</ementa><dataassinatura>01/07/2021</dataassinatura></documento></documentos></ListaDocumento>")
    c, _, _ = cliente({}, DOMINIOS + [__import__("pandora_rag.ingest.web", fromlist=["Dominio"]).Dominio("legis.senado.leg.br", "Senado")])
    c.cliente = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=xml, headers={"content-type": "application/xml"})))
    r = BuscaSenado().buscar("o que diz a Lei 14.181/2021?", ["lei"], c, 3)
    assert r[0].url.endswith("/2021/lei/l14181.htm") and r[0].data == "2021-07-01"


# --- serviço -------------------------------------------------------------------------------

class GatewayCita:
    def gerar(self, chave, sistema, usuario, max_tokens=1024, json_modo=False):
        texto = "A portabilidade da fatura é sem custo [1]." if "consultada agora" in usuario else "NAO_SUSTENTADO"
        return Completude(texto, "qwen-falso", 1, 1, 0.0, 0.1, {})


class RetrieverFraco:
    def __init__(self):
        self.registros = [object()]
        self.embedder, self.reranker = EmbedderFalso(), RerankerFalso()

    def buscar(self, pergunta, k):
        return [hit(0.03)]


def test_servico_responde_com_fonte_web_marcada_e_encaminha_para_o_corpus(tmp_path, monkeypatch):
    mon = consulta(tmp_path, [BuscaLocal([resultado()])])
    encaminhadas = []
    monkeypatch.setattr(mon, "encaminhar", lambda pergunta, c, citados: encaminhadas.append([r.link for r in citados]))
    app = criar_app(lambda: RetrieverFraco(), lambda: GatewayCita(), "qwen25-14b", 0.02, consulta=mon, limiar_alto=0.94)
    with TestClient(app) as cli:
        for _ in range(100):
            if cli.get("/saude").json()["pronto"]:
                break
            time.sleep(0.02)
        d = cli.post("/responder", json={"pergunta": "Posso pedir portabilidade da fatura do cartão sem custo?"}).json()
        saude = cli.get("/saude").json()
    assert d["abstencao"] is False and d["faixa"] == "ambigua" and d["origem_resposta"] == "web"
    assert d["citacoes"][0]["origem"] == "web" and d["citacoes"][0]["consultado_em"]
    assert "bcb.gov.br" in d["aviso"] and "não foi verificada" in d["aviso"]
    assert encaminhadas == [["https://www.bcb.gov.br/teste"]]
    assert saude["consulta_web"]["consultas"] == 1 and saude["consulta_web"]["respondidas"] == 1


def test_servico_sem_consulta_mantem_a_resposta_antiga():
    app = criar_app(lambda: RetrieverFraco(), lambda: GatewayCita(), "x", 0.02)
    with TestClient(app) as cli:
        for _ in range(100):
            if cli.get("/saude").json()["pronto"]:
                break
            time.sleep(0.02)
        d = cli.post("/responder", json={"pergunta": "portabilidade?"}).json()
    assert d["abstencao"] is True and d["origem_resposta"] == "corpus" and d["aviso"] is None


@pytest.mark.parametrize("nome", ["haiku", "sonnet", "juiz"])
def test_modelos_da_anthropic_estao_bloqueados(monkeypatch, nome):
    from pandora_rag.generate.gateway import Gateway, LLMExternoBloqueado

    monkeypatch.delenv("PANDORA_PERMITIR_LLM_EXTERNO", raising=False)
    with pytest.raises(LLMExternoBloqueado):
        Gateway().gerar(nome, "s", "u")
