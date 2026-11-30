from pandora_ml.classificador.features import SEM_MCC, aumentar, normalizar_descricao, quadro

TX = {
    "description_masked": "Pag*Supermercado São João 0412",
    "mcc": "5411",
    "amount": -82.5,
    "payment_method": "PIX",
    "posted_at": "2026-10-05T00:00:00",
}


def test_descricao_sem_acento_numero_e_pontuacao():
    assert normalizar_descricao(TX["description_masked"]) == "PAG SUPERMERCADO SAO JOAO"


def test_quadro_marca_saida_e_falta_de_horario():
    linha = quadro([TX]).iloc[0]
    assert linha["saida"] == 1.0 and linha["sem_hora"] == 1.0 and linha["valor"] == -82.5


def test_horario_com_fuso_vira_horario_de_brasilia():
    linha = quadro([{**TX, "posted_at": "2026-10-05T02:30:00+00:00"}]).iloc[0]
    assert linha["hora"] == 23.0 and linha["sem_hora"] == 0.0


def test_mcc_ausente_ou_invalido_vira_sem_mcc():
    assert list(quadro([{**TX, "mcc": None}, {**TX, "mcc": "abc"}, {**TX, "mcc": "742"}])["mcc"]) == [
        SEM_MCC,
        SEM_MCC,
        "0742",
    ]


def test_aumento_repete_cada_linha_sem_mcc():
    original = quadro([TX, TX])
    aumentado, origem = aumentar(original, 42)
    assert len(aumentado) == 4 and list(origem) == [0, 1, 0, 1]
    assert list(aumentado["mcc"]) == ["5411", "5411", SEM_MCC, SEM_MCC]
    assert list(original["mcc"]) == ["5411", "5411"]
