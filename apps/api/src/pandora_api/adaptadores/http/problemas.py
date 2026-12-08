"""Erros no formato application/problem+json (RFC 9457)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from pandora_api.adaptadores.http.limite import MuitasRequisicoes
from pandora_api.dominio import erros


class Problema(BaseModel):
    type: str = Field(examples=["urn:pandora:erro:dados-insuficientes"])
    title: str
    status: int
    detail: str | None = None


def _resposta(status: int, codigo: str, titulo: str, detalhe: str | None = None) -> JSONResponse:
    corpo = Problema(type=f"urn:pandora:erro:{codigo}", title=titulo, status=status, detail=detalhe)
    return JSONResponse(
        corpo.model_dump(exclude_none=True),
        status_code=status,
        media_type="application/problem+json",
        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None,
    )


COM_DETALHE = (
    erros.SenhaFraca,
    erros.ArquivoGrandeDemais,
    erros.ArquivoIlegivel,
    erros.RespostaInvalida,
    erros.DadosInsuficientes,
)
"""Mensagens escritas para a pessoa, sem dado pessoal: vão no campo `detail`."""


TABELA: list[tuple[type[Exception], int, str, str]] = [
    (erros.EmailJaCadastrado, 409, "email-ja-cadastrado", "Este e-mail já tem conta."),
    (erros.SenhaFraca, 422, "senha-fraca", "A senha é curta demais."),
    (erros.CredenciaisInvalidas, 401, "credenciais-invalidas", "E-mail ou senha não conferem."),
    (erros.SessaoInvalida, 401, "sessao-invalida", "Entre de novo para continuar."),
    (erros.ConsentimentoNaoEncontrado, 404, "consentimento-nao-encontrado", "Consentimento não encontrado."),
    (erros.LicaoNaoEncontrada, 404, "licao-nao-encontrada", "Lição não encontrada."),
    (erros.PerguntaInvalida, 422, "pergunta-invalida", "A pergunta ou a opção não existe nesta lição."),
    (erros.CicloNaoEncontrado, 404, "ciclo-nao-encontrado", "Esse ciclo de lições não existe."),
    (erros.LicoesNaoGeradas, 503, "licoes-nao-geradas", "Não consegui montar lições novas agora."),
    (erros.AssistenteIndisponivel, 503, "elpis-indisponivel", "A Elpis não está disponível agora."),
    (erros.ExtratoNaoEncontrado, 404, "extrato-nao-encontrado", "Extrato não encontrado."),
    (erros.TransacaoNaoEncontrada, 404, "transacao-nao-encontrada", "Transação não encontrada."),
    (erros.ArquivoGrandeDemais, 413, "arquivo-grande-demais", "O arquivo é grande demais."),
    (erros.ArquivoIlegivel, 422, "arquivo-ilegivel", "Não deu para ler este arquivo."),
    (erros.ConexaoNaoEncontrada, 404, "conexao-nao-encontrada", "Conexão não encontrada."),
    (
        erros.ConexaoPrecisaDaPessoa,
        409,
        "conexao-precisa-da-pessoa",
        "O banco pede que você autorize de novo na tela da conexão.",
    ),
    (erros.OpenFinanceIndisponivel, 503, "open-finance-indisponivel", "O Open Finance não está disponível agora."),
    (erros.DividaNaoEncontrada, 404, "divida-nao-encontrada", "Dívida não encontrada."),
    (erros.TravaNaoEncontrada, 404, "trava-nao-encontrada", "Trava não encontrada."),
    (erros.TravaJaExiste, 409, "trava-ja-existe", "Já existe uma trava deste tipo."),
    (erros.TravaAindaAtiva, 409, "trava-ainda-ativa", "A trava ainda está valendo."),
    (erros.MetaNaoEncontrada, 404, "meta-nao-encontrada", "Meta não encontrada."),
    (erros.CartaoNaoEncontrado, 404, "cartao-nao-encontrado", "Cartão não encontrado."),
    (erros.CartaoJaCadastrado, 409, "cartao-ja-cadastrado", "Este cartão já está cadastrado."),
    (erros.CompraEmEsperaNaoEncontrada, 404, "compra-nao-encontrada", "Compra não encontrada."),
    (erros.AindaEsperando, 409, "ainda-esperando", "O tempo de espera ainda não passou."),
    (erros.CompraJaDecidida, 409, "compra-ja-decidida", "Essa compra já tem uma decisão."),
    (erros.SuitabilityNaoRespondida, 404, "suitability-nao-respondida", "O questionário ainda não foi respondido."),
    (erros.RespostaInvalida, 422, "dado-invalido", "Algum dado enviado não vale."),
    (erros.DadosInsuficientes, 409, "dados-insuficientes", "Ainda faltam dados para calcular."),
    (erros.TaxasIndisponiveis, 503, "taxas-indisponiveis", "As séries do Banco Central não responderam agora."),
    (erros.ConviteInvalido, 404, "convite-invalido", "Convite não encontrado ou vencido."),
    (erros.VinculoNaoEncontrado, 404, "contato-nao-encontrado", "Contato não encontrado."),
    (erros.AvisoNaoEncontrado, 404, "aviso-nao-encontrado", "Aviso não encontrado."),
    (erros.LimiteDeContatos, 409, "limite-de-contatos", "Já há três contatos ou convites em aberto."),
    (erros.JaEContato, 409, "ja-e-contato", "Você já é contato desta pessoa."),
    (erros.JaHaPainel, 409, "ja-ha-painel", "Você já está num painel. Saia dele antes de entrar em outro."),
    (erros.PainelNaoEncontrado, 404, "painel-nao-encontrado", "Painel não encontrado."),
    (erros.DelegacaoNaoEncontrada, 404, "delegacao-nao-encontrada", "Acesso não encontrado."),
    (erros.RegistroNaoEncontrado, 404, "registro-nao-encontrado", "Registro não encontrado."),
]
"""Erro do domínio → status, código e título da resposta."""


def problema_de(exc: Exception) -> Problema | None:
    """O mesmo corpo que o tratador devolveria, para quem já começou a responder (ex.: fluxo de eventos)."""
    for classe, status, codigo, titulo in TABELA:
        if isinstance(exc, classe):
            detalhe = str(exc) if isinstance(exc, COM_DETALHE) else None
            return Problema(type=f"urn:pandora:erro:{codigo}", title=titulo, status=status, detail=detalhe)
    return None


def registrar_tratadores(app: FastAPI) -> None:
    for classe, status, codigo, titulo in TABELA:

        async def tratar(_: Request, exc: Exception, status=status, codigo=codigo, titulo=titulo) -> JSONResponse:
            detalhe = str(exc) if isinstance(exc, COM_DETALHE) else None
            return _resposta(status, codigo, titulo, detalhe)

        app.add_exception_handler(classe, tratar)

    async def consentimento(_: Request, exc: erros.ConsentimentoNecessario) -> JSONResponse:
        return _resposta(
            403,
            "consentimento-necessario",
            "Falta o seu consentimento.",
            f"Registre um consentimento para '{exc.finalidade}' em POST /consentimentos antes de continuar.",
        )

    async def muitas(_: Request, exc: MuitasRequisicoes) -> JSONResponse:
        resposta = _resposta(429, "muitas-requisicoes", "Muitas tentativas seguidas.", str(exc))
        resposta.headers["Retry-After"] = str(exc.esperar_s)
        return resposta

    app.add_exception_handler(MuitasRequisicoes, muitas)
    app.add_exception_handler(erros.ConsentimentoNecessario, consentimento)


def respostas(*status: int) -> dict[int | str, dict]:
    """Documenta respostas de erro no OpenAPI."""
    return {s: {"model": Problema, "content": {"application/problem+json": {}}} for s in status}
