"""Trilha de educação financeira: etapas, lições com fontes e o "por quê?" respondido pela Elpis.

A trilha fixa é pública: o conteúdo é o mesmo para todos e o progresso fica no navegador. O "por quê?" não leva
nada sobre quem pergunta. O "Aprender mais" pede conta: escolhe os temas pelos dados da pessoa e guarda os ciclos
gerados, que só se acumulam. Ao RAG vai só o tema.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep, limite_de_chat
from pandora_api.adaptadores.http.esquemas import (
    CicloTrilha,
    EtapaTrilha,
    LicaoSaida,
    PorqueEntrada,
    RespostaChat,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.chat import saida_do_chat
from pandora_api.dominio.trilha import CicloDeTrilha, Etapa

router = APIRouter(tags=["trilha"], responses=respostas(404))


def _etapa(e: Etapa) -> EtapaTrilha:
    return EtapaTrilha(n=e.n, t=e.t, x=e.x, lado=e.lado, marco=e.marco, emblema=e.emblema, licao_id=e.licao.id)


def _ciclo(c: CicloDeTrilha) -> CicloTrilha:
    return CicloTrilha(id=c.id, numero=c.numero, criado_em=c.criado_em, etapas=[_etapa(e) for e in c.etapas])


@router.get("/trilha", summary="Etapas da trilha")
def listar_etapas(c: ConteinerDep) -> list[EtapaTrilha]:
    return [_etapa(e) for e in c.trilha.etapas()]


@router.get("/trilha/licoes/{licao_id}", summary="Lição com explicação, fontes e perguntas")
def obter_licao(licao_id: str, c: ConteinerDep) -> LicaoSaida:
    return LicaoSaida.model_validate(c.trilha.licao(licao_id), from_attributes=True)


@router.post(
    "/trilha/licoes/{licao_id}/porque",
    summary="Por quê? A Elpis explica a resposta de uma questão, com fontes",
    description="Leva de 8 a 15 s.",
    responses=respostas(422, 429, 503),
    dependencies=[Depends(limite_de_chat)],
)
def explicar_resposta(licao_id: str, dados: PorqueEntrada, c: ConteinerDep) -> RespostaChat:
    return saida_do_chat(c.trilha.porque(licao_id, dados.pergunta_idx, dados.opcao))


@router.get("/trilha/ciclos", summary="Ciclos do Aprender mais", responses=respostas(401))
def listar_ciclos(usuario: UsuarioDep, c: ConteinerDep) -> list[CicloTrilha]:
    """Do mais antigo para o mais novo. Nenhum ciclo é apagado quando outro chega."""
    return [_ciclo(ciclo) for ciclo in c.trilha.ciclos(usuario.id)]


@router.post(
    "/trilha/ciclos",
    summary="Aprender mais: gera um ciclo novo de lições",
    description=(
        "Escolhe os temas pelos dados da pessoa (dívidas e gastos dos últimos meses, se houver consentimento "
        "do diagnóstico) e pede ao RAG lições novas com fontes. Ao RAG vai só o tema. Leva alguns minutos."
    ),
    status_code=status.HTTP_201_CREATED,
    responses=respostas(401, 429, 503),
    dependencies=[Depends(limite_de_chat)],
)
def aprender_mais(usuario: UsuarioDep, c: ConteinerDep) -> CicloTrilha:
    return _ciclo(c.trilha.aprender_mais(usuario.id))


@router.get(
    "/trilha/ciclos/{ciclo_id}/licoes/{licao_id}",
    summary="Lição de um ciclo do Aprender mais",
    responses=respostas(401),
)
def obter_licao_do_ciclo(ciclo_id: UUID, licao_id: str, usuario: UsuarioDep, c: ConteinerDep) -> LicaoSaida:
    return LicaoSaida.model_validate(c.trilha.licao_do_ciclo(usuario.id, ciclo_id, licao_id), from_attributes=True)
