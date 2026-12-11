"""#72: do envio do extrato ao Raio-X, com dados fictícios, e testes de contrato."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest

from pandora_api.adaptadores.http.esquemas import ExtratoSaida, PaginaTransacoes, RaioX, TransacaoSaida
from pandora_api.dominio.encargos import e_encargo
from pandora_api.dominio.extrato import TAMANHO_MAXIMO_BYTES
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, OrigemCategoria, Transacao
from pandora_api.exportar_openapi import gerar

AMOSTRA = Path(__file__).resolve().parents[3] / "docs/evidencias/datasets/amostra_transacoes_sinteticas_personas.csv"


def _carla() -> bytes:
    """As 6 linhas da Carla na amostra sintética do repositório (outubro de 2026)."""
    linhas = AMOSTRA.read_text(encoding="utf-8").splitlines()
    return "\n".join([linhas[0], *[x for x in linhas[1:] if x.split(",")[1] == "carla_34"]]).encode()


def _transacao(descricao: str, valor: int) -> Transacao:
    momento = datetime(2026, 10, 10, 9, tzinfo=FUSO_DA_PESSOA)
    return Transacao(
        uuid4(), "conta", momento, valor, FormaPagamento.PIX, descricao, None,
        Categoria.DIVIDA_JUROS, OrigemCategoria.MODELO, 1.0, "teste", False,
    )


@pytest.fixture
def com_consentimento(autenticado):
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


def _enviar(cliente, conteudo: bytes, nome: str = "extrato.csv"):
    return cliente.post("/extratos", files={"arquivo": (nome, conteudo, "text/csv")})


def test_fluxo_do_upload_ao_raio_x(com_consentimento):
    r = _enviar(com_consentimento, _carla())
    assert r.status_code == 202
    extrato = ExtratoSaida.model_validate(r.json())
    assert extrato.status == "concluido" and extrato.transacoes_importadas == 6 and extrato.avisos == []

    situacao = com_consentimento.get(f"/extratos/{extrato.id}")
    assert situacao.status_code == 200 and situacao.json() == r.json()

    raio_x = RaioX.model_validate(com_consentimento.get("/raio-x?mes=2026-10").json())
    assert raio_x.renda_centavos == 285000
    assert raio_x.minimo_existencial_centavos == 95000 + 62050  # aluguel + mercado
    assert raio_x.folga_centavos == 285000 - 157050
    gastos = {g.categoria: (g.total_centavos, g.essencial_centavos) for g in raio_x.gastos}
    assert gastos == {
        "DIVIDA_JUROS": (89000 + 34218 + 48000, 0),
        "MORADIA": (95000, 95000),
        "ALIMENTACAO": (62050, 62050),
    }
    assert [g.categoria for g in raio_x.gastos][0] == "DIVIDA_JUROS", "da maior para a menor"
    assert raio_x.encargos_centavos == 34218, "só o encargo; o pagamento mínimo e a parcela ficam fora"
    assert raio_x.calculo.fonte == "motor_deterministico"
    assert {"Renda do mês": "R$ 2.850,00"}.items() <= {e.nome: e.valor for e in raio_x.calculo.entradas}.items()


def test_mesmo_extrato_duas_vezes_nao_duplica(com_consentimento):
    _enviar(com_consentimento, _carla())
    segundo = _enviar(com_consentimento, _carla()).json()
    assert segundo["transacoes_importadas"] == 0
    assert "6 transação(ões) já estavam importadas" in segundo["avisos"][0]
    assert com_consentimento.get("/transacoes").json()["total"] == 6


def test_linhas_iguais_no_mesmo_arquivo_sao_duas_transacoes(com_consentimento):
    csv = b"data;valor;descricao\n05/10/2026;-8,50;PADARIA\n05/10/2026;-8,50;PADARIA\n"
    assert _enviar(com_consentimento, csv).json()["transacoes_importadas"] == 2


def test_listar_filtra_pagina_e_ordena(com_consentimento):
    _enviar(com_consentimento, _carla())
    pagina = PaginaTransacoes.model_validate(com_consentimento.get("/transacoes?por_pagina=4&pagina=2").json())
    assert (pagina.total, pagina.pagina, pagina.por_pagina, len(pagina.itens)) == (6, 2, 4, 2)

    todas = com_consentimento.get("/transacoes").json()["itens"]
    datas = [t["data_hora"] for t in todas]
    assert datas == sorted(datas, reverse=True)
    assert todas[-1]["data_hora"] == "2026-10-05T08:15:00-03:00"

    dividas = com_consentimento.get("/transacoes?categoria=DIVIDA_JUROS").json()
    assert dividas["total"] == 3 and {t["categoria"] for t in dividas["itens"]} == {"DIVIDA_JUROS"}
    assert com_consentimento.get("/transacoes?mes=2026-09").json() == {
        "itens": [],
        "total": 0,
        "pagina": 1,
        "por_pagina": 50,
    }


def test_busca_por_texto_ignora_acento_e_caixa_e_nao_vaza_wildcards(com_consentimento):
    csv = (
        "data;valor;descricao\n"
        "05/10/2026;-8,50;Padaria São João\n"
        "06/10/2026;-30,00;PADARIA 100% PÃO_QUENTE\n"
        "07/10/2026;-12,00;Farmácia Central\n"
    ).encode()
    _enviar(com_consentimento, csv)

    achadas = com_consentimento.get("/transacoes?q=sao joao").json()
    assert achadas["total"] == 1 and achadas["itens"][0]["descricao_mascarada"] == "Padaria São João"
    assert com_consentimento.get("/transacoes?q=PADARIA").json()["total"] == 2
    assert com_consentimento.get("/transacoes?q=farmacia&por_pagina=1").json()["total"] == 1
    assert com_consentimento.get("/transacoes?q=padaria&mes=2026-09").json()["total"] == 0
    assert com_consentimento.get("/transacoes?q=%25").json()["total"] == 1, "o % é só o caractere %"
    assert com_consentimento.get("/transacoes?q=_").json()["total"] == 1, "o _ é só o caractere _"
    assert com_consentimento.get("/transacoes?q=%20%20").json()["total"] == 3, "busca vazia não filtra"
    assert com_consentimento.get("/transacoes?q=" + "a" * 81).status_code == 422


def test_corrigir_categoria_com_um_toque(com_consentimento):
    _enviar(com_consentimento, _carla())
    mercado = com_consentimento.get("/transacoes?categoria=ALIMENTACAO").json()["itens"][0]
    assert mercado["origem_categoria"] == "modelo" and mercado["essencial"] is True

    r = com_consentimento.patch(f"/transacoes/{mercado['id']}/categoria", json={"categoria": "LAZER"})
    assert r.status_code == 200
    corrigida = TransacaoSaida.model_validate(r.json())
    assert corrigida.categoria == "LAZER" and corrigida.origem_categoria == "pessoa"
    assert corrigida.essencial is False and corrigida.confianca_categoria is None

    raio_x = com_consentimento.get("/raio-x?mes=2026-10").json()
    assert raio_x["minimo_existencial_centavos"] == 95000, "o mercado saiu do Mínimo Existencial"


def test_ninguem_ve_nem_corrige_o_dado_de_outra_pessoa(com_consentimento, cliente):
    extrato_id = _enviar(com_consentimento, _carla()).json()["id"]
    transacao_id = com_consentimento.get("/transacoes").json()["itens"][0]["id"]

    cliente.post("/auth/cadastro", json={"email": "diego@exemplo.com", "senha": "senha-forte-2"})
    token = cliente.post("/auth/sessoes", json={"email": "diego@exemplo.com", "senha": "senha-forte-2"}).json()["token"]
    diego = {"Authorization": f"Bearer {token}"}
    assert cliente.get(f"/extratos/{extrato_id}", headers=diego).status_code == 404
    r = cliente.patch(f"/transacoes/{transacao_id}/categoria", json={"categoria": "LAZER"}, headers=diego)
    assert r.status_code == 404 and r.json()["type"] == "urn:pandora:erro:transacao-nao-encontrada"
    assert cliente.get("/transacoes", headers=diego).json()["total"] == 0
    assert cliente.get("/raio-x?mes=2026-10", headers=diego).json()["renda_centavos"] == 0


def test_raio_x_sem_transacoes_vem_zerado(autenticado):
    raio_x = autenticado.get("/raio-x?mes=2026-10").json()
    assert (raio_x["renda_centavos"], raio_x["minimo_existencial_centavos"], raio_x["gastos"]) == (0, 0, [])


@pytest.mark.parametrize(
    ("nome", "conteudo", "trecho"),
    [
        ("extrato.ofx", b"OFXHEADER:100", "não parece um OFX"),
        ("fatura.pdf", b"%PDF-1.7", "Não foi possível"),
        ("planilha.xls", b"\xd0\xcf\x11\xe0", "salve como .xlsx ou .csv"),
        ("planilha.xlsx", b"PK", "Não foi possível abrir a planilha"),
        ("documento.docx", b"PK", "OFX, CSV, XLSX ou PDF"),
        ("extrato.csv", b"coluna_a,coluna_b\n1,2\n", "data, descrição e valor"),
        ("extrato.csv", b"data,valor,descricao\nontem,abc,LOJA\n", "Nenhuma transação"),
    ],
)
def test_arquivo_que_nao_da_para_ler_falha_com_o_motivo(com_consentimento, nome, conteudo, trecho):
    r = _enviar(com_consentimento, conteudo, nome)
    assert r.status_code == 202
    assert r.json()["status"] == "falhou" and r.json()["transacoes_importadas"] == 0
    assert trecho in r.json()["avisos"][0]
    assert com_consentimento.get(f"/extratos/{r.json()['id']}").json()["status"] == "falhou"


def test_linha_ruim_vira_aviso_e_as_outras_entram(com_consentimento):
    csv = b"data,valor,descricao\n2026-10-01,-10.00,LOJA\n2026-13-40,-5.00,LOJA\n2026-10-02,-1.234,LOJA\n"
    r = _enviar(com_consentimento, csv).json()
    assert r["status"] == "concluido" and r["transacoes_importadas"] == 1
    assert r["avisos"][0].startswith("Linha 3: data inválida") and r["avisos"][1].startswith("Linha 4: valor com")


def test_arquivo_grande_demais(com_consentimento):
    r = _enviar(com_consentimento, b"x" * (TAMANHO_MAXIMO_BYTES + 1))
    assert r.status_code == 413
    assert r.json()["type"] == "urn:pandora:erro:arquivo-grande-demais" and "5 MB" in r.json()["detail"]


def test_exclusao_total_apaga_extratos_e_transacoes(com_consentimento, repos):
    _enviar(com_consentimento, _carla())
    assert com_consentimento.delete("/eu/dados").status_code == 204
    for repo in repos:
        assert repo.dados == {}, type(repo).__name__


def test_rotas_validam_entrada_e_sessao(autenticado):
    invalido = {"Authorization": "Bearer inventado"}
    assert autenticado.get("/raio-x?mes=2026-10", headers=invalido).status_code == 401
    arquivo = {"arquivo": ("a.csv", b"", "text/csv")}
    assert autenticado.post("/extratos", files=arquivo, headers=invalido).status_code == 401
    assert autenticado.get("/raio-x?mes=2026-13").status_code == 422
    assert autenticado.get("/raio-x").status_code == 422
    assert autenticado.get("/transacoes?categoria=NADA").status_code == 422
    assert autenticado.get("/transacoes?por_pagina=201").status_code == 422
    r = autenticado.patch("/transacoes/00000000-0000-0000-0000-000000000001/categoria", json={"categoria": "LAZER"})
    assert r.status_code == 404


def test_contrato_documenta_os_erros_do_raio_x():
    caminhos = json.loads(gerar())["paths"]
    assert {"401", "403", "413"} <= set(caminhos["/extratos"]["post"]["responses"])
    assert "404" in caminhos["/extratos/{extrato_id}"]["get"]["responses"]
    assert "404" in caminhos["/transacoes/{transacao_id}/categoria"]["patch"]["responses"]
    assert "501" not in caminhos["/raio-x"]["get"]["responses"], "o Raio-X já está implementado"


@pytest.mark.parametrize(
    ("descricao", "valor", "esperado"),
    [
        ("ENCARGOS ROTATIVO + IOF CARTAO", -34218, True),
        ("JUROS E IOF CHEQUE ESPECIAL", -2370, True),
        ("MULTA E JUROS MORA CONTA ATRASADA", -3056, True),
        ("Tarifa pacote de serviços", -3990, True),
        ("ANUIDADE CARTÃO 03/12", -1500, True),
        ("PAGAMENTO MINIMO FATURA CARTAO ROTATIVO", -43370, False),
        ("PARCELA EMPRESTIMO PESSOAL 07/24", -48000, False),
        ("MULTA DE TRANSITO DETRAN", -19500, False),
        ("COMPRA LOJA 3X SEM JUROS", -9000, False),
        ("TARIFA ONIBUS BILHETE", -500, False),
        ("ESTORNO IOF", 120, False),
    ],
)
def test_encargo_e_reconhecido_pela_descricao(descricao, valor, esperado):
    assert e_encargo(_transacao(descricao, valor)) is esperado


def test_aposta_reconhecida_pelo_detector_nao_vira_outra_categoria(com_consentimento):
    csv = (
        b"data;valor;descricao\n"
        b"05/10/2026;-120,00;PIX ENVIADO BET.BR APOSTAS\n"
        b"06/10/2026;-240,00;MERCADINHO DO BAIRRO\n"
        b"07/10/2026;150,00;PREMIO RECEBIDO BET.BR\n"
    )
    _enviar(com_consentimento, csv)

    itens = com_consentimento.get("/transacoes").json()["itens"]
    por_descricao = {t["descricao_mascarada"]: t for t in itens}
    from pandora_api.adaptadores.deteccao.apostas import DetectorSpa

    aposta = por_descricao["PIX ENVIADO BET.BR APOSTAS"]
    assert (aposta["categoria"], aposta["essencial"], aposta["versao_modelo"], aposta["origem_categoria"]) == (
        "APOSTAS_BETS", False, DetectorSpa.versao_modelo, "modelo",
    )
    assert aposta["versao_modelo"].startswith("apostas-")
    assert aposta["confianca_categoria"] is None
    # Só a saída muda: o prêmio recebido continua como o modelo classificou, e o mercado também.
    assert por_descricao["PREMIO RECEBIDO BET.BR"]["categoria"] != "APOSTAS_BETS"
    assert por_descricao["MERCADINHO DO BAIRRO"]["categoria"] != "APOSTAS_BETS"
    raio_x = com_consentimento.get("/raio-x?mes=2026-10").json()
    gastos = {g["categoria"]: g["total_centavos"] for g in raio_x["gastos"]}
    assert gastos["APOSTAS_BETS"] == 12_000


# --- PDF com texto num layout que a leitura de texto não conhece ----------------------------------------------

SEM_LAYOUT = Path(__file__).resolve().parents[3] / "workers/ingestion/tests/fixtures/sem_layout.pdf"


def test_pdf_de_layout_desconhecido_tenta_a_leitura_por_imagem(com_consentimento, ocr, agendador):
    from falsos import OcrFalso  # noqa: F401  (a fixture `ocr` é uma OcrFalso)

    from pandora_api.dominio.transacao import TransacaoLida
    from pandora_api.portas.ingestao import LeituraExtrato

    momento = datetime(2026, 11, 3, tzinfo=FUSO_DA_PESSOA)
    ocr.leitura = LeituraExtrato((TransacaoLida("principal", momento, -1000, FormaPagamento.PIX, "PIX ***"),))
    r = _enviar(com_consentimento, SEM_LAYOUT.read_bytes(), "extrato.pdf")
    assert r.status_code == 202 and r.json()["status"] == "processando"
    agendador.rodar()
    extrato = com_consentimento.get(f"/extratos/{r.json()['id']}").json()
    assert extrato["status"] == "concluido" and extrato["transacoes_importadas"] == 1 and ocr.chamadas == 1


def test_leitura_por_imagem_que_tambem_falha_mantem_o_motivo_do_texto(com_consentimento, ocr, agendador):
    from pandora_api.dominio.erros import ArquivoIlegivel

    ocr.erro = ArquivoIlegivel("A imagem não tem lançamentos.")
    r = _enviar(com_consentimento, SEM_LAYOUT.read_bytes(), "extrato.pdf")
    agendador.rodar()
    extrato = com_consentimento.get(f"/extratos/{r.json()['id']}").json()
    assert extrato["status"] == "falhou"
    aviso = extrato["avisos"][0]
    assert "Não reconhecemos o layout" in aviso and "A imagem não tem lançamentos." in aviso


def _transacao_modelo(
    descricao: str,
    valor: int,
    categoria: Categoria = Categoria.LAZER,
    confianca: float | None = 0.65,
    origem: OrigemCategoria = OrigemCategoria.MODELO,
    dia: int = 10,
) -> Transacao:
    momento = datetime(2026, 10, dia, 9, tzinfo=FUSO_DA_PESSOA)
    return Transacao(
        uuid4(), "conta", momento, valor, FormaPagamento.PIX, descricao, None,
        categoria, origem, confianca, "lightgbm-teste", False,
    )


def test_listar_para_revisar_filtra_modelo_com_confianca_abaixo_do_limiar(conteiner, repos):
    transacoes_repo = repos[4]
    usuario_id = uuid4()
    aposta = _transacao_modelo("PIX BET", -5000, Categoria.APOSTAS_BETS, confianca=None, dia=5)
    alta = _transacao_modelo("MERCADO", -12000, Categoria.ALIMENTACAO, confianca=0.90, dia=6)
    media = _transacao_modelo("LOJA X", -8000, Categoria.LAZER, confianca=0.89, dia=7)
    baixa = _transacao_modelo("PIX FULANO", -3000, Categoria.TRANSFERENCIA, confianca=0.40, dia=8)
    pessoa = _transacao_modelo(
        "PADARIA", -1500, Categoria.ALIMENTACAO, confianca=None, origem=OrigemCategoria.PESSOA, dia=9
    )
    transacoes_repo.adicionar(usuario_id, [aposta, alta, media, baixa, pessoa])

    itens, total = conteiner.transacoes.listar(usuario_id, None, None, 1, 50, para_revisar=True)
    assert total == 2
    assert [t.id for t in itens] == [baixa.id, media.id]

    itens_baixo, total_baixo = conteiner.transacoes.listar(usuario_id, None, None, 1, 50, confianca_abaixo_de=0.5)
    assert total_baixo == 1
    assert [t.id for t in itens_baixo] == [baixa.id]


def test_http_listar_para_revisar_e_validacao_confianca(com_consentimento, repos):
    usuario_id = next(iter(repos[0].dados))
    transacoes_repo = repos[4]
    aposta = _transacao_modelo("PIX BET", -5000, Categoria.APOSTAS_BETS, confianca=None, dia=5)
    alta = _transacao_modelo("MERCADO", -12000, Categoria.ALIMENTACAO, confianca=0.90, dia=6)
    media = _transacao_modelo("LOJA X", -8000, Categoria.LAZER, confianca=0.89, dia=7)
    baixa = _transacao_modelo("PIX FULANO", -3000, Categoria.TRANSFERENCIA, confianca=0.40, dia=8)
    pessoa = _transacao_modelo(
        "PADARIA", -1500, Categoria.ALIMENTACAO, confianca=None, origem=OrigemCategoria.PESSOA, dia=9
    )
    transacoes_repo.adicionar(usuario_id, [aposta, alta, media, baixa, pessoa])

    r_revisar = com_consentimento.get("/transacoes?para_revisar=true")
    assert r_revisar.status_code == 200
    assert r_revisar.json()["total"] == 2
    assert [t["id"] for t in r_revisar.json()["itens"]] == [str(baixa.id), str(media.id)]

    r_limiar = com_consentimento.get("/transacoes?confianca_abaixo_de=0.5")
    assert r_limiar.status_code == 200
    assert r_limiar.json()["total"] == 1
    assert [t["id"] for t in r_limiar.json()["itens"]] == [str(baixa.id)]

    assert com_consentimento.get("/transacoes?confianca_abaixo_de=0").status_code == 422
    assert com_consentimento.get("/transacoes?confianca_abaixo_de=1.5").status_code == 422


def test_config_valida_limiar_confianca_revisao(monkeypatch):
    from pandora_api.config import Config

    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://u:p@localhost:5432/db")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "/tmp/modelo.joblib")
    monkeypatch.delenv("PANDORA_LIMIAR_CONFIANCA_REVISAO", raising=False)
    assert Config.do_ambiente().limiar_confianca_revisao == 0.9

    monkeypatch.setenv("PANDORA_LIMIAR_CONFIANCA_REVISAO", "0.85")
    assert Config.do_ambiente().limiar_confianca_revisao == 0.85

    for invalido in ("0", "-0.1", "1.1", "abc"):
        monkeypatch.setenv("PANDORA_LIMIAR_CONFIANCA_REVISAO", invalido)
        with pytest.raises(RuntimeError, match="PANDORA_LIMIAR_CONFIANCA_REVISAO"):
            Config.do_ambiente()


def test_confirmar_mesma_categoria_vira_pessoa_e_sai_da_revisao(com_consentimento, conteiner, repos):
    usuario_id = next(iter(repos[0].dados))
    transacoes_repo = repos[4]
    t1 = _transacao_modelo("PADARIA CENTRAL", -2500, Categoria.ALIMENTACAO, confianca=0.72, dia=10)
    t2 = _transacao_modelo("RESTAURANTE", -4500, Categoria.ALIMENTACAO, confianca=0.68, dia=11)
    transacoes_repo.adicionar(usuario_id, [t1, t2])

    confirmada = conteiner.transacoes.corrigir_categoria(usuario_id, t1.id, Categoria.ALIMENTACAO)
    assert confirmada.origem_categoria == OrigemCategoria.PESSOA
    assert confirmada.confianca_categoria is None

    r = com_consentimento.patch(f"/transacoes/{t2.id}/categoria", json={"categoria": "ALIMENTACAO"})
    assert r.status_code == 200
    saida = TransacaoSaida.model_validate(r.json())
    assert saida.origem_categoria == OrigemCategoria.PESSOA
    assert saida.confianca_categoria is None

    pendentes, total = conteiner.transacoes.listar(usuario_id, None, None, 1, 50, para_revisar=True)
    assert (pendentes, total) == ([], 0)


def test_corrigir_categoria_propaga_para_repetidas_de_modelo_sem_tocar_em_pessoa(conteiner, repos):
    transacoes_repo = repos[4]
    usuario_id = uuid4()
    p1 = _transacao_modelo("LOJA CENTRO PARC 1/4", -10000, Categoria.COMPRAS_IMPULSO, confianca=0.60, dia=5)
    p2 = _transacao_modelo("LOJA CENTRO PARC 2/4", -10000, Categoria.LAZER, confianca=0.70, dia=6)
    p3_pessoa = _transacao_modelo(
        "LOJA CENTRO PARC 3/4", -10000, Categoria.EDUCACAO, confianca=None, origem=OrigemCategoria.PESSOA, dia=7
    )
    entrada = _transacao_modelo("LOJA CENTRO", 10000, Categoria.TRANSFERENCIA, confianca=0.60, dia=8)
    aposta = _transacao_modelo("LOJA CENTRO PARC 4/4", -10000, Categoria.APOSTAS_BETS, confianca=None, dia=9)
    outra_modelo = _transacao_modelo("OUTRA LOJA", -5000, Categoria.LAZER, confianca=0.55, dia=10)
    outra_repetida = _transacao_modelo("OUTRA LOJA", -5000, Categoria.LAZER, confianca=0.55, dia=11)
    transacoes_repo.adicionar(usuario_id, [p1, p2, p3_pessoa, entrada, aposta, outra_modelo, outra_repetida])

    corrigida = conteiner.transacoes.corrigir_categoria(usuario_id, p1.id, Categoria.MORADIA)
    assert (corrigida.categoria, corrigida.origem_categoria, corrigida.confianca_categoria, corrigida.essencial) == (
        Categoria.MORADIA, OrigemCategoria.PESSOA, None, True
    )
    p2_atual = transacoes_repo.por_id(usuario_id, p2.id)
    assert (p2_atual.categoria, p2_atual.origem_categoria, p2_atual.confianca_categoria, p2_atual.essencial) == (
        Categoria.MORADIA, OrigemCategoria.PESSOA, None, True
    )
    assert transacoes_repo.por_id(usuario_id, p3_pessoa.id).categoria == Categoria.EDUCACAO
    assert transacoes_repo.por_id(usuario_id, entrada.id).origem_categoria == OrigemCategoria.MODELO
    assert transacoes_repo.por_id(usuario_id, aposta.id).categoria == Categoria.APOSTAS_BETS

    # Categorias em NUNCA_APRENDIDAS não propagam para outras transações.
    conteiner.transacoes.corrigir_categoria(usuario_id, outra_modelo.id, Categoria.APOSTAS_BETS)
    assert transacoes_repo.por_id(usuario_id, outra_repetida.id).categoria == Categoria.LAZER
    assert transacoes_repo.por_id(usuario_id, outra_repetida.id).origem_categoria == OrigemCategoria.MODELO


def test_corrigir_categoria_nao_propaga_descricao_mascarada_com_asteriscos(conteiner, repos):
    transacoes_repo = repos[4]
    usuario_id = uuid4()
    pix1 = _transacao_modelo(
        "Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS",
        -10000,
        Categoria.TRANSFERENCIA,
        confianca=0.55,
        dia=5,
    )
    pix2 = _transacao_modelo(
        "Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS",
        -25000,
        Categoria.TRANSFERENCIA,
        confianca=0.60,
        dia=6,
    )
    transacoes_repo.adicionar(usuario_id, [pix1, pix2])

    corrigida = conteiner.transacoes.corrigir_categoria(usuario_id, pix1.id, Categoria.ALIMENTACAO)
    assert (corrigida.categoria, corrigida.origem_categoria) == (Categoria.ALIMENTACAO, OrigemCategoria.PESSOA)
    pix2_atual = transacoes_repo.por_id(usuario_id, pix2.id)
    assert (pix2_atual.categoria, pix2_atual.origem_categoria) == (Categoria.TRANSFERENCIA, OrigemCategoria.MODELO)


def test_para_revisar_e_propagacao_isolados_por_usuario(conteiner, repos):
    transacoes_repo = repos[4]
    ana, diego = uuid4(), uuid4()
    ana_1 = _transacao_modelo("PADARIA DO BAIRRO", -2000, Categoria.LAZER, confianca=0.60, dia=5)
    ana_2 = _transacao_modelo("PADARIA DO BAIRRO", -3000, Categoria.LAZER, confianca=0.75, dia=6)
    diego_1 = _transacao_modelo("PADARIA DO BAIRRO", -2000, Categoria.LAZER, confianca=0.50, dia=7)
    transacoes_repo.adicionar(ana, [ana_1, ana_2])
    transacoes_repo.adicionar(diego, [diego_1])

    itens_ana, total_ana = conteiner.transacoes.listar(ana, None, None, 1, 50, para_revisar=True)
    assert total_ana == 2 and {t.id for t in itens_ana} == {ana_1.id, ana_2.id}

    itens_diego, total_diego = conteiner.transacoes.listar(diego, None, None, 1, 50, para_revisar=True)
    assert total_diego == 1 and [t.id for t in itens_diego] == [diego_1.id]

    conteiner.transacoes.corrigir_categoria(ana, ana_1.id, Categoria.ALIMENTACAO)
    assert transacoes_repo.por_id(ana, ana_2.id).categoria == Categoria.ALIMENTACAO
    assert transacoes_repo.por_id(ana, ana_2.id).origem_categoria == OrigemCategoria.PESSOA

    diego_atual = transacoes_repo.por_id(diego, diego_1.id)
    assert diego_atual.categoria == Categoria.LAZER
    assert diego_atual.origem_categoria == OrigemCategoria.MODELO
