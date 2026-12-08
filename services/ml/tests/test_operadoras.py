import json
from datetime import date

import pytest

from pandora_ml.apostas.detector import detectar_aposta
from pandora_ml.apostas.operadoras import (
    buscar_operadora_por_nome,
    carregar_apelidos_e_intermediadores,
    carregar_operadoras,
    metadados_operadoras,
    verificar_operadora_autorizada,
)
from pandora_ml.cli import main


def test_carregar_operadoras():
    operadoras = carregar_operadoras()

    assert len(operadoras) > 0


def test_operadora_possui_cnpj():
    operadoras = carregar_operadoras()

    for operadora in operadoras:
        assert operadora["cnpj"]


def test_operadora_possui_marca():
    operadoras = carregar_operadoras()

    bpx = next(
        op for op in operadoras
        if op["nome"] == "BPX BETS SPORTS GROUP LTDA"
    )

    assert "VAIDEBET" in bpx["marcas"]
    assert "BETPIX365" in bpx["marcas"]
    assert "OBABET" in bpx["marcas"]


def test_operadora_possui_dominio():
    operadoras = carregar_operadoras()

    bpx = next(
        op for op in operadoras
        if op["nome"] == "BPX BETS SPORTS GROUP LTDA"
    )

    assert "vaidebet.bet.br" in bpx["dominios"]


def test_verifica_operadora_autorizada_por_cnpj():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"]
        }
    ]

    resultado = verificar_operadora_autorizada(
        cnpj="12.345.678/0001-90",
        operadoras=operadoras
    )

    assert resultado["encontrada"] is True
    assert resultado["autorizada"] is True
    assert resultado["evidencia"] == "CNPJ exato"


def test_operadora_nao_encontrada_na_base():
    resultado = verificar_operadora_autorizada(
        nome="EMPRESA DESCONHECIDA",
        operadoras=[]
    )

    assert resultado["encontrada"] is False
    assert resultado["autorizada"] is None


def test_verifica_operadora_autorizada_por_dominio():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"]
        }
    ]

    resultado = verificar_operadora_autorizada(
        dominio="https://www.vaidebet.bet.br",
        operadoras=operadoras
    )

    assert resultado["encontrada"] is True
    assert resultado["autorizada"] is True
    assert resultado["evidencia"] == "Domínio exato"


def test_verifica_operadora_autorizada_por_nome():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"]
        }
    ]

    resultado = verificar_operadora_autorizada(
        nome="VAIDEBET",
        operadoras=operadoras
    )

    assert resultado["encontrada"] is True
    assert resultado["autorizada"] is True
    assert resultado["evidencia"] == "Nome ou marca exatos"


def test_metadados_operadoras_expoe_data_e_fonte():
    meta = metadados_operadoras()
    operadoras = carregar_operadoras()

    assert date.fromisoformat(meta["data_versao"])
    assert "SPA/MF" in meta["fonte"]
    assert len(meta["historico"]) >= 1
    assert operadoras.data_versao == meta["data_versao"]
    assert operadoras.fonte == meta["fonte"]
    assert operadoras.metadados["total_operadoras"] == len(operadoras)


def test_tabela_apelidos_e_intermediadores_alinhada_com_csv():
    tabela = carregar_apelidos_e_intermediadores()
    operadoras = carregar_operadoras()

    assert "VAI DE BET" in tabela["apelidos"]
    assert any(item["nome"] == "PAYBROKERS" for item in tabela["intermediadores"])
    for apelido, marca in tabela["apelidos"].items():
        assert buscar_operadora_por_nome(marca, operadoras) is not None, (
            f"Apelido {apelido!r} aponta para marca ausente no CSV: {marca!r}"
        )


@pytest.mark.parametrize(
    ("descricao", "apelido_esperado", "marca_esperada"),
    [
        ("PIX ENVIADO VAI DE BET", "VAI DE BET", "VAIDEBET"),
        ("PIX ENVIADO LUVABET", "LUVABET", "LUVA.BET"),
        ("DEPOSITO CASSINOPIX", "CASSINOPIX", "CASSINO"),
    ],
)
def test_detector_reconhece_apelido_e_vincula_operadora_autorizada(
    descricao,
    apelido_esperado,
    marca_esperada,
):
    resultado = detectar_aposta(mcc="5999", descricao=descricao)

    assert resultado["is_bet"] is True
    assert any(
        e["tipo"] == "apelido"
        and e["valor"] == apelido_esperado
        and e["operadora"] == marca_esperada
        for e in resultado["evidencias"]
    )
    assert resultado["autorizacao"]["encontrada"] is True
    assert resultado["autorizacao"]["autorizada"] is True


def test_nao_falso_positivo_em_sigla_ou_apelido_ambiguo():
    assert detectar_aposta(mcc="5734", descricao="COMPRA NSX TECNOLOGIA")["is_bet"] is False
    assert detectar_aposta(
        mcc="5734",
        descricao="COMPRA ABC SUPERMERCADO",
        operadoras=[],
        apelidos={"ABC": "BETANO"},
        intermediadores=[],
    )["is_bet"] is False
    assert detectar_aposta(
        mcc="7995",
        descricao="COMPRA ABC",
        operadoras=[],
        apelidos={"ABC": "BETANO"},
        intermediadores=[],
    )["is_bet"] is True


def test_detector_reconhece_intermediador_de_pagamento_junto_de_outro_indicio():
    # MCC de jogo de azar ou BET/APOSTA no texto: com um segundo indício, o intermediador conta.
    resultado = detectar_aposta(mcc="7995", descricao="PIX ENVIADO PAYBROKERS EFX", operadoras=[])

    assert resultado["is_bet"] is True
    assert any(e["tipo"] == "intermediador" for e in resultado["evidencias"])

    resultado_alias = detectar_aposta(mcc="5999", descricao="DEPOSITO OKTOPAY APOSTA", operadoras=[])
    assert resultado_alias["is_bet"] is True
    assert any(e["tipo"] == "intermediador" for e in resultado_alias["evidencias"])


def test_intermediador_sozinho_nao_vira_aposta():
    # Carteiras e processadoras também recebem Pix de loja e de gente comum.
    for descricao in ("PIX ENVIADO PAYBROKERS EFX", "DEPOSITO OKTOPAY", "PIX ENVIADO ASTROPAY", "PIX ENVIADO ZRO BANK"):
        assert detectar_aposta(mcc="5999", descricao=descricao, operadoras=[])["is_bet"] is False, descricao


def test_cli_atualizar_operadoras_preserva_historico_e_cabecalho_limpo(tmp_path):
    destino = tmp_path / "operadoras_spa.csv"

    lista_v1 = tmp_path / "lista_v1.csv"
    lista_v1.write_text(
        "Empresas autorizadas;;;;;;;;;;;;;;\n"
        ";PORTARIA;DENOMINAÇÃO SOCIAL;CNPJ;MARCAS;DOMÍNIOS;REQUERIMENTO;;;;;;;;\n"
        "1;SPA/MF nº 100/2026;OPERADORA UM LTDA;11.111.111/0001-11;BETUM;betum.bet.br;0001/2026;;;;;;;;\n",
        encoding="utf-8",
    )

    main([
        "atualizar-operadoras",
        "--arquivo", str(lista_v1),
        "--data", "2026-05-01",
        "--fonte", "Portaria SPA/MF nº 100/2026",
        "--destino", str(destino),
    ])

    primeira_linha = destino.read_text(encoding="utf-8").splitlines()[0]
    assert not primeira_linha.startswith('"')
    assert ";;;" in primeira_linha

    ops_v1 = carregar_operadoras(destino)
    assert len(ops_v1) == 1
    assert ops_v1[0]["nome"] == "OPERADORA UM LTDA"
    assert ops_v1.data_versao == "2026-05-01"
    assert ops_v1.fonte == "Portaria SPA/MF nº 100/2026"

    lista_v2 = tmp_path / "lista_v2.json"
    lista_v2.write_text(
        "\ufeff" + json.dumps([
            {
                "nome": "OPERADORA DOIS LTDA",
                "cnpj": "22.222.222/0001-22",
                "marcas": ["BETDOIS", "BET2"],
                "dominios": None,
                "portaria": None,
                "requerimento": "0002/2026",
            }
        ]),
        encoding="utf-8",
    )

    main([
        "atualizar-operadoras",
        "--arquivo", str(lista_v2),
        "--data", "2026-06-01",
        "--fonte", "Portaria SPA/MF nº 200/2026",
        "--destino", str(destino),
    ])

    ops_v2 = carregar_operadoras(destino)
    assert len(ops_v2) == 1
    assert ops_v2[0]["nome"] == "OPERADORA DOIS LTDA"
    assert ops_v2[0]["marcas"] == ["BETDOIS", "BET2"]
    assert ops_v2[0]["dominios"] == []
    assert ops_v2.data_versao == "2026-06-01"
    assert ops_v2.fonte == "Portaria SPA/MF nº 200/2026"

    meta = metadados_operadoras(destino)
    assert len(meta["historico"]) == 2
    assert meta["historico"][0]["data_versao"] == "2026-05-01"
    assert meta["historico"][1]["data_versao"] == "2026-06-01"
    assert meta["historico"][1]["adicionadas"] == ["OPERADORA DOIS LTDA"]
    assert meta["historico"][1]["removidas"] == ["OPERADORA UM LTDA"]

    snapshot = tmp_path / meta["historico"][1]["snapshot_anterior"]
    assert snapshot.exists()
    ops_snapshot = carregar_operadoras(snapshot)
    assert ops_snapshot[0]["nome"] == "OPERADORA UM LTDA"


def test_cli_atualizar_operadoras_trata_erros(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["atualizar-operadoras", "--arquivo", str(tmp_path / "inexistente.csv")])
    assert exc_info.value.code == 1
    assert "Erro ao atualizar operadoras" in capsys.readouterr().err

    arquivo_vazio = tmp_path / "vazio.json"
    arquivo_vazio.write_text("{invalido", encoding="utf-8")
    with pytest.raises(SystemExit) as exc_info:
        main([
            "atualizar-operadoras",
            "--arquivo", str(arquivo_vazio),
            "--destino", str(tmp_path / "destino.csv"),
        ])
    assert exc_info.value.code == 1
    assert "Erro ao atualizar operadoras" in capsys.readouterr().err

    arquivo_valido = tmp_path / "valido.json"
    arquivo_valido.write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit) as exc_info:
        main([
            "atualizar-operadoras",
            "--arquivo", str(arquivo_valido),
            "--data", "data-invalida",
            "--destino", str(tmp_path / "destino.csv"),
        ])
    assert exc_info.value.code == 1
    assert "Erro ao atualizar operadoras" in capsys.readouterr().err
