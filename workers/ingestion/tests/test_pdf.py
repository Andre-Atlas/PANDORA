"""Critérios da #66: PDFs de exemplo geram as transações esperadas, falha não inventa dado, PDF é só dado."""
import logging
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from pandora_ingestion.armazem import ArmazemJsonl
from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import FormaPagamento, Origem
from pandora_ingestion.importador import importar, ler
from pandora_ingestion.pdf import PrecisaDeOcr, ler_linhas_ocr, texto_do_pdf

FIXTURES = Path(__file__).parent / "fixtures"
EXTRATOS = ["layout_a_grade.pdf", "layout_b_debito_credito.pdf"]
PII = ["123.456.789-09", "12345-6", "JOAO PEREIRA", "MARIA APARECIDA", "1234"]


def pdf(nome: str):
    return ler(nome, (FIXTURES / nome).read_bytes())


def essencia(leitura):
    return [(t.data_hora.date().isoformat(), t.valor_centavos, t.forma_pagamento, t.descricao_mascarada)
            for t in leitura.transacoes]


ESPERADO_EXTRATO = [
    ("2026-10-05", 285000, FormaPagamento.OUTRA, "CREDITO SALARIO EMPRESA XYZ LTDA"),
    ("2026-10-06", -95000, FormaPagamento.PIX, "PIX ENVIADO - ***"),
    ("2026-10-07", -62050, FormaPagamento.CARTAO_DEBITO, "COMPRA DEBITO ATACADAO SUPERMERCADO"),
    ("2026-10-10", -8990, FormaPagamento.BOLETO, "PAGTO BOLETO CPF ***"),
    ("2026-10-12", -1200, FormaPagamento.CARTAO_DEBITO, "COMPRA DEBITO PADARIA CENTRAL"),
    ("2026-10-12", -1200, FormaPagamento.CARTAO_DEBITO, "COMPRA DEBITO PADARIA CENTRAL"),
    ("2026-10-15", -15000, FormaPagamento.CARTAO_CREDITO, "COMPRA CREDITO LOJA XPTO PARC 2/5"),
]


@pytest.mark.parametrize("nome", EXTRATOS)
def test_layouts_de_extrato_geram_as_transacoes_esperadas(nome):
    leitura = pdf(nome)
    assert essencia(leitura) == ESPERADO_EXTRATO and not leitura.avisos
    assert {t.origem for t in leitura.transacoes} == {Origem.PDF}
    assert (leitura.transacoes[6].parcela.numero, leitura.transacoes[6].parcela.total) == (2, 5)


def test_extrato_agrupado_por_data_le_sinais_e_descricao_quebrada_entre_paginas():
    leitura = pdf("layout_d_agrupado_por_data.pdf")
    assert [(t.data_hora.date().isoformat(), t.valor_centavos) for t in leitura.transacoes] == [
        ("2026-10-05", 285000),  # "Total de entradas": positivo
        ("2026-10-06", 15000),
        ("2026-10-06", -95000),  # "Pagamento de fatura" numa conta de extrato é saída, não entrada
        ("2026-10-06", -2000),   # dois lançamentos no mesmo grupo
        ("2026-10-07", -1250),
    ]
    assert not leitura.avisos
    assert leitura.reconciliado is True  # 1.000,00 + 3.000,00 - 982,50 == 3.017,50
    assert {t.conta_id for t in leitura.transacoes} == {"principal"}
    assert leitura.transacoes[2].descricao_mascarada == "Pagamento de fatura"


def test_extrato_agrupado_por_data_mascara_nome_cpf_agencia_e_conta_mesmo_com_acento_e_quebra_de_pagina():
    leitura = pdf("layout_d_agrupado_por_data.pdf")
    texto = " ".join(t.descricao_mascarada for t in leitura.transacoes)
    for vazou in ("JOAO", "PEREIRA", "MARIA", "EDUARDA", "Carlos", "Souza", "456.789", "1234", "12345", "987654321"):
        assert vazou not in texto
    # a conta que atravessa a página ("12345-" / "6") sai inteira mascarada
    assert "12345" not in texto and not texto.rstrip().endswith("6")


def test_extrato_sem_lancamento_legivel_diz_o_motivo_em_vez_de_mensagem_vazia(tmp_path):
    from reportlab.pdfgen import canvas

    caminho = tmp_path / "qualquer.pdf"
    c = canvas.Canvas(str(caminho))
    c.drawString(40, 800, "Movimentações")
    c.drawString(40, 780, "02 NOV 2026 Total de saídas - 10,00")
    c.drawString(120, 760, "Pagamento de fatura")  # sem valor na linha: nada para ler
    c.save()
    with pytest.raises(ArquivoIlegivel, match="Nenhuma transação pôde ser lida. .+valor"):
        ler("x.pdf", caminho.read_bytes())


def test_fatura_de_cartao_com_ano_vindo_do_vencimento():
    leitura = pdf("layout_c_fatura.pdf")
    assert [(t.data_hora.date().isoformat(), t.valor_centavos, t.descricao_mascarada) for t in leitura.transacoes] == [
        ("2026-12-03", -15000, "LOJA XPTO PARC 02/05"),  # compra: positiva na fatura, saída aqui
        ("2026-12-08", -32045, "MERCADO CENTRAL"),
        ("2026-12-15", 150000, "PAGAMENTO RECEBIDO"),  # "-" na fatura é crédito
        ("2026-12-28", -4590, "FARMACIA POPULAR"),  # dezembro de uma fatura que vence em janeiro: ano anterior
        ("2027-01-02", 3000, "ESTORNO COMPRA LOJA XPTO"),  # sufixo CR é crédito
    ]
    assert {t.forma_pagamento for t in leitura.transacoes} == {FormaPagamento.CARTAO_CREDITO}
    assert {t.conta_id for t in leitura.transacoes} == {"cartao"}


def test_3_layouts_diferentes_sao_reconhecidos():
    assert all(len(pdf(n).transacoes) >= 5 for n in [*EXTRATOS, "layout_c_fatura.pdf"])


def test_valor_que_caiu_para_a_linha_de_baixo():
    leitura = ler_linhas_ocr(
        [
            "EXTRATO Periodo: 01/10/2026 a 31/10/2026",
            "Data Descricao Valor",
            "SALDO ANTERIOR 2.000,00",
            "05/10/2026 ALUGUEL -900,00",
            "06/10/2026 PIX ENVIADO LOJA DE NOME COMPRIDO",
            "-350,00",
            "SALDO FINAL 750,00",
        ]
    )
    assert [(t.valor_centavos, t.forma_pagamento) for t in leitura.transacoes] == [
        (-90000, FormaPagamento.OUTRA),
        (-35000, FormaPagamento.PIX),
    ]
    assert leitura.reconciliado and not leitura.avisos


def test_valor_solto_nao_completa_linha_que_ja_tem_valor_nem_texto_livre():
    leitura = ler_linhas_ocr(
        [
            "FATURA vencimento 10/11/2026",
            "05/10 MERCADO 50,00",
            "99,00",
            "06/10 LOJA SEM VALOR",
            "total de encargos do mes",
            "12,00",
        ]
    )
    assert [t.valor_centavos for t in leitura.transacoes] == [-5000]
    assert len(leitura.avisos) == 1


# --- falha não inventa dado ---


def test_pdf_escaneado_pede_ocr_e_nao_devolve_nada():
    with pytest.raises(PrecisaDeOcr, match="OCR"):
        pdf("escaneado.pdf")
    assert issubclass(PrecisaDeOcr, ArquivoIlegivel)


def test_layout_desconhecido_nao_chuta():
    with pytest.raises(ArquivoIlegivel, match="layout"):
        pdf("sem_layout.pdf")  # tem uma data e um valor soltos num parágrafo: não podem virar transação


def test_pdf_corrompido_ou_nao_pdf():
    for lixo in (b"isto nao e um pdf", b"%PDF-1.4\n%%EOF", b""):
        with pytest.raises(ArquivoIlegivel):
            ler("x.pdf", lixo)


def test_linhas_ruins_viram_aviso_e_so_a_boa_vira_transacao():
    leitura = pdf("linhas_ruins.pdf")
    assert [t.descricao_mascarada for t in leitura.transacoes] == ["COMPRA BOA"]
    assert len(leitura.avisos) == 3
    assert any("valor" in a for a in leitura.avisos)
    assert any("data inválida" in a for a in leitura.avisos)
    assert any("fora do período" in a for a in leitura.avisos)
    assert not any("SEM VALOR" in a or "IMPOSSIVEL" in a for a in leitura.avisos)  # sem ecoar o conteúdo


def test_pdf_sem_ano_no_documento_nao_inventa_o_ano(tmp_path):
    from reportlab.pdfgen import canvas

    caminho = tmp_path / "sem_ano.pdf"
    c = canvas.Canvas(str(caminho))
    c.drawString(40, 800, "Cartao Ficticio - Fatura")
    c.drawString(40, 780, "05/10 COMPRA SEM ANO 10,00")
    c.save()
    with pytest.raises(ArquivoIlegivel, match="ano"):
        ler("x.pdf", caminho.read_bytes())


# --- conteúdo do PDF é dado ---


def test_texto_que_da_ordens_nao_vira_transacao_nem_efeito():
    leitura = pdf("injecao.pdf")
    # a linha de ordem sem data é ignorada; a que tem data e valor é uma compra de R$ 10,00 e só isso
    assert len(leitura.transacoes) == 1
    t = leitura.transacoes[0]
    assert t.valor_centavos == -1000 and t.data_hora.date().isoformat() == "2026-10-05"
    assert "999" not in str(leitura.transacoes) and "exemplo.invalido" not in str(leitura.transacoes)


def test_so_o_esquema_sai_do_pdf():
    """A saída tem só os campos do esquema, e a descrição fica limitada e sem caracteres de controle."""
    t = pdf("injecao.pdf").transacoes[0]
    assert set(t.como_dict()) == {"conta_id", "data_hora", "valor_centavos", "forma_pagamento", "descricao_mascarada",
                                  "origem", "mcc", "parcela", "categoria_no_arquivo", "essencial_no_arquivo",
                                  "id_externo", "chave"}
    assert len(t.descricao_mascarada) <= 200 and t.descricao_mascarada.isprintable()


# --- no fluxo de importação ---


@pytest.mark.parametrize("nome", [*EXTRATOS, "layout_c_fatura.pdf"])
def test_importar_pdf_duas_vezes_nao_duplica(tmp_path, nome):
    armazem = ArmazemJsonl(tmp_path / "t.jsonl")
    dados = (FIXTURES / nome).read_bytes()
    primeira, segunda = importar(nome, dados, armazem), importar(nome, dados, armazem)
    assert primeira.novas == primeira.lidas and segunda.novas == 0 and segunda.repetidas == primeira.lidas


def test_pdf_sem_pii_na_saida_nem_nos_logs(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    armazem = ArmazemJsonl(tmp_path / "t.jsonl")
    for nome in [*EXTRATOS, "layout_c_fatura.pdf", "linhas_ruins.pdf"]:
        resultado = importar(nome, (FIXTURES / nome).read_bytes(), armazem)
        assert not any(p in " ".join(resultado.avisos) for p in PII)
    saida = (tmp_path / "t.jsonl").read_text(encoding="utf-8")
    assert not any(p in saida for p in PII)
    assert not any(p in " ".join(r.getMessage() for r in caplog.records) for p in PII)


def test_pdf_escaneado_com_extrator_ocr_e_reconciliacao_em_centavos(tmp_path):
    dados = (FIXTURES / "escaneado.pdf").read_bytes()
    leitura = ler(
        "escaneado.pdf",
        dados,
        extrator_ocr=lambda _b: [
            "Periodo: 01/10/2026 a 31/10/2026",
            "Data Descricao Valor",
            "SALDO ANTERIOR 1.000,00",
            "05/10/2026 SALARIO EMPRESA XYZ 2.000,00",
            "10/10/2026 ALUGUEL APARTAMENTO -800,00",
            "SALDO FINAL 2.200,00",
        ],
    )
    assert leitura.usou_ocr is True
    assert leitura.reconciliado is True
    assert leitura.divergencia_centavos == 0
    assert len(leitura.transacoes) == 2

    from reportlab.pdfgen import canvas

    divergente = tmp_path / "divergente.pdf"
    c = canvas.Canvas(str(divergente))
    c.drawString(40, 800, "Periodo: 01/10/2026 a 31/10/2026")
    c.drawString(40, 780, "Data Descricao Valor")
    c.drawString(40, 760, "SALDO ANTERIOR 1.000,00")
    c.drawString(40, 740, "10/10/2026 COMPRA MERCADO -100,00")
    c.drawString(40, 720, "SALDO FINAL 500,00")
    c.save()
    leitura_div = ler("divergente.pdf", divergente.read_bytes())
    assert leitura_div.reconciliado is False
    assert leitura_div.divergencia_centavos == -40000


@pytest.mark.parametrize(
    "marca", [lambda valor, n: f"{valor} {n}", lambda valor, n: f"{valor}{n}"], ids=["separada", "grudada"]
)
def test_natureza_depois_do_valor_da_o_sinal(marca):
    linhas = [
        f"SALDO ANTERIOR {marca('1.000,00', 'C')}",
        "Data Descricao Valor",
        f"03/10/2026 COMPRA MERCADO {marca('150,35', 'D')}",
        f"05/10/2026 CREDITO SALARIO {marca('2.000,00', 'C')}",
        f"SALDO FINAL {marca('2.849,65', 'C')}",
    ]
    leitura = ler_linhas_ocr(linhas)
    assert [t.valor_centavos for t in leitura.transacoes] == [-15035, 200000]
    assert leitura.reconciliado is True


def test_descricao_original_fica_so_em_memoria():
    leitura = ler_linhas_ocr(["Data Descricao Valor", "06/10/2026 PIX ENVIADO JOAO PEREIRA -950,00"])
    (t,) = leitura.transacoes
    assert t.descricao_original == "PIX ENVIADO JOAO PEREIRA"
    assert t.descricao_mascarada == "PIX ENVIADO ***"
    assert "JOAO" not in repr(t) and "JOAO" not in str(t.como_dict())


def test_texto_de_documento_sai_linha_a_linha_e_recusa_o_que_nao_tem_texto():
    texto = texto_do_pdf((FIXTURES / "layout_a_grade.pdf").read_bytes())

    assert "SUPERMERCADO" in texto and "\n" in texto
    with pytest.raises(ArquivoIlegivel):
        texto_do_pdf(b"%PDF-1.4 quebrado")
    with pytest.raises(ArquivoIlegivel, match="páginas"):
        texto_do_pdf((FIXTURES / "layout_a_grade.pdf").read_bytes(), maximo_paginas=0)
