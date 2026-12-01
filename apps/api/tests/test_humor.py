"""Diário de humor (RF15): registro, sugestão pela fala, comparação com a noite, consentimento e exclusão."""

from datetime import datetime
from uuid import uuid4

import pytest

from pandora_api.dominio.humor import (
    CausaDoHumor,
    RegistroDeHumor,
    comparar,
    sugerir_humor,
)
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 24


def em(dia: int, hora: int = 12, minuto: int = 0, mes: int = 11) -> datetime:
    return datetime(2026, mes, dia, hora, minuto, tzinfo=FUSO_DA_PESSOA)


def registro(dia, humor, hora=20, causa=None, usuario=None):
    return RegistroDeHumor(uuid4(), usuario or uuid4(), humor, em(dia, hora), causa=causa)


def lancamento(quando, valor=-5_000, categoria=Categoria.COMPRAS_IMPULSO, essencial=False, descricao="LOJA"):
    return Transacao(
        uuid4(), "conta", quando, valor, FormaPagamento.PIX, descricao, None, categoria, OrigemCategoria.MODELO, 0.9,
        "v", essencial,
    )


# --- Sugestão pela fala -------------------------------------------------------


@pytest.mark.parametrize(
    ("fala", "humor"),
    [
        ("Hoje foi péssimo.", 1),
        ("Estou muito cansada", 1),
        ("tô cansado demais", 1),
        ("o dia foi estressante", 2),
        ("não estou bem", 2),
        ("mais ou menos", 3),
        ("não foi um dia ruim", 3),
        ("estou bem", 4),
        ("estou bem melhor hoje", 4),
        ("foi um dia muito bom", 5),
        ("estou ótimo!", 5),
        ("estou bem cansado", 1),
        ("não dormi e estou cansado", 2),
        ("não me sinto bem", 2),
        ("acordei bem, mas o trabalho foi pesado", 2),
        ("bom dia, quero registrar", None),
        ("comprei pão", None),
        ("", None),
    ],
)
def test_sugestao_do_humor(fala, humor):
    assert sugerir_humor(fala)[0] == humor


@pytest.mark.parametrize(
    ("fala", "causa"),
    [
        ("meu chefe me deixou nervoso", CausaDoHumor.TRABALHO),
        ("preocupada com o boleto", CausaDoHumor.DINHEIRO),
        ("briguei com minha mãe", CausaDoHumor.FAMILIA),
        ("insônia de novo", CausaDoHumor.SAUDE),
        ("estou bem", None),
        # "Por conta da" é expressão: não é conta a pagar.
        ("triste por conta da chuva", None),
    ],
)
def test_sugestao_da_causa(fala, causa):
    assert sugerir_humor(fala)[1] == causa


# --- Comparação ---------------------------------------------------------------


def _cenario():
    """Dias 1 a 3 difíceis com compra à noite; dias 4 a 6 bons, sem compra à noite."""
    registros = [registro(d, 2, causa=CausaDoHumor.TRABALHO) for d in (1, 2, 3)]
    registros += [registro(d, 4) for d in (4, 5, 6)]
    transacoes = [
        lancamento(em(1, 10)),  # de dia: fora da janela, mas marca o começo do extrato
        lancamento(em(1, 22, 30), -6_000),
        lancamento(em(3, 0, 30), -3_000),  # madrugada do dia 3: noite do dia 2
        lancamento(em(3, 23), -9_000),
        lancamento(em(4, 23), -7_000, Categoria.ALIMENTACAO, essencial=True),
        lancamento(em(5, 14), -8_000),
        lancamento(em(9, 9)),  # fim do extrato
    ]
    return registros, transacoes


def test_compara_a_noite_dos_dias_dificeis_com_a_dos_outros():
    registros, transacoes = _cenario()

    c = comparar(registros, transacoes, lambda t: False).comparacao

    assert (c.dificeis.dias, c.dificeis.dias_com_gasto, c.dificeis.total_centavos) == (3, 3, 18_000)
    assert c.dificeis.media_centavos == 6_000
    assert (c.outros.dias, c.outros.dias_com_gasto, c.outros.total_centavos) == (3, 0, 0)
    assert (c.desde.day, c.ate.day) == (1, 6)
    assert c.causas == ((CausaDoHumor.TRABALHO, 3),)


def test_aposta_conta_mesmo_sem_ser_compra():
    registros, transacoes = _cenario()
    transacoes.append(lancamento(em(4, 22, 10), -1_000, Categoria.TRANSFERENCIA, descricao="BET"))

    c = comparar(registros, transacoes, lambda t: t.descricao_mascarada == "BET").comparacao

    assert c.outros.total_centavos == 1_000


def test_com_poucos_dias_de_um_lado_nao_compara():
    registros, transacoes = _cenario()

    situacao = comparar(registros[:5], transacoes, lambda t: False)

    assert situacao.comparacao is None
    assert (situacao.dias_dificeis, situacao.outros_dias) == (3, 2)


def test_dias_fora_do_extrato_e_o_ultimo_dia_dele_nao_entram():
    registros, transacoes = _cenario()
    registros += [registro(9, 1), registro(20, 1)]

    situacao = comparar(registros, transacoes, lambda t: False)

    assert situacao.dias_dificeis == 3


def test_extrato_sem_hora_nao_compara():
    registros, _ = _cenario()

    situacao = comparar(registros, [lancamento(em(d, 0)) for d in range(1, 10)], lambda t: False)

    assert (situacao.comparacao, situacao.dias_dificeis, situacao.outros_dias) == (None, 0, 0)


def test_o_pior_registro_do_dia_vale_e_a_madrugada_pertence_ao_dia_anterior():
    registros, transacoes = _cenario()
    registros.append(registro(5, 1, hora=2))  # 2h do dia 5: fala do dia 4

    situacao = comparar(registros, transacoes, lambda t: False)

    assert (situacao.dias_dificeis, situacao.outros_dias) == (4, 2)


# --- API ----------------------------------------------------------------------


def _consentir(cliente, finalidade="diario_de_humor"):
    r = cliente.post("/consentimentos", json={"finalidade": finalidade, "versao_termo": "2026-11"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_registrar_pede_consentimento_proprio(autenticado):
    _consentir(autenticado, "diagnostico_financeiro")

    r = autenticado.post("/diario", json={"humor": 2})

    assert r.status_code == 403 and "diario_de_humor" in r.json()["detail"]
    vazio = autenticado.get("/diario").json()
    assert (vazio["consentimento_ativo"], vazio["registros"], vazio["comparacao"]) == (False, [], None)


def test_registra_lista_e_apaga(autenticado, relogio):
    _consentir(autenticado)

    criado = autenticado.post("/diario", json={"humor": 2, "causa": "trabalho"})
    relogio.avancar(minutes=5)
    autenticado.post("/diario", json={"humor": 4, "origem": "voz"})

    assert criado.status_code == 201, criado.text
    lista = autenticado.get("/diario").json()
    assert [(r["humor"], r["causa"], r["origem"]) for r in lista["registros"]] == [
        (4, None, "voz"),
        (2, "trabalho", "toque"),
    ]
    assert lista["falta_autorizar_extratos"] is True

    assert autenticado.delete(f"/diario/{criado.json()['id']}").status_code == 204
    assert autenticado.delete(f"/diario/{criado.json()['id']}").status_code == 404
    assert len(autenticado.get("/diario").json()["registros"]) == 1
    assert autenticado.delete("/diario").status_code == 204
    assert autenticado.get("/diario").json()["registros"] == []


@pytest.mark.parametrize("corpo", [{"humor": 0}, {"humor": 6}, {"humor": 3, "texto": "segredo"}, {"causa": "outro"}])
def test_nao_aceita_nivel_fora_da_escala_nem_texto_livre(autenticado, corpo):
    _consentir(autenticado)

    assert autenticado.post("/diario", json=corpo).status_code == 422


def test_revogado_o_consentimento_nao_registra_mas_deixa_ver_e_apagar(autenticado):
    consentimento = _consentir(autenticado)
    autenticado.post("/diario", json={"humor": 2})

    autenticado.post(f"/consentimentos/{consentimento}/revogacao")

    assert autenticado.post("/diario", json={"humor": 2}).status_code == 403
    visto = autenticado.get("/diario").json()
    assert len(visto["registros"]) == 1 and visto["comparacao"] is None
    assert autenticado.delete("/diario").status_code == 204


def test_ninguem_apaga_o_registro_de_outra_pessoa(autenticado, cliente, repos):
    _consentir(autenticado)
    alheio = autenticado.post("/diario", json={"humor": 1}).json()["id"]
    cliente.post("/auth/cadastro", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"})
    token = cliente.post("/auth/sessoes", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"}).json()["token"]
    outra = {"Authorization": f"Bearer {token}"}

    assert cliente.delete(f"/diario/{alheio}", headers=outra).status_code == 404
    assert cliente.get("/diario", headers=outra).json()["registros"] == []


def test_api_compara_com_os_extratos(autenticado, repos, relogio):
    _consentir(autenticado)
    _consentir(autenticado, "diagnostico_financeiro")
    usuario = repos[0].por_email("carla@exemplo.com").id
    registros, transacoes = _cenario()
    for r in registros:
        repos[-1].salvar(RegistroDeHumor(r.id, usuario, r.humor, r.registrado_em, causa=r.causa))
    repos[4].adicionar(usuario, transacoes)

    corpo = autenticado.get("/diario").json()

    assert corpo["comparacao"]["dificeis"]["media_centavos"] == 6_000
    assert corpo["comparacao"]["causas"] == [{"causa": "trabalho", "dias": 3}]
    assert corpo["comparacao"]["calculo"]["fonte"] == "motor_deterministico"
    assert (corpo["dias_dificeis"], corpo["outros_dias"], corpo["falta_autorizar_extratos"]) == (3, 3, False)


def test_compara_a_noite_que_vira_o_mes(autenticado, repos):
    _consentir(autenticado)
    _consentir(autenticado, "diagnostico_financeiro")
    usuario = repos[0].por_email("carla@exemplo.com").id
    dias = [em(d, 20, mes=10) for d in (26, 27, 28, 29, 30, 31)]
    for i, quando in enumerate(dias):
        repos[-1].salvar(RegistroDeHumor(uuid4(), usuario, 2 if i % 2 else 4, quando))
    repos[4].adicionar(
        usuario,
        [lancamento(em(26, 9, mes=10)), lancamento(em(1, 0, 30), -4_000), lancamento(em(2, 9))],
    )

    comparacao = autenticado.get("/diario").json()["comparacao"]

    assert comparacao["dificeis"]["total_centavos"] == 4_000


def _falar(cliente, conteudo=WAV):
    return cliente.post("/diario/voz", files={"audio": ("fala.wav", conteudo, "audio/wav")})


def test_voz_sugere_e_nao_guarda(autenticado, assistente, repos):
    assert _falar(autenticado).status_code == 403
    _consentir(autenticado)
    assistente.fala = "Estou estressada por causa do trabalho."

    r = _falar(autenticado)

    assert r.status_code == 200, r.text
    assert r.json() == {"transcricao": assistente.fala, "humor": 2, "causa": "trabalho", "crise": False}
    assert repos[-1].dados == {}
    assert assistente.chamadas == [] and assistente.pedidos == [], "a fala não vai ao modelo de linguagem"


def test_voz_com_sinal_de_crise_nao_sugere_humor(autenticado, assistente):
    _consentir(autenticado)
    assistente.fala = "Não aguento mais viver, quero me matar."

    corpo = _falar(autenticado).json()

    assert (corpo["crise"], corpo["humor"]) == (True, None)


def test_voz_so_aceita_audio_e_avisa_quando_o_servico_cai(autenticado, assistente):
    _consentir(autenticado)

    assert _falar(autenticado, b"\x89PNG\r\n\x1a\n" + b"0" * 32).status_code == 422
    assert assistente.audios == []
    assistente.indisponivel = True
    assert _falar(autenticado).status_code == 503


def test_o_diario_nao_vai_para_a_elpis_nem_para_o_contato(autenticado, assistente, repos):
    _consentir(autenticado)
    _consentir(autenticado, "contato_de_confianca")
    autenticado.post("/diario", json={"humor": 1, "causa": "familia"})

    autenticado.post("/chat", json={"mensagem": "Como funciona o rotativo?"})

    enviado = repr(assistente.pedidos) + repr(assistente.chamadas)
    assert "familia" not in enviado and "humor" not in enviado.lower()
    avisos = repos[-2]
    assert not avisos.dados


def test_exclusao_total_apaga_o_diario(autenticado, repos):
    _consentir(autenticado)
    autenticado.post("/diario", json={"humor": 2})
    assert repos[-1].dados

    assert autenticado.delete("/eu/dados").status_code == 204
    assert not repos[-1].dados
