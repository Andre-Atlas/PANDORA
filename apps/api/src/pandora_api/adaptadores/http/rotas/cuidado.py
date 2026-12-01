"""Cuidar do dinheiro de uma pessoa idosa (RF16): acesso da cuidadora só de leitura e custos do cuidado."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep, limite_de_convite
from pandora_api.adaptadores.http.esquemas import (
    AcessoDadoSaida,
    AcessoRecebidoSaida,
    AcessosDeCuidadoSaida,
    AlertaDePixSaida,
    CodigoDeConvite,
    ConviteDeCuidadoCriado,
    ConviteDeCuidadoEntrada,
    ConviteDeCuidadoPrevia,
    CustosDoCuidadoSaida,
    DescontoRecorrenteSaida,
    ItemQueAparece,
    ItensDeCuidadoEntrada,
    LancamentoDoCuidadoSaida,
    LinhaDeCustoSaida,
    MarcaDeCuidadoEntrada,
    MesDeCustoSaida,
    PainelDoCuidadoSaida,
    PalavraDaFamiliaEntrada,
    RelatorioDeCustosEntrada,
    RelatorioDeCustosSaida,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.cuidado import APARECE, NAO_APARECE, CustosDoCuidado, Delegacao, Item
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.transacao import FUSO_DA_PESSOA

router = APIRouter(tags=["cuidado"], responses=respostas(401))


def _aparece(itens) -> list[ItemQueAparece]:
    return [ItemQueAparece(item=i, texto=APARECE[i.value]) for i in Item if i in itens]


def _acessos(usuario_id: UUID, c: ConteinerDep) -> AcessosDeCuidadoSaida:
    meus = c.cuidadora.meus(usuario_id)
    agora = c.relogio.agora()
    return AcessosDeCuidadoSaida(
        consentimento_ativo=meus.consentido,
        aparece=_aparece(Item),
        nao_aparece=NAO_APARECE,
        dados=[
            AcessoDadoSaida(
                id=d.id,
                nome_da_cuidadora=d.nome_da_cuidadora,
                seu_nome=d.nome_da_titular,
                itens=list(d.itens),
                aceito=d.aceito,
                convite_expira_em=None if d.aceito else d.expira_em,
                palavra_combinada=d.palavra_combinada,
                dica=d.dica,
            )
            for d in meus.como_titular
            if d.aceito or d.pendente(agora)
        ],
        recebidos=[
            AcessoRecebidoSaida(id=d.id, nome_da_titular=d.nome_da_titular, itens=list(d.itens))
            for d in meus.como_cuidadora
        ],
    )


@router.get(
    "/cuidado/acessos",
    summary="Quem vê a minha conta e de quem eu cuido (RF16)",
    description="A cuidadora só lê o que a titular escolheu: nenhum lançamento, e nada se move em nome dela.",
)
def obter_acessos(usuario: UsuarioDep, c: ConteinerDep) -> AcessosDeCuidadoSaida:
    return _acessos(usuario.id, c)


@router.post(
    "/cuidado/acessos",
    status_code=status.HTTP_201_CREATED,
    summary="Convidar uma cuidadora",
    description=(
        "Pede consentimento para `cuidado_delegado`. Devolve um código de uso único, válido por 7 dias, que a "
        "titular entrega à cuidadora. Um convite novo troca o anterior."
    ),
    responses=respostas(403, 422, 429),
    dependencies=[Depends(limite_de_convite)],
)
def convidar_cuidadora(dados: ConviteDeCuidadoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> ConviteDeCuidadoCriado:
    _, codigo = c.cuidadora.convidar(usuario.id, dados.seu_nome, dados.nome_da_cuidadora, dados.itens)
    return ConviteDeCuidadoCriado(acessos=_acessos(usuario.id, c), codigo=codigo)


@router.post(
    "/cuidado/convites/consulta",
    summary="Ver o que o convite mostra, antes de aceitar",
    description="Código errado, vencido ou usado dá a mesma resposta.",
    responses=respostas(404, 422, 429),
    dependencies=[Depends(limite_de_convite)],
)
def consultar_convite_de_cuidado(
    dados: CodigoDeConvite, usuario: UsuarioDep, c: ConteinerDep
) -> ConviteDeCuidadoPrevia:
    d = c.cuidadora.ver_convite(usuario.id, dados.codigo)
    return ConviteDeCuidadoPrevia(
        de=d.nome_da_titular, para=d.nome_da_cuidadora, aparece=_aparece(d.itens), nao_aparece=NAO_APARECE
    )


@router.post(
    "/cuidado/convites/aceite",
    status_code=status.HTTP_201_CREATED,
    summary="Aceitar ser cuidadora",
    description="Pede consentimento para `cuidado_delegado`.",
    responses=respostas(403, 404, 422, 429),
    dependencies=[Depends(limite_de_convite)],
)
def aceitar_cuidado(dados: CodigoDeConvite, usuario: UsuarioDep, c: ConteinerDep) -> AcessosDeCuidadoSaida:
    c.cuidadora.aceitar(usuario.id, dados.codigo)
    return _acessos(usuario.id, c)


@router.put(
    "/cuidado/acessos/{acesso_id}/itens",
    summary="Mudar o que a cuidadora vê",
    responses=respostas(404, 422),
)
def mudar_itens(
    acesso_id: UUID, dados: ItensDeCuidadoEntrada, usuario: UsuarioDep, c: ConteinerDep
) -> AcessosDeCuidadoSaida:
    c.cuidadora.mudar_itens(usuario.id, acesso_id, dados.itens)
    return _acessos(usuario.id, c)


@router.put(
    "/cuidado/palavra",
    summary="Registrar que a família combinou uma palavra contra pedidos de dinheiro",
    description="O app não guarda a palavra, só que ela existe e uma dica escolhida pela titular.",
    responses=respostas(403, 404, 422),
)
def combinar_palavra(dados: PalavraDaFamiliaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> AcessosDeCuidadoSaida:
    c.cuidadora.combinar_palavra(usuario.id, dados.combinada, dados.dica)
    return _acessos(usuario.id, c)


@router.delete(
    "/cuidado/acessos/{acesso_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Encerrar o acesso ou cancelar o convite",
    description="Vale para a titular e para a cuidadora: o acesso some para as duas.",
    responses=respostas(404),
)
def encerrar_acesso(acesso_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.cuidadora.sair(usuario.id, acesso_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _entradas_do_painel(d: Delegacao, renda: int | None, gastos: int | None) -> list[Entrada]:
    entradas = []
    if renda is not None:
        entradas.append(Entrada("Renda do mês", reais(renda)))
    if gastos is not None:
        entradas.append(Entrada("Gastos do mês", reais(gastos)))
    return entradas


@router.get(
    "/cuidado/acessos/{acesso_id}/painel",
    summary="Painel da cuidadora: só o essencial que a titular escolheu",
    description=(
        "Só leitura. Sem o consentimento de uma das duas, ou sem o da titular para ler o extrato, vem pausado."
    ),
    responses=respostas(404),
)
def obter_painel_do_cuidado(acesso_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> PainelDoCuidadoSaida:
    p = c.cuidadora.painel(usuario.id, acesso_id)
    d = p.delegacao
    entradas = _entradas_do_painel(d, p.renda_centavos, p.gastos_centavos)
    return PainelDoCuidadoSaida(
        situacao=p.situacao,
        nome_da_titular=d.nome_da_titular,
        itens=list(d.itens),
        sem_dados=p.sem_dados,
        mes=p.mes,
        renda_centavos=p.renda_centavos,
        gastos_centavos=p.gastos_centavos,
        essencial_centavos=p.essencial_centavos,
        descontos=[DescontoRecorrenteSaida.model_validate(x) for x in p.descontos],
        alertas=[AlertaDePixSaida.model_validate(x) for x in p.alertas],
        palavra_combinada=d.palavra_combinada,
        dica=d.dica,
        calculo=calculo(entradas) if entradas else None,
    )


# --- Custos do cuidado (quem paga) -------------------------------------------


def _custos(x: CustosDoCuidado) -> CustosDoCuidadoSaida:
    return CustosDoCuidadoSaida(
        desde=x.desde,
        ate=x.ate,
        linhas=[
            LinhaDeCustoSaida(id=i.transacao_id, data=i.data, descricao=i.descricao, valor_centavos=i.valor_centavos)
            for i in x.linhas
        ],
        por_mes=[MesDeCustoSaida.model_validate(m) for m in x.por_mes],
        total_centavos=x.total_centavos,
        media_mensal_centavos=x.media_mensal_centavos,
        calculo=calculo(
            [
                Entrada("Lançamentos marcados", str(len(x.linhas))),
                Entrada("Total", reais(x.total_centavos)),
                Entrada("Meses do período", str(len(x.por_mes))),
            ]
        ),
    )


@router.get(
    "/cuidado/lancamentos",
    summary="Saídas recentes para marcar o que é custo do cuidado",
    responses=respostas(403),
)
def listar_lancamentos(usuario: UsuarioDep, c: ConteinerDep) -> list[LancamentoDoCuidadoSaida]:
    return [
        LancamentoDoCuidadoSaida(
            id=x.transacao.id,
            data=x.transacao.data_hora.astimezone(FUSO_DA_PESSOA).date(),
            descricao=x.transacao.descricao_mascarada,
            valor_centavos=-x.transacao.valor_centavos,
            do_cuidado=x.do_cuidado,
        )
        for x in c.custos_do_cuidado.lancamentos(usuario.id)
    ]


@router.put(
    "/cuidado/lancamentos/{transacao_id}",
    summary="Marcar ou desmarcar um lançamento como custo do cuidado",
    responses=respostas(403, 404, 422),
)
def marcar_lancamento(
    transacao_id: UUID, dados: MarcaDeCuidadoEntrada, usuario: UsuarioDep, c: ConteinerDep
) -> CustosDoCuidadoSaida:
    c.custos_do_cuidado.marcar(usuario.id, transacao_id, dados.do_cuidado)
    return _custos(c.custos_do_cuidado.custos(usuario.id))


@router.get(
    "/cuidado/custos",
    summary="Quanto custa o cuidado: os lançamentos marcados nos últimos meses",
    responses=respostas(403),
)
def obter_custos(usuario: UsuarioDep, c: ConteinerDep) -> CustosDoCuidadoSaida:
    return _custos(c.custos_do_cuidado.custos(usuario.id))


@router.post(
    "/cuidado/relatorio",
    summary="Relatório para dividir os custos com a família",
    description="Texto neutro, com cada lançamento, o total e a divisão em partes iguais. Nada é guardado nem enviado.",
    responses=respostas(403, 422),
)
def montar_relatorio(dados: RelatorioDeCustosEntrada, usuario: UsuarioDep, c: ConteinerDep) -> RelatorioDeCustosSaida:
    r = c.custos_do_cuidado.relatorio(usuario.id, dados.pessoas, dados.cuidado_de)
    return RelatorioDeCustosSaida(
        pessoas=r.pessoas,
        parte_centavos=r.parte_centavos,
        cada_outra_repassa_centavos=r.cada_outra_repassa_centavos,
        texto=r.texto,
        custos=_custos(r.custos),
    )
