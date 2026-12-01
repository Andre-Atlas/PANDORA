from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pandora_api.adaptadores.http.conteiner import Conteiner
from pandora_api.dominio.erros import SessaoInvalida
from pandora_api.dominio.usuario import Usuario

_bearer = HTTPBearer(auto_error=False, description="Token de `POST /auth/sessoes`.")


def conteiner(request: Request) -> Conteiner:
    return request.app.state.conteiner


def token_atual(credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str:
    if credenciais is None:
        raise SessaoInvalida()
    return credenciais.credentials


def usuario_atual(token: Annotated[str, Depends(token_atual)], c: Annotated[Conteiner, Depends(conteiner)]) -> Usuario:
    return c.contas.usuario_da_sessao(token)


def _origem(request: Request) -> str:
    return request.client.host if request.client else "desconhecida"


def limite_de_auth(request: Request, c: Annotated[Conteiner, Depends(conteiner)]) -> None:
    c.limites.auth.registrar(_origem(request))


def limite_de_chat(request: Request, c: Annotated[Conteiner, Depends(conteiner)]) -> None:
    c.limites.chat.registrar(_origem(request))


def limite_de_preparo(request: Request, c: Annotated[Conteiner, Depends(conteiner)]) -> None:
    c.limites.preparo.registrar(_origem(request))


def limite_de_convite(
    token: Annotated[str, Depends(token_atual)], c: Annotated[Conteiner, Depends(conteiner)]
) -> None:
    c.limites.convite.registrar(str(c.contas.usuario_da_sessao(token).id))


ConteinerDep = Annotated[Conteiner, Depends(conteiner)]
UsuarioDep = Annotated[Usuario, Depends(usuario_atual)]
TokenDep = Annotated[str, Depends(token_atual)]
