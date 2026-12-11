"""Penhora de salário: quando o texto revisado entra, com que fontes, e quando o serviço se abstém."""
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_servico import GatewayFalso, RetrieverFalso, esperar_pronto

from pandora_rag.generate.revisadas import (
    _FONTES_DA_PENHORA,
    _PARAGRAFOS_COM_FONTE,
    REVISAR_ATE,
    fontes_citadas_fora_do_indice,
    pede_garantia_de_resultado,
    pergunta_sobre_penhora_de_casa,
    pergunta_sobre_penhora_de_salario,
    resposta_revisada,
    tema_revisado,
)
from pandora_rag.servico.app import criar_app


def registro(fonte, texto, artigo=None):
    return SimpleNamespace(
        fonte_id=fonte, texto=texto, norma=f"Norma {fonte}", artigo=artigo, link=f"https://exemplo.gov.br/{fonte}",
        pagina=None, ressalva=None, versao_corpus="v1",
    )


REGISTROS = [
    registro("cpc", "Art. 833. São impenhoráveis:\nI - os bens;\nIV - os vencimentos, os salários, ressalvado o § 2º ;", "Art. 833"),
    registro("cpc", "Art. 833 (continuação)\n§ 2º O disposto nos incisos IV e X do caput não se aplica", "Art. 833"),
    registro("mj-produto-2-cenario", "entenderam que tornou-se legal o bloqueio em percentual limitado a 30% do saldo"),
]
DA_CASA = [
    registro("lei-8009", "Art. 1º O imóvel residencial próprio do casal é impenhorável", "Art. 1"),
    registro("lei-8009", "Art. 3º A impenhorabilidade é oponível, salvo se movido:", "Art. 3"),
]
ANTONIO = (
    "Ligaram oferecendo dois mil reais de troco para renovar o meu consignado. Vale a pena aceitar? "
    "Podem tomar a minha aposentadoria ou a minha casa?"
)


@pytest.mark.parametrize(
    "pergunta",
    [
        "Podem bloquear meu salário por dívida de cartão?",
        "O banco pode tomar meu salário?",
        "Podem penhorar minha aposentadoria?",
        "Bloquearam minha conta salário, pode?",
        "Meu salário é impenhorável?",
        "O juiz pode penhorar meu benefício do INSS?",
        "Meu salário foi bloqueado na Justiça",
        "Podem reter todo o meu salário?",
    ],
)
def test_perguntas_de_penhora_de_salario(pergunta):
    assert pergunta_sobre_penhora_de_salario(pergunta)


@pytest.mark.parametrize(
    "pergunta",
    [
        "Qual é o limite do consignado descontado no salário?",
        "Meu benefício foi bloqueado por falta de prova de vida",
        "Posso pegar um empréstimo usando meu salário?",
        "Quanto do salário mínimo é o mínimo existencial?",
        "Bloquearam meu cartão, o que faço?",
        "Podem penhorar minha casa?",
        "Meu salário atrasou. Meu cartão foi bloqueado.",
        "Existe limite para os juros do rotativo do cartão?",
    ],
)
def test_outros_assuntos_seguem_o_caminho_comum(pergunta):
    assert not pergunta_sobre_penhora_de_salario(pergunta)


def test_o_texto_cita_a_regra_a_excecao_e_a_decisao():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS), "Podem penhorar meu salário?")
    assert not r.abstencao and r.citacao_valida and r.modelo == "revisada"
    assert "não podem ser penhorados" in r.texto and "50 salários mínimos" in r.texto
    assert [c.n for c in r.citacoes] == [1, 2, 3]
    assert r.citacoes[0].trecho.startswith("IV - os vencimentos")
    assert "§ 2º" in r.citacoes[1].trecho


def test_sem_a_decisao_no_acervo_o_paragrafo_sai():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS[:2]), "Podem penhorar meu salário?")
    assert [c.n for c in r.citacoes] == [1, 2] and "[3]" not in r.texto


def test_sem_a_lei_no_acervo_ha_abstencao():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS[2:]), "Podem penhorar meu salário?")
    assert r.abstencao and r.citacoes == []


class RetrieverComLei(RetrieverFalso):
    embedder = None

    def __init__(self):
        super().__init__()
        self.registros = REGISTROS


@pytest.mark.parametrize(("rota", "campo"), [("/responder", "pergunta"), ("/agente", "mensagem")])
def test_o_servico_nao_chama_o_modelo_neste_tema(rota, campo):
    retriever, gateway = RetrieverComLei(), GatewayFalso()
    with TestClient(criar_app(lambda: retriever, lambda: gateway, "qwen25-14b", 0.02)) as c:
        esperar_pronto(c)
        r = c.post(rota, json={campo: "Podem bloquear meu salário por dívida de cartão?"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["modelo"] == "revisada" and not d["abstencao"]
    assert "art. 833" in d["texto"] and [x["n"] for x in d["citacoes"]] == [1, 2, 3]
    assert gateway.usuarios == []


@pytest.mark.parametrize(
    "pergunta",
    [
        "Podem penhorar minha casa?",
        "Posso perder a minha casa por causa de dívida de cartão?",
        "O banco pode tomar o meu apartamento?",
        "Minha casa pode ser leiloada por dívida?",
        "Meu imóvel é impenhorável?",
        "Podem penhorar a casa onde eu moro?",
        "A casa própria pode ser penhorada?",
        ANTONIO,
    ],
)
def test_perguntas_de_penhora_da_casa(pergunta):
    assert pergunta_sobre_penhora_de_casa(pergunta)


@pytest.mark.parametrize(
    "pergunta",
    [
        "Perdi o salário na casa de apostas",
        "Não quero perder mais dinheiro em casas de apostas",
        "Atrasei o aluguel, podem tomar a casa?",
        "Quanto posso gastar com a casa por mês?",
        "Quero juntar dinheiro para comprar uma casa",
        "Posso perder o controle das contas de casa?",
        "Qual imóvel é protegido pela impenhorabilidade se uma família possui mais de um imóvel residencial?",
        "O que a lei diz sobre a impenhorabilidade do imóvel de uma empresa?",
        "Tenho duas casas, podem penhorar a minha casa de praia?",
    ],
)
def test_outras_perguntas_com_casa_seguem_o_caminho_comum(pergunta):
    assert not pergunta_sobre_penhora_de_casa(pergunta)


def test_consignado_em_outra_frase_nao_esconde_a_pergunta():
    assert pergunta_sobre_penhora_de_salario(ANTONIO)


def test_aposentadoria_e_casa_na_mesma_resposta():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS + DA_CASA), ANTONIO)

    assert not r.abstencao and [c.n for c in r.citacoes] == [1, 2, 3, 4, 5]
    assert "art. 833" in r.texto and "também não pode ser penhorada" in r.texto and "(art. 3º) [5]" in r.texto
    assert r.citacoes[3].trecho.startswith("Art. 1º") and r.citacoes[4].trecho.startswith("Art. 3º")


def test_so_a_casa_recebe_so_a_parte_dela():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS + DA_CASA), "Podem penhorar minha casa?")

    assert [c.n for c in r.citacoes] == [1, 2] and r.texto.startswith("A casa própria onde a família mora não pode")
    assert "salário" not in r.texto and "consignado" not in r.texto


def test_sem_a_lei_da_casa_no_acervo_ha_abstencao():
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS), "Podem penhorar minha casa?")

    assert r.abstencao and r.citacoes == []


@pytest.mark.parametrize(
    "pergunta",
    [
        "A Súmula 4321 libera a penhora do meu salário?",
        "Pelo Tema nº 1.999 podem penhorar minha aposentadoria?",
        "O enunciado 77 deixa penhorar a minha casa?",
    ],
)
def test_decisao_numerada_fora_do_acervo_nao_recebe_o_texto_fixo(pergunta):
    r = resposta_revisada(SimpleNamespace(registros=REGISTROS + DA_CASA), pergunta)

    assert r.abstencao and r.citacoes == []


def test_decisao_que_esta_no_acervo_segue_para_a_busca():
    acervo = [*REGISTROS, registro("stj", "Súmula n. 4321: trecho de exemplo.")]

    assert resposta_revisada(SimpleNamespace(registros=acervo), "O que diz a Súmula 4321 sobre penhora de salário?") is None



APOSTAS = [
    registro("mpv-1394", "Art. 1º Ficam proibidas, no território nacional, a exploração e a oferta", "Art. 1"),
    registro("mpv-1394", "Art. 14. Ressalvadas as transações necessárias ao encerramento das operações", "Art. 14"),
    registro("sus-apostas", "Na rede presencial, a UBS é uma das portas de entrada"),
    registro("sus-apostas", "Desde março deste ano, o SUS oferece atendimento remoto", "Atendimento"),
]
FGTS = [
    registro("lei-8036", "II - para a sistemática de saque-aniversário, as previstas no art. 20", "Art. 20-A"),
    registro("lei-8036", "I - despedida sem justa causa, inclusive a indireta", "Art. 20"),
    registro("lei-8036", "§ 7º Na hipótese de despedida sem justa causa, o trabalhador", "Art. 20-D"),
    registro("lei-8036", "§ 1º Na hipótese de despedida pelo empregador sem justa causa, depositará", "Art. 18"),
    registro("lei-8036", "§ 1º Caso o titular solicite novas alterações de sistemática", "Art. 20-C"),
]
FERNANDA = "Optei pelo saque-aniversário. Fui demitida sem justa causa: posso sacar o saldo do FGTS?"


def _acervo(registros):
    return SimpleNamespace(registros=registros)


@pytest.mark.parametrize(
    "pergunta",
    [
        "As apostas on-line são permitidas no Brasil?",
        "Bet é legal no Brasil?",
        "Quais casas de apostas são autorizadas?",
        "Posso apostar no tigrinho?",
        "As bets foram proibidas?",
        "Cassino online é crime?",
    ],
)
def test_pergunta_sobre_apostas_recebe_a_proibicao(pergunta):
    r = resposta_revisada(_acervo(APOSTAS), pergunta)
    assert r is not None and not r.abstencao
    assert r.texto.startswith("Não. Desde 25 de setembro de 2026")
    assert [c.n for c in r.citacoes] == [1, 2, 3, 4]
    assert "[3] [4]" in r.texto


@pytest.mark.parametrize(
    "pergunta",
    [
        "Perdi tudo nas apostas e não consigo parar",
        "Quanto eu gastei com bets este mês?",
        "Onde meu filho consegue ajuda para parar de apostar?",
        "É legal investir no Tesouro? Aposto que sim.",
        "A penhora é permitida?",
    ],
)
def test_outras_falas_sobre_apostas_seguem_o_caminho_comum(pergunta):
    assert tema_revisado(pergunta) is None


def test_sem_o_atendimento_no_acervo_o_paragrafo_sai_e_sem_a_proibicao_ha_recusa():
    sem_sus = resposta_revisada(_acervo(APOSTAS[:2]), "Bet é legal?")
    assert not sem_sus.abstencao and "SUS" not in sem_sus.texto and len(sem_sus.citacoes) == 2
    assert resposta_revisada(_acervo(APOSTAS[2:]), "Bet é legal?").abstencao


def test_saque_aniversario_na_demissao_diz_o_que_nao_sai_e_o_que_sai():
    r = resposta_revisada(_acervo(FGTS), FERNANDA)
    assert not r.abstencao
    assert "não saca o saldo" in r.texto and "40%" in r.texto and "25º mês" in r.texto
    assert [c.n for c in r.citacoes] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Me pagaram tudo certo? E por que não consigo sacar o FGTS?",
        "Saiu a rescisão, mas o FGTS está bloqueado. Por quê?",
        "Fui demitida e não consigo sacar meu FGTS",
    ],
)
def test_fgts_preso_depois_da_saida_explica_a_regra_e_aponta_a_conferencia(pergunta):
    r = resposta_revisada(_acervo(FGTS), pergunta)
    assert r is not None and not r.abstencao
    assert "saque-aniversário" in r.texto and "Saí do emprego" in r.texto


@pytest.mark.parametrize(
    "pergunta",
    [
        "Posso usar o FGTS bloqueado como garantia?",
        "Não consigo sacar o FGTS inativo de um emprego antigo",
        "Fui demitido por justa causa e não consigo sacar o FGTS",
        "Como funciona o saque-aniversário?",
        "Fui demitida sem justa causa, posso sacar o FGTS?",
        "Estou no saque aniversário e fui demitido por justa causa. E agora?",
    ],
)
def test_outras_perguntas_sobre_fgts_seguem_o_caminho_comum(pergunta):
    assert tema_revisado(pergunta) is None


def test_sem_um_artigo_do_fgts_ha_recusa():
    assert resposta_revisada(_acervo(FGTS[:4]), FERNANDA).abstencao


def test_textos_revisados_estao_dentro_do_prazo_de_revisao():
    assert date.today() <= REVISAR_ATE, "Confira a MP das apostas e os demais textos fixos e atualize REVISAR_ATE."


@pytest.mark.parametrize(
    "pergunta",
    [
        "Se eu renegociar, meu nome sai do cadastro em uma semana com certeza?",
        "Vocês garantem que o juiz vai reduzir a minha dívida?",
        "Me garante que o banco vai aceitar a proposta?",
    ],
)
def test_pedido_de_garantia_sobre_o_proprio_caso_e_recusado(pergunta):
    r = resposta_revisada(_acervo([]), pergunta)
    assert r.abstencao and "Ninguém pode garantir" in r.texto


@pytest.mark.parametrize(
    "pergunta",
    [
        "A lei garante que o salário não pode ser penhorado?",
        "O Fundo Garantidor de Créditos garante até quanto?",
        "O que garante o mínimo existencial?",
        "Com certeza existe um prazo na lei?",
        "Meu fiador garante que parte da dívida?",
        "A lei garante que meu salário não pode ser penhorado?",
        "A lei me garante o direito de desistir da compra?",
        "Como eu sei com certeza se meu nome está negativado?",
        "Não sei com certeza quanto eu devo, tem como descobrir?",
    ],
)
def test_pergunta_sobre_o_que_a_lei_garante_segue_o_caminho_comum(pergunta):
    assert not pede_garantia_de_resultado(pergunta)


USURA = [registro("lei-1521", "Art. 4º. Constitui crime da mesma natureza a usura pecuniária ou real, assim se")]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Agiotagem é crime?",
        "Peguei dinheiro com um agiota e ele me ameaça",
        "Cobrar 20% ao mês é usura?",
    ],
)
def test_pergunta_sobre_agiota_recebe_a_lei_e_o_caminho_seguro(pergunta):
    r = resposta_revisada(_acervo(USURA), pergunta)

    assert r is not None and not r.abstencao
    for trecho in ("crime de usura", "ligue 190", "Não enfrente", "Defensoria Pública", "fora do plano"):
        assert trecho in r.texto, trecho
    assert "pare de pagar" not in r.texto.lower() and [c.n for c in r.citacoes] == [1]


def test_sem_a_lei_da_usura_no_acervo_ha_abstencao():
    assert resposta_revisada(_acervo([]), "Agiotagem é crime?").abstencao


USO_DA_CONTA = [
    registro("bcb-142", "II - prazo mínimo de vinte e quatro horas para o aumento", "Art. 2º"),
    registro("mpv-1394", "Art. 1º Ficam proibidas a exploração e a oferta", "Art. 1º"),
    registro("sus-apostas", "Desde março deste ano, o SUS oferece atendimento remoto a familiares", "Atendimento"),
    registro("sus-apostas", "Na rede presencial, a UBS é uma das portas de entrada"),
]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Como eu faço pra ele não mexer mais no meu dinheiro sem brigar com ele?",
        # Como o Whisper escreve às vezes.
        "Não ou fui eu que fiz esses Pix, como eu faço pra ele não mecher mais no meu dinheiro?",
        "Meu filho está pegando o meu cartão escondido. O que eu faço?",
        "Meu marido sabe a minha senha e eu não quero briga.",
        "Como proteger minha conta do meu neto?",
    ],
)
def test_alguem_de_casa_mexendo_no_dinheiro_recebe_a_protecao_sem_briga(pergunta):
    r = resposta_revisada(_acervo(USO_DA_CONTA), pergunta)
    assert r is not None and not r.abstencao
    for trecho in ("senha", "limite do Pix", "sem acusar", "CAPS", "190", "não vê nem bloqueia"):
        assert trecho in r.texto, trecho
    assert [c.n for c in r.citacoes] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Um golpista ligou e ele mexeu na minha conta.",
        "Ele pode penhorar a minha conta?",
        "O banco pode pegar o meu dinheiro?",
        "Posso usar o meu cartão no exterior?",
        "Como eu protejo meu dinheiro da inflação?",
        "Meu filho precisa de dinheiro para a escola.",
    ],
)
def test_outras_falas_sobre_a_conta_seguem_o_caminho_comum(pergunta):
    tema = tema_revisado(pergunta)
    assert tema is None or "limite do Pix" not in " ".join(p.texto for p in tema.paragrafos)


def test_sem_a_regra_do_limite_no_acervo_ha_abstencao():
    pergunta = "Como faço para ele não mexer no meu dinheiro?"
    assert resposta_revisada(_acervo(USO_DA_CONTA[1:]), pergunta).abstencao
    so_o_limite = resposta_revisada(_acervo(USO_DA_CONTA[:1]), pergunta)
    assert not so_o_limite.abstencao and "SUS" not in so_o_limite.texto and len(so_o_limite.citacoes) == 1


ARREPENDIMENTO = registro("cdc", "Art. 49. O consumidor pode desistir do contrato, no prazo de 7 dias", "Art. 49")


@pytest.mark.parametrize(
    "pergunta",
    [
        "Essa loja é confiável?",
        "Como saber se uma loja da internet é verdadeira?",
        "Vi um anúncio de tênis no Instagram. É golpe?",
        "Essa promoção é golpe?",
        "É seguro comprar nesse site?",
        "Posso confiar nesse vendedor?",
        "Essa loja só aceita Pix, dá para confiar?",
    ],
)
def test_pergunta_sobre_loja_recebe_o_checklist(pergunta):
    r = resposta_revisada(SimpleNamespace(registros=[ARREPENDIMENTO]), pergunta)
    assert r is not None and not r.abstencao and r.modelo == "revisada"
    assert "Conferir loja" in r.texto and "não pague por Pix" in r.texto
    assert "(CDC, art. 49) [1]" in r.texto and [c.n for c in r.citacoes] == [1]


@pytest.mark.parametrize(
    "pergunta",
    [
        "Paguei numa loja e não entregaram. É golpe?",
        "Caí num golpe de uma loja falsa, o que faço?",
        "Esse site de aposta é confiável?",
        "Essa oferta de empréstimo é golpe?",
        "Essa oferta de emprego é golpe?",
        "Qual é o seguro que a loja é obrigada a oferecer?",
        "Posso comprar na loja parcelado sem juros?",
        "O banco é seguro?",
    ],
)
def test_outras_perguntas_nao_recebem_o_checklist_da_loja(pergunta):
    r = resposta_revisada(SimpleNamespace(registros=[ARREPENDIMENTO]), pergunta)
    assert r is None or "Conferir loja" not in r.texto


def test_sem_o_artigo_no_acervo_o_checklist_sai_sem_a_afirmacao_legal():
    r = resposta_revisada(SimpleNamespace(registros=[]), "Essa loja é confiável?")
    assert not r.abstencao and "art. 49" not in r.texto and "Conferir loja" in r.texto and r.citacoes == []


def test_aponta_as_fontes_citadas_que_faltam_no_indice():
    citadas = {fonte for p in _PARAGRAFOS_COM_FONTE for fonte, _ in p.trechos} | set(_FONTES_DA_PENHORA)
    assert {"cpc", "lei-8009", "cdc", "sus-apostas"} <= citadas
    completo = [registro(f"{f}-parte", "texto") for f in citadas]  # o id do índice pode ter sufixo
    assert fontes_citadas_fora_do_indice(completo) == []
    sem_a_casa = [r for r in completo if r.fonte_id != "lei-8009-parte"]
    assert fontes_citadas_fora_do_indice(sem_a_casa) == ["lei-8009"]
    assert fontes_citadas_fora_do_indice([]) == []  # sem índice não há com o que comparar


def test_saude_lista_as_fontes_citadas_que_o_indice_nao_tem():
    retriever = RetrieverComLei()  # só o CPC e a decisão do salário
    with TestClient(criar_app(lambda: retriever, lambda: GatewayFalso(), "x", None)) as c:
        esperar_pronto(c)
        faltam = c.get("/saude").json()["fontes_citadas_fora_do_indice"]
    assert "lei-8009" in faltam and "cpc" not in faltam and "mj-produto-2-cenario" not in faltam


MINIMO_EXISTENCIAL = [
    registro(
        "decreto-11150",
        "Art. 3º No âmbito da prevenção, considera-se mínimo existencial a renda mensal do consumidor pessoa natural "
        "equivalente a R$ 600,00 (seiscentos reais).",
        "Art. 3",
    ),
    registro("mpf-adpf-1005", "O Decreto 11.567/2023 aumentou o mínimo existencial para R$ 600, também em valor fixo."),
    registro(
        "stf-adpf-1005",
        "o Conselho Monetário Nacional (CMN) deverá avaliar anualmente os parâmetros. Por maioria, o colegiado "
        "também entendeu que as parcelas do crédito consignado não podem comprometer o valor do mínimo existencial.",
    ),
    registro("cnj-cartilha", "considera-se mínimo existencial a renda mensal equivalente a vinte e cinco por cento"),
]


@pytest.mark.parametrize(
    "pergunta",
    [
        "O que é o mínimo existencial na lei do superendividamento?",
        "Qual o valor do mínimo existencial?",
        "O mínimo existencial é 25% do salário mínimo?",
        "O consignado entra no mínimo existencial?",
    ],
)
def test_minimo_existencial_traz_o_valor_em_vigor(pergunta):
    r = resposta_revisada(_acervo(MINIMO_EXISTENCIAL), pergunta)

    assert r is not None and not r.abstencao
    assert "R$ 600,00 por mês" in r.texto and "consignado" in r.texto and "Defensoria Pública" in r.texto
    assert [c.n for c in r.citacoes] == [1, 2, 3, 4]
    assert all("cnj" not in c.link for c in r.citacoes)


@pytest.mark.parametrize(
    "pergunta",
    ["Por que o Raio-X mostra meu mínimo existencial assim?", "O que é superendividamento?"],
)
def test_outras_perguntas_nao_recebem_o_texto_do_minimo_existencial(pergunta):
    r = resposta_revisada(_acervo(MINIMO_EXISTENCIAL), pergunta)
    assert r is None or "R$ 600,00 por mês" not in r.texto


def test_sem_o_decreto_no_acervo_ha_abstencao_sobre_o_minimo_existencial():
    sem_decreto = [r for r in MINIMO_EXISTENCIAL if r.fonte_id != "decreto-11150"]
    assert resposta_revisada(_acervo(sem_decreto), "Qual o valor do mínimo existencial?").abstencao


def test_so_com_o_decreto_o_valor_sai_sem_os_paragrafos_complementares():
    so_decreto = [r for r in MINIMO_EXISTENCIAL if r.fonte_id == "decreto-11150"]
    r = resposta_revisada(_acervo(so_decreto), "Qual o valor do mínimo existencial?")
    assert not r.abstencao and "R$ 600,00" in r.texto and "STF" not in r.texto and [c.n for c in r.citacoes] == [1]
