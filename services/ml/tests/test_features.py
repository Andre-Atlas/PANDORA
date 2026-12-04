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


def test_pessoa_fisica_pelo_cpf_ou_pelo_nome_mascarado():
    from pandora_ml.classificador.features import pessoa_fisica

    assert pessoa_fisica("Transferência enviada pelo Pix - Fulana de Tal - •••.123.456-•• - NU PAGAMENTOS - IP")
    assert pessoa_fisica("PIX ENVIADO 123.456.789-09 FULANO")
    assert pessoa_fisica("Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS - IP (0260) *** ***")
    assert not pessoa_fisica("Transferência enviada pelo Pix - PET SHOP S A - 53.153.938/0001-08 - ITAÚ")
    assert not pessoa_fisica("PIX ENVIADO CONTATO 04")
    assert quadro([{**TX, "description_masked": "Pix - Ana - ***.111.222-**"}]).iloc[0]["pessoa_fisica"] == 1.0


def test_pix_do_gerador_ganha_copia_no_formato_dos_bancos():
    pix = [
        {**TX, "description_masked": "PIX ENVIADO CONTATO 04", "mcc": "4829"},
        {**TX, "description_masked": "PIX ENVIADO FARMACIA BEM ESTAR", "mcc": "5912"},
        {**TX, "description_masked": "COMPRA DEBITO PADARIA", "payment_method": "DEBIT_CARD"},
    ]
    aumentado, origem = aumentar(quadro(pix), 42)
    de_banco = aumentado.iloc[6:]
    assert list(origem[6:]) == [0, 1]
    assert list(de_banco["pessoa_fisica"]) == [1.0, 0.0]
    assert list(de_banco["mcc"]) == [SEM_MCC, SEM_MCC]
    pessoa, farmacia = de_banco["descricao"]
    assert pessoa.startswith("TRANSFERENCIA ENVIADA PELO PIX ") and "CONTATO" not in pessoa  # com ou sem nome
    assert farmacia.startswith("TRANSFERENCIA ENVIADA PELO PIX FARMACIA BEM ESTAR ")
    assert aumentar(quadro(pix), 42)[0].equals(aumentado)


def test_nome_antes_do_cpf_nao_entra_na_descricao():
    texto = "Transferência enviada pelo Pix - Fulana Souza - •••.123.456-•• - NU PAGAMENTOS - IP (0260) Agência: 1"
    assert quadro([{**TX, "description_masked": texto}]).iloc[0]["descricao"] == (
        "TRANSFERENCIA ENVIADA PELO PIX NU PAGAMENTOS IP AGENCIA"
    )
    loja = "Transferência enviada pelo Pix - PADARIA SOL - 11.444.777/0001-61 - ITAÚ"
    assert "PADARIA SOL" in quadro([{**TX, "description_masked": loja}]).iloc[0]["descricao"]
