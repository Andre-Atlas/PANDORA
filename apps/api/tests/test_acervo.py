import pytest

from pandora_api.adaptadores.rag.acervo import (
    ABERTURA,
    AssistenteComReserva,
    TrechoDoAcervo,
    normalizar,
)
from pandora_api.dominio.conversa import Anexo, TipoDeAnexo
from pandora_api.dominio.erros import AssistenteIndisponivel
from pandora_api.portas.assistente import PedidoDeConversa, RespostaElpis

TRECHO = TrechoDoAcervo("Lei 14.181/2021", "art. 54-A", "https://exemplo.gov.br/lei", "Superendividamento é…")


class AcervoFalso:
    def __init__(self, trechos=(TRECHO,)):
        self.trechos = list(trechos)
        self.perguntas = []

    def buscar(self, pergunta, k):
        self.perguntas.append(pergunta)
        return self.trechos[:k]


class PrincipalFalso:
    def __init__(self, no_ar=True, falha=False):
        self.no_ar, self.falha, self.chamadas, self.sondas = no_ar, falha, 0, 0

    def vivo(self):
        self.sondas += 1
        return self.no_ar

    def conversar(self, pedido):
        self.chamadas += 1
        if self.falha:
            raise AssistenteIndisponivel("caiu")
        return RespostaElpis("do modelo", False, "qwen")

    def conversar_em_fluxo(self, pedido, ao_parcial):
        ao_parcial("parcial", "metade")
        return self.conversar(pedido)

    def preparar(self, pergunta):
        self.chamadas += 1


def test_com_o_rag_no_ar_o_acervo_nao_e_consultado():
    acervo = AcervoFalso()
    resposta = AssistenteComReserva(PrincipalFalso(), acervo).conversar(PedidoDeConversa("o que é superendividamento?"))
    assert resposta.texto == "do modelo"
    assert acervo.perguntas == []


@pytest.mark.parametrize("principal", [PrincipalFalso(no_ar=False), PrincipalFalso(falha=True)])
def test_sem_o_rag_responde_com_os_trechos_do_acervo(principal):
    resposta = AssistenteComReserva(principal, AcervoFalso()).conversar(PedidoDeConversa("superendividamento"))
    assert resposta.modelo == "acervo"
    assert resposta.texto.startswith(ABERTURA)
    assert resposta.citacoes[0].link == TRECHO.link
    assert "[1]" in resposta.texto


def test_sem_trecho_a_resposta_e_abstencao():
    reserva = AssistenteComReserva(PrincipalFalso(no_ar=False), AcervoFalso(trechos=()))
    resposta = reserva.conversar(PedidoDeConversa("receita de bolo"))
    assert resposta.abstencao and resposta.citacoes == ()


def test_arquivo_continua_indisponivel():
    foto = Anexo(TipoDeAnexo.IMAGEM, "boleto.jpg", "image/jpeg", b"x")
    reserva = AssistenteComReserva(PrincipalFalso(no_ar=False), AcervoFalso())
    with pytest.raises(AssistenteIndisponivel):
        reserva.conversar(PedidoDeConversa("confere", anexo=foto))


def test_fluxo_que_cai_no_meio_apaga_o_rascunho():
    eventos = []
    reserva = AssistenteComReserva(PrincipalFalso(falha=True), AcervoFalso())
    resposta = reserva.conversar_em_fluxo(PedidoDeConversa("juros"), lambda tipo, texto: eventos.append(tipo))
    assert eventos == ["parcial", "reinicio"]
    assert resposta.modelo == "acervo"


def test_a_sonda_vale_por_um_tempo_e_o_preparo_nao_chama_rag_fora_do_ar():
    agora = [0.0]
    principal = PrincipalFalso(no_ar=False)
    reserva = AssistenteComReserva(principal, AcervoFalso(), segundos=lambda: agora[0])
    reserva.preparar("juros")
    reserva.preparar("juros do cartão")
    assert (principal.sondas, principal.chamadas) == (1, 0)
    agora[0] = 31.0
    principal.no_ar = True
    reserva.preparar("juros")
    assert (principal.sondas, principal.chamadas) == (2, 1)


def test_normalizar_tira_acento_e_caixa():
    assert normalizar("Dívida do CARTÃO") == "divida do cartao"
