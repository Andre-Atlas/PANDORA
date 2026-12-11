"""Extratos com cabeçalho depois de linhas de apresentação, valor em colunas de crédito e débito, e planilha XLSX.

Todos os nomes e valores são fictícios.
"""
import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.importador import ler

COM_APRESENTACAO = """Banco Fictício S.A.
Agência: 0001 Conta: 12345-6
Período: 01/10/2026 a 31/10/2026

Data;Histórico;Valor (R$);Saldo (R$)
01/10/2026;PIX RECEBIDO MARIA SOUZA;1.200,00;1.200,00
03/10/2026;COMPRA CARTAO MERCADO BOM PRECO;-85,40;1.114,60
""".encode("cp1252")

CREDITO_E_DEBITO = """Data Lançamento,Descrição,Crédito,Débito
01/10/2026,SALARIO EMPRESA FICTICIA,"2.500,00",
02/10/2026,CONTA DE LUZ,,"180,35"
03/10/2026,TARIFA,,
"""


def test_cabecalho_depois_da_apresentacao_do_banco():
    leitura = ler("extrato.csv", COM_APRESENTACAO)
    assert [t.valor_centavos for t in leitura.transacoes] == [120000, -8540]
    assert leitura.transacoes[1].data_hora.date() == date(2026, 10, 3)


def test_valor_em_colunas_de_credito_e_debito():
    leitura = ler("extrato.csv", CREDITO_E_DEBITO.encode())
    assert [t.valor_centavos for t in leitura.transacoes] == [250000, -18035]
    assert leitura.avisos == ("Linha 4: valor vazio.",)


def test_sem_colunas_reconheciveis_pede_o_ofx():
    with pytest.raises(ArquivoIlegivel, match="OFX"):
        ler("extrato.csv", b"nome;idade\nana;30\n")


def _planilha(linhas) -> bytes:
    livro = Workbook()
    aba = livro.active
    for linha in linhas:
        aba.append(linha)
    saida = io.BytesIO()
    livro.save(saida)
    return saida.getvalue()


def test_planilha_xlsx_com_datas_e_numeros_de_verdade():
    conteudo = _planilha([
        ["Extrato de conta corrente"],
        [],
        ["Data", "Descrição", "Valor"],
        [datetime(2026, 10, 1), "PIX RECEBIDO MARIA SOUZA", 1200.0],
        [datetime(2026, 10, 3, 14, 30), "MERCADO BOM PRECO", -85.4],
        [date(2026, 10, 4), "PADARIA", -12.3],
    ])
    leitura = ler("extrato.xlsx", conteudo)
    assert [t.valor_centavos for t in leitura.transacoes] == [120000, -8540, -1230]
    assert leitura.transacoes[1].data_hora.hour == 14


def test_planilha_sem_extrato():
    with pytest.raises(ArquivoIlegivel):
        ler("extrato.xlsx", _planilha([["nome", "idade"], ["ana", 30]]))
