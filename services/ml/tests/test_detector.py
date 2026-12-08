
import pytest

from pandora_ml.apostas.detector import detectar_aposta


def test_mcc_7995_identifica_aposta():
    resultado = detectar_aposta(
        mcc=7995,
        descricao="COMPRA ONLINE",
        operadoras=[]
    )

    assert resultado["is_bet"] is True
    assert any(e["tipo"] == "mcc" for e in resultado["evidencias"])


def test_nome_da_operadora_identifica_aposta():
    resultado = detectar_aposta(
        mcc=5999,
        descricao="PAGAMENTO BETANO",
        operadoras=["Betano"]
    )

    assert resultado["is_bet"] is True
    assert any(e["tipo"] == "operadora" for e in resultado["evidencias"])


def test_descricao_sem_evidencias_nao_identifica_aposta():
    resultado = detectar_aposta(
        mcc=5999,
        descricao="COMPRA DE ROUPAS",
        operadoras=["Betano"]
    )

    assert resultado["is_bet"] is False
    assert resultado["evidencias"] == []


def test_mcc_pode_ser_string():
    resultado = detectar_aposta(
        mcc="7995",
        descricao="PAGAMENTO",
        operadoras=[]
    )

    assert resultado["is_bet"] is True
    
def test_normaliza_acentos_e_pontuacao():
    resultado = detectar_aposta(
        mcc=5999,
        descricao="PAGAMENTO BETÁNO*ONLINE",
        operadoras=["Betano"]
    )

    assert resultado["is_bet"] is True
    assert resultado["evidencias"][0]["tipo"] == "operadora"

def test_detecta_marca_da_base_oficial():
    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA VAIDEBET",
    )

    assert resultado["is_bet"] is True

def test_nao_identifica_marca_dentro_de_outra_palavra():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"],
        }
    ]

    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA VAIDEBETARIA",
        operadoras=operadoras,
    )

    assert resultado["is_bet"] is False

def test_detecta_marca_secundaria_da_operadora():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET", "BETPIX365", "OBABET"],
            "dominios": [
                "vaidebet.bet.br",
                "betpix365.bet.br",
                "obabet.bet.br",
            ],
        }
    ]

    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA OBABET",
        operadoras=operadoras,
    )

    assert resultado["is_bet"] is True

def test_identifica_aposta_por_cnpj():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"],
        }
    ]

    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA ONLINE",
        cnpj="12345678000190",
        operadoras=operadoras,
    )

    assert resultado["is_bet"] is True

def test_identifica_aposta_por_dominio():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": [
                "vaidebet.bet.br",
                "obabet.bet.br",
            ],
        }
    ]

    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA ONLINE",
        dominio="vaidebet.bet.br",
        operadoras=operadoras,
    )

    assert resultado["is_bet"] is True
    assert any(
        evidencia["tipo"] == "dominio"
        for evidencia in resultado["evidencias"]
    )

def test_detector_retorna_status_de_autorizacao():
    operadoras = [
        {
            "nome": "Empresa Exemplo LTDA",
            "cnpj": "12.345.678/0001-90",
            "marca": "VAIDEBET",
            "marcas": ["VAIDEBET"],
            "dominios": ["vaidebet.bet.br"]
        }
    ]

    resultado = detectar_aposta(
        mcc="0000",
        descricao="COMPRA ONLINE",
        cnpj="12.345.678/0001-90",
        operadoras=operadoras
    )

    assert resultado["is_bet"] is True
    assert resultado["autorizacao"]["encontrada"] is True
    assert resultado["autorizacao"]["autorizada"] is True
    assert resultado["autorizacao"]["evidencia"] == "CNPJ exato"

def test_aposta_com_operadora_nao_encontrada_na_base():
    resultado = detectar_aposta(
        mcc="7995",
        descricao="COMPRA ONLINE",
        operadoras=[]
    )

    assert resultado["is_bet"] is True
    assert resultado["autorizacao"]["encontrada"] is False
    assert resultado["autorizacao"]["autorizada"] is None

@pytest.mark.parametrize(
    "descricao",
    [
        "SUPER MERCADO BOM PRECO",
        "PAGTO CONTA DE ENERGIA",
        "GOOGLE PLAY ASSINATURA",
        "PIX ENVIADO VERA LUCIA",
        "RECARGA FREE FIRE",
        "SORVETERIA ICE CREAM",
        "COMPRA BIG ATACADO",
        "ASSINATURA APP AI",
    ],
)
def test_marca_curta_ou_palavra_comum_sozinha_nao_e_aposta(descricao):
    assert detectar_aposta(mcc="5411", descricao=descricao)["is_bet"] is False


@pytest.mark.parametrize("descricao", ["PIX ENVIADO BRA.BET.BR", "PIX ICE BET", "DEPOSITO CASSINO PLAY"])
def test_marca_ambigua_com_outro_indicio_e_aposta(descricao):
    assert detectar_aposta(mcc="0000", descricao=descricao)["is_bet"] is True


def test_marca_ambigua_com_mcc_de_aposta_e_identificada():
    resultado = detectar_aposta(mcc="7995", descricao="PAGAMENTO KTO")

    assert any(e["tipo"] == "operadora" and e["valor"] == "KTO" for e in resultado["evidencias"])


def test_nome_curto_so_vale_exato():
    assert detectar_aposta(mcc="5734", descricao="LOJA GAMES ELETRONICOS")["is_bet"] is False
    assert detectar_aposta(mcc="5734", descricao="PIX 7GAMES")["is_bet"] is True


def test_conta_paga_em_loterica_nao_e_aposta():
    resultado = detectar_aposta(mcc="7995", descricao="PIX ENVIADO CASA LOTERICA CENTRAL PAGTO CONTA")

    assert resultado["is_bet"] is False


def test_endereco_bet_br_na_descricao_e_aposta_mesmo_sem_a_operadora_na_lista():
    resultado = detectar_aposta(mcc="7801", descricao="PIX ENVIADO OPERADORA QUALQUER.BET.BR", operadoras=[])

    assert resultado["is_bet"] is True


@pytest.mark.parametrize(
    "descricao",
    [
        "PAGBET*LUCKYNOVA",
        "BETX PAG",
        "PIX ENVIADO REDBETPLUS.COM",
        "PIX ENVIADO PIXSORTE.COM",
        "PAG*ARENABETS",
        "PIX ENVIADO JOGAMAIS777.COM",
    ],
)
def test_nome_no_formato_de_casa_de_aposta_fora_da_lista_e_reconhecido(descricao):
    resultado = detectar_aposta(5999, descricao, operadoras=[])

    assert resultado["is_bet"] is True
    assert any(e["tipo"] == "padrao_de_nome" for e in resultado["evidencias"])


@pytest.mark.parametrize(
    "descricao",
    [
        "PIX ENVIADO OFICINA DO BETO",
        "PIX ENVIADO SALAO ELIZABETE ESTETICA",
        "PIX ENVIADO CONFECCOES BETANIA",
        "COMPRA DEBITO BETEL PAPELARIA",
        "PIX ENVIADO CASA LOTERICA SORTE GRANDE CONTA LUZ",
        "COMPRA DEBITO STORE JOGOS DIGITAIS",
    ],
)
def test_nome_proprio_e_compra_comum_nao_viram_aposta(descricao):
    assert detectar_aposta(5999, descricao, operadoras=[])["is_bet"] is False


@pytest.mark.parametrize(
    "descricao",
    [
        "PIX ENVIADO KAIZEN GAMI",
        "PIX ENVIADO KAIZEN GAMIN",
        "PIX ENVIADO ANA GAMING",
        "Pix - Enviado ANA GAMING",
    ],
)
def test_nome_cortado_pelo_banco_ainda_e_reconhecido(descricao):
    resultado = detectar_aposta(5999, descricao)

    assert resultado["is_bet"] is True
    assert any(e["tipo"] in {"operadora", "apelido"} for e in resultado["evidencias"])


@pytest.mark.parametrize(
    "descricao",
    [
        "PIX ENVIADO KAIZEN",
        "PIX ENVIADO ANA",
        "PIX ENVIADO MARIA GAMING",
        "PIX ENVIADO ANA GA",
        "PIX ENVIADO ANA GAMIN",
        "PIX ENVIADO KAIZEN G",
    ],
)
def test_comeco_curto_ou_comum_nao_vira_aposta(descricao):
    assert detectar_aposta(5999, descricao)["is_bet"] is False


def test_versao_do_detector_cobre_o_arquivo_de_apelidos():
    from pandora_ml.apostas import versao

    assert any(a.name == "apelidos_intermediadores.json" for a in versao._ARQUIVOS)
    assert all(a.exists() for a in versao._ARQUIVOS)


@pytest.mark.parametrize(
    "mcc, descricao",
    [
        ("7991", "SESSENTA MINUTOS BETA"),  # atração turística (escape room): a "BETA" não é casa de aposta
        ("5999", "PIX ENVIADO BETA LABORATORIOS"),
        ("5999", "PIX ENVIADO IGREJA BETEL"),
        ("5999", "COMPRA DEBITO FARMACIA DIABETES"),
        ("5999", "PIX ENVIADO ALPHABET LTDA"),
        ("5999", "PIX ENVIADO SORBET GELATERIA"),
        ("5999", "COMPRA DEBITO CASA DO BINGO"),  # marca da lista que também é palavra do dia a dia
        ("5999", "PIX ENVIADO BINGO DA IGREJA"),
        ("5999", "COMPRA DEBITO PINNACLE ACADEMIA"),
        ("5999", "PIX ENVIADO HILLSIDE CONDOMINIO"),
    ],
)
def test_falsos_positivos_de_nome_nao_viram_aposta(mcc, descricao):
    assert detectar_aposta(mcc, descricao)["is_bet"] is False, descricao


@pytest.mark.parametrize(
    "mcc, descricao",
    [
        ("5999", "PIX ENVIADO BETANO"),
        ("5999", "PAG*SUPERBET"),
        ("5999", "BINGO BET ONLINE"),  # palavra comum com outro indício no texto
        ("7995", "COMPRA BINGO"),  # ... ou com MCC de jogo de azar
        ("5999", "PIX ENVIADO BETZ PAG"),
    ],
)
def test_apostas_de_verdade_continuam_sendo_pegas(mcc, descricao):
    assert detectar_aposta(mcc, descricao)["is_bet"] is True, descricao


def test_mcc_de_cassino_online_e_de_corrida_valem_como_7995():
    from pandora_ml.apostas.detector import detectar_aposta
    from pandora_ml.apostas.operadoras import carregar_operadoras

    operadoras = carregar_operadoras()
    assert detectar_aposta("7801", "LUCKYNOVA PAG", operadoras)["is_bet"]
    assert detectar_aposta("7802", "BETZOLA PAG", operadoras)["is_bet"]
    assert not detectar_aposta("5411", "LUCKYNOVA PAG", operadoras)["is_bet"]
