"""Registro no MLflow: opcional, e só com números."""

from pandora_ml import rastreio


def test_achatar_pega_so_os_numeros_com_o_caminho_na_chave():
    relatorio = {
        "holdout": {"com_mcc": {"f1_macro_consumo": 0.98, "linhas": 10}, "personas": ["a", "b"]},
        "atinge": True,
        "erros": [{"descricao": "x"}],
    }
    assert rastreio.achatar(relatorio) == {
        "holdout.com_mcc.f1_macro_consumo": 0.98,
        "holdout.com_mcc.linhas": 10.0,
        "atinge": 1.0,
    }


def test_sem_uri_nada_e_registrado():
    with rastreio.run(None, "teste") as registro:
        assert registro is None
