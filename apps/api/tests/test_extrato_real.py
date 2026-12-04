"""Bateria de testes com extrato real (#154): a fixture anonimizada e o gabarito batem entre si e com o leitor.

As conferências de cada motor (ingestão, classificador, detectores, Raio-X, previsão, agente) ficam nas
issues #155 a #161 e usam esta mesma fixture. Aqui só se garante que a base delas é confiável.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pandora_api.adaptadores.ingestao.leitor import LeitorPandora

PASTA = Path(__file__).parent / "fixtures" / "extrato_real"
ARQUIVOS = sorted(p.name for p in PASTA.glob("nubank_*.csv"))
TIPOS = {"renda", "gasto", "transferencia", "investimento"}


def _gabarito() -> list[dict[str, str]]:
    with (PASTA / "gabarito.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _totais() -> dict[str, dict[str, str]]:
    with (PASTA / "gabarito_totais.csv").open(encoding="utf-8") as f:
        return {linha["mes"]: linha for linha in csv.DictReader(f)}


def _centavos(valor: str) -> int:
    return int(Decimal(valor) * 100)


def test_fixture_tem_os_cinco_meses():
    assert ARQUIVOS == [
        "nubank_2026-08.csv",
        "nubank_2026-09.csv",
        "nubank_2026-10.csv",
        "nubank_2026-11.csv",
        "nubank_2026-12_parcial.csv",
    ]


@pytest.mark.parametrize("arquivo", ARQUIVOS)
def test_gabarito_cobre_cada_linha_do_arquivo(arquivo):
    with (PASTA / arquivo).open(encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    esperadas = [g for g in _gabarito() if g["arquivo"] == arquivo]
    assert [(g["data"], g["valor"], g["identificador"]) for g in esperadas] == [
        (linha["Data"], linha["Valor"], linha["Identificador"]) for linha in linhas
    ]


@pytest.mark.parametrize("arquivo", ARQUIVOS)
def test_leitor_le_todas_as_linhas_com_data_e_valor_certos(arquivo):
    leitura = LeitorPandora().ler(arquivo, (PASTA / arquivo).read_bytes())
    esperadas = [g for g in _gabarito() if g["arquivo"] == arquivo]
    assert leitura.avisos == ()
    assert [(t.data_hora.date(), t.valor_centavos) for t in leitura.transacoes] == [
        (date(*reversed([int(p) for p in g["data"].split("/")])), _centavos(g["valor"])) for g in esperadas
    ]


def test_gabarito_so_usa_valores_conhecidos():
    for g in _gabarito():
        assert g["tipo"] in TIPOS
        assert g["aposta"] == g["golpe"] == "nao"
        assert g["confirmar"] in {"sim", "nao"}
        if g["categoria_esperada"]:
            assert g["categoria_esperada"] in g["categorias_aceitas"].split("|")
        assert (g["tipo"] == "renda") == (Decimal(g["valor"]) > 0 and g["categoria_esperada"] == "RENDA")


def test_pix_no_credito_vem_em_par_com_o_mesmo_identificador():
    por_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for g in _gabarito():
        por_id[g["identificador"]].append(g)
    pares = [linhas for linhas in por_id.values() if len(linhas) > 1]
    assert len(pares) == 7
    for entrada, saida in pares:
        assert _centavos(entrada["valor"]) == -_centavos(saida["valor"]) > 0
        # A saída é gasto quando vai para empresa e transferência quando vai para pessoa física.
        assert entrada["tipo"] == "transferencia" and saida["tipo"] in {"gasto", "transferencia"}


def test_totais_do_gabarito_fecham_com_as_linhas():
    somas: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for g in _gabarito():
        dia, mes, ano = g["data"].split("/")
        valor = _centavos(g["valor"])
        s = somas[f"{ano}-{mes}"]
        s["saldo_do_periodo"] += valor
        if g["tipo"] == "renda":
            s["renda"] += valor
        elif g["tipo"] == "gasto":
            s["gastos"] -= valor
        elif g["tipo"] == "investimento":
            s["investimento"] -= valor
        elif valor > 0:
            s["transf_entrada"] += valor
        else:
            s["transf_saida"] -= valor
    totais = _totais()
    assert set(totais) == set(somas)
    for mes, linha in totais.items():
        for campo in ("renda", "gastos", "investimento", "transf_entrada", "transf_saida", "saldo_do_periodo"):
            assert somas[mes][campo] == _centavos(linha[campo]), (mes, campo)
