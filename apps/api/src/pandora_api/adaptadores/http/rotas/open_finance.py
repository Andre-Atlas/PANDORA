"""Open Finance (RF01): chave da tela de conexão, conexões e o aviso (webhook) do agregador."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep, limite_de_auth
from pandora_api.adaptadores.http.esquemas import (
    AvisoDoAgregador,
    AvisoRecebido,
    ConexaoEntrada,
    ConexaoSaida,
    CredenciaisOpenFinanceEntrada,
    CredenciaisOpenFinanceSaida,
    TokenOpenFinanceEntrada,
    TokenOpenFinanceSaida,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.dominio.open_finance import ConexaoOpenFinance, ResumoCredencialOpenFinance

router = APIRouter(tags=["open-finance"])

_AUTENTICADA = respostas(401, 503)


def _saida(c: ConexaoOpenFinance) -> ConexaoSaida:
    return ConexaoSaida(
        id=c.id,
        item_id=c.item_id,
        instituicao=c.instituicao,
        ambiente_de_testes=c.ambiente_de_testes,
        status=c.status,
        criada_em=c.criada_em,
        sincronizada_em=c.sincronizada_em,
        transacoes_importadas=c.transacoes_importadas,
        avisos=list(c.avisos),
    )


def _resumo_saida(r: ResumoCredencialOpenFinance) -> CredenciaisOpenFinanceSaida:
    return CredenciaisOpenFinanceSaida(
        configurada=r.configurada,
        origem=r.origem,
        client_id_dica=r.client_id_dica,
        atualizada_em=r.atualizada_em,
    )


@router.get(
    "/open-finance/credenciais",
    summary="Consultar origem das credenciais do agregador para o usuário",
    responses=respostas(401),
)
def obter_credenciais_open_finance(usuario: UsuarioDep, c: ConteinerDep) -> CredenciaisOpenFinanceSaida:
    return _resumo_saida(c.open_finance.status_credenciais(usuario.id))


@router.put(
    "/open-finance/credenciais",
    summary="Salvar credenciais pessoais da Pluggy para este usuário",
    description=(
        "Valida o Client ID e Client Secret junto à Pluggy e os armazena cifrados para este usuário. "
        "O segredo nunca é devolvido nas respostas."
    ),
    dependencies=[Depends(limite_de_auth)],
    responses=_AUTENTICADA | respostas(403, 422, 429),
)
def salvar_credenciais_open_finance(
    dados: CredenciaisOpenFinanceEntrada, usuario: UsuarioDep, c: ConteinerDep
) -> CredenciaisOpenFinanceSaida:
    return _resumo_saida(c.open_finance.salvar_credenciais(usuario.id, dados.client_id, dados.client_secret))


@router.delete(
    "/open-finance/credenciais",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remover credenciais pessoais da Pluggy deste usuário",
    responses=respostas(401),
)
def remover_credenciais_open_finance(usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.open_finance.remover_credenciais(usuario.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/open-finance/token",
    summary="Chave para abrir a tela de conexão com o banco",
    description=(
        "Exige consentimento ativo para `diagnostico_financeiro`. A senha do banco é digitada na tela do "
        "agregador: o PANDORA não a recebe."
    ),
    responses=_AUTENTICADA | respostas(403, 404),
)
def criar_token_open_finance(
    usuario: UsuarioDep, c: ConteinerDep, dados: TokenOpenFinanceEntrada | None = None
) -> TokenOpenFinanceSaida:
    return TokenOpenFinanceSaida(token=c.open_finance.token(usuario.id, dados.conexao_id if dados else None))


@router.post(
    "/open-finance/conexoes",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Registrar a conexão e importar os lançamentos",
    description=(
        "Chame depois do `onSuccess` da tela de conexão. A importação (últimos 12 meses) roda em segundo plano: "
        "consulte `GET /open-finance/conexoes` até o status sair de `sincronizando`. Chamar de novo com o mesmo "
        "`item_id` atualiza os dados sem duplicar."
    ),
    responses=_AUTENTICADA | respostas(403, 404),
)
def conectar_banco(dados: ConexaoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> ConexaoSaida:
    return _saida(c.open_finance.conectar(usuario.id, dados.item_id))


@router.post(
    "/open-finance/conexoes/{conexao_id}/atualizacao",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Pedir ao banco os dados de novo",
    description=(
        "Atualiza sem abrir a tela do agregador e importa em segundo plano (consulte `GET /open-finance/conexoes`). "
        "Exige consentimento ativo. `409` quando o banco pede que a pessoa autorize de novo: aí abra a tela de "
        "conexão com `POST /open-finance/token` e o `conexao_id`."
    ),
    responses=_AUTENTICADA | respostas(403, 404, 409),
)
def atualizar_banco(conexao_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> ConexaoSaida:
    return _saida(c.open_finance.atualizar(usuario.id, conexao_id))


@router.get("/open-finance/conexoes", summary="Listar os bancos conectados", responses=respostas(401))
def listar_conexoes(usuario: UsuarioDep, c: ConteinerDep) -> list[ConexaoSaida]:
    return [_saida(x) for x in c.open_finance.listar(usuario.id)]


@router.delete(
    "/open-finance/conexoes/{conexao_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desconectar um banco",
    description="Encerra o compartilhamento no agregador e apaga os lançamentos que vieram por esta conexão.",
    responses=_AUTENTICADA | respostas(404),
)
def desconectar_banco(conexao_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.open_finance.desconectar(usuario.id, conexao_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/webhooks/pluggy",
    summary="Aviso da Pluggy de que uma conexão mudou",
    description=(
        "Só existe quando `PLUGGY_WEBHOOK_URL` está configurada (senão, 404). Responde na hora e relê os dados "
        "em segundo plano. Nada do corpo é guardado ou tratado como verdade: um aviso falso só faz a API "
        "consultar de novo uma conexão que já existe."
    ),
    responses=respostas(404),
)
def receber_aviso_pluggy(aviso: AvisoDoAgregador, c: ConteinerDep) -> AvisoRecebido:
    if not c.aceita_webhook:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if aviso.item_id and aviso.event.startswith(("item/", "transactions/")):
        c.open_finance.avisado(aviso.item_id)
    return AvisoRecebido()
