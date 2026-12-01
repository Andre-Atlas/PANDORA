"""Mapa de dívidas (RF03), score (RF10), plano (RF06) e dossiê de repactuação (RF12)."""

from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from pandora_ingestion.mascara import mascarar

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    AlertaDivida,
    ComponenteScore,
    ContrapropostaSaida,
    DividaAlteracao,
    DividaEntrada,
    DividaSaida,
    ItemPlano,
    JurosPagosSaida,
    Plano,
    PlanoEntrada,
    PropostaDeRenovacao,
    ResultadoDoMetodo,
    Score,
    SimulacaoDeRenovacao,
    TrocaEntrada,
    TrocaSaida,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo
from pandora_api.dominio.divida import DividaAnalisada
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.financeiro import mensal_para_anual
from pandora_api.dominio.plano import Metodo, Simulacao
from pandora_api.dominio.renovacao import Proposta
from pandora_api.dominio.troca import PedidoDeTroca

router = APIRouter(tags=["dividas"], responses=respostas(401))

_OBRIGATORIOS = ("credor", "modalidade", "saldo_centavos", "dias_atraso")


def _saida(a: DividaAnalisada) -> DividaSaida:
    d = a.divida
    return DividaSaida(
        id=d.id,
        credor=d.credor,
        modalidade=d.modalidade,
        origem=d.origem,
        saldo_centavos=d.saldo_centavos,
        parcela_mensal_centavos=d.parcela_mensal_centavos,
        parcelas_restantes=d.parcelas_restantes,
        saldo_original_centavos=d.saldo_original_centavos,
        cet_anual=d.cet_anual,
        media_bcb_cet_anual=a.media_bcb_anual,
        serie_sgs=a.serie.codigo if a.serie else None,
        data_da_media=a.serie.data if a.serie else None,
        dias_atraso=d.dias_atraso,
        servico_essencial=d.servico_essencial,
        nota=d.nota,
        atualizada_em=d.atualizada_em,
        alertas=[AlertaDivida(tipo=x.tipo, mensagem=x.mensagem) for x in a.alertas],
        calculo=calculo(a.entradas),
    )


def _dados(enviados: dict) -> dict:
    """Converte a taxa ao mês em anual e mascara dado pessoal digitado no nome do credor."""
    dados = dict(enviados)
    mensal = dados.pop("juros_mensal", None)
    if mensal is not None:
        if dados.get("cet_anual") is not None:
            raise RespostaInvalida("Envie o CET ao ano ou os juros ao mês, não os dois.")
        anual = mensal_para_anual(mensal / 100) * 100
        dados["cet_anual"] = anual.quantize(Decimal("0.01"))
    if dados.get("credor") is not None:
        credor = mascarar(" ".join(dados["credor"].split()))
        if not credor:
            raise RespostaInvalida("Diga para quem é a dívida.")
        dados["credor"] = credor
    return dados


@router.get("/dividas", summary="Mapa de dívidas, com CET comparado à média do BCB (RF03)")
def listar_dividas(usuario: UsuarioDep, c: ConteinerDep) -> list[DividaSaida]:
    return [_saida(a) for a in c.dividas.mapa(usuario.id)]


@router.post(
    "/dividas",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar uma dívida",
    description="Exige consentimento ativo para `diagnostico_financeiro`.",
    responses=respostas(403, 422),
)
def cadastrar_divida(dados: DividaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> DividaSaida:
    return _saida(c.dividas.criar(usuario.id, _dados(dados.model_dump())))


@router.patch(
    "/dividas/{divida_id}",
    summary="Completar ou corrigir uma dívida",
    description=(
        "Nas dívidas que vêm do banco, credor, tipo e saldo são do banco; taxa, parcela e atraso podem ser "
        "completados."
    ),
    responses=respostas(403, 404, 422),
)
def alterar_divida(divida_id: UUID, dados: DividaAlteracao, usuario: UsuarioDep, c: ConteinerDep) -> DividaSaida:
    mudancas = dados.model_dump(exclude_unset=True)
    nulos = [campo for campo in _OBRIGATORIOS if campo in mudancas and mudancas[campo] is None]
    if nulos:
        raise RespostaInvalida(f"Estes campos não podem ficar vazios: {', '.join(nulos)}.")
    if "juros_mensal" in mudancas and mudancas["juros_mensal"] is None:
        del mudancas["juros_mensal"]
    return _saida(c.dividas.alterar(usuario.id, divida_id, _dados(mudancas)))


@router.delete(
    "/dividas/{divida_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar uma dívida (ou ignorar a que veio do banco)",
    responses=respostas(404),
)
def apagar_divida(divida_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.dividas.remover(usuario.id, divida_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/dividas/{divida_id}/renovacao",
    summary="Simular a renovação de um empréstimo com troco, em reais",
    description="Compara o que falta pagar com a proposta recebida. Nada é gravado.",
    responses=respostas(404, 409, 422),
)
def simular_renovacao(
    divida_id: UUID, dados: PropostaDeRenovacao, usuario: UsuarioDep, c: ConteinerDep
) -> SimulacaoDeRenovacao:
    r = c.dividas.simular_renovacao(usuario.id, divida_id, Proposta(**dados.model_dump()))
    return SimulacaoDeRenovacao(
        parcelas_atuais=r.parcelas_atuais,
        parcela_atual_centavos=r.parcela_atual_centavos,
        falta_pagar_centavos=r.falta_pagar_centavos,
        pagaria_centavos=r.pagaria_centavos,
        a_mais_centavos=r.a_mais_centavos,
        custo_alem_do_troco_centavos=r.custo_alem_do_troco_centavos,
        meses_a_mais=r.meses_a_mais,
        cet_do_troco_anual=r.cet_do_troco_anual,
        media_bcb_cet_anual=r.media_bcb_anual,
        serie_sgs=r.serie_sgs,
        calculo=calculo(r.entradas),
    )


@router.post(
    "/dividas/troca",
    summary="Simular a troca de dívidas caras por um empréstimo mais barato",
    description=(
        "Tabela Price, comparada com o que acontece no mesmo prazo se nada mudar. Nada é contratado nem gravado."
    ),
    responses=respostas(409, 422),
)
def simular_troca(dados: TrocaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> TrocaSaida:
    pedido = dados.model_dump()
    if pedido["divida_ids"] is not None:
        pedido["divida_ids"] = tuple(pedido["divida_ids"])
    t = c.dividas.simular_troca(usuario.id, PedidoDeTroca(**pedido))
    return TrocaSaida.model_validate(
        {**{f.name: getattr(t, f.name) for f in fields(t) if f.name != "entradas"}, "calculo": calculo(t.entradas)}
    )


@router.get(
    "/dividas/{divida_id}/juros-pagos",
    summary="Quanto do que já foi pago virou juros",
    description=(
        "Supõe a mesma parcela em todos os meses. Usa o valor original, o saldo e a parcela informados na dívida."
    ),
    responses=respostas(404, 409, 422),
)
def obter_juros_pagos(
    divida_id: UUID,
    usuario: UsuarioDep,
    c: ConteinerDep,
    meses: Annotated[int, Query(ge=1, le=600, description="Há quantos meses a pessoa paga.")],
) -> JurosPagosSaida:
    r = c.dividas.juros_pagos(usuario.id, divida_id, meses)
    return JurosPagosSaida(
        meses=r.meses,
        parcela_centavos=r.parcela_centavos,
        emprestado_centavos=r.emprestado_centavos,
        saldo_centavos=r.saldo_centavos,
        pago_centavos=r.pago_centavos,
        abatido_centavos=r.abatido_centavos,
        juros_centavos=r.juros_centavos,
        percentual_do_emprestado=r.percentual_do_emprestado,
        calculo=calculo(r.entradas),
    )


@router.get(
    "/dividas/{divida_id}/contraproposta",
    summary="Mensagem de contraproposta ao credor, pronta para copiar (RF17)",
    description=(
        "Usa a parcela que o método Avalanche reserva para a dívida e a média do Banco Central. Nome, CPF e "
        "contrato ficam em branco. O PANDORA não envia a mensagem e não a guarda."
    ),
    responses=respostas(404, 409),
)
def obter_contraproposta(divida_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> ContrapropostaSaida:
    p = c.diagnostico.contraproposta(usuario.id, divida_id)
    return ContrapropostaSaida(
        divida_id=p.divida.divida.id,
        credor=p.divida.divida.credor,
        parcela_centavos=p.parcela_centavos,
        meses=p.meses,
        comeca_em=p.comeca_em,
        taxa_proposta_anual=p.taxa_proposta_anual,
        texto=p.texto,
        observacoes=list(p.observacoes),
        calculo=calculo(p.entradas),
    )


@router.get(
    "/score",
    summary="Score de saúde financeira explicável (RF10)",
    responses=respostas(409),
)
def obter_score(usuario: UsuarioDep, c: ConteinerDep) -> Score:
    s = c.diagnostico.score(usuario.id)
    return Score(
        valor=s.valor,
        componentes=[
            ComponenteScore(nome=x.nome, valor=x.valor, peso=x.peso, detalhe=x.detalhe) for x in s.componentes
        ],
        ausentes=list(s.ausentes),
        calculo=calculo(s.entradas),
    )


@router.post(
    "/plano",
    summary="Plano de pagamento: Avalanche ou Bola de Neve (RF06)",
    description="O Mínimo Existencial fica de fora: o plano usa só o que sobra dele.",
    responses=respostas(409),
)
def gerar_plano(dados: PlanoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> Plano:
    p = c.diagnostico.plano(usuario.id, dados.metodo)
    dividas = {a.divida.id: a.divida for a in c.dividas.mapa(usuario.id)}

    def resultado(metodo: Metodo, s: Simulacao) -> ResultadoDoMetodo:
        return ResultadoDoMetodo(metodo=metodo, quita=s.quita, meses=s.meses, juros_centavos=s.juros_centavos)

    return Plano(
        metodo=p.metodo,
        minimo_existencial_centavos=p.minimo_existencial_centavos,
        folga_mensal_centavos=p.folga_mensal_centavos,
        total_dividas_centavos=p.total_dividas_centavos,
        soma_parcelas_centavos=p.soma_parcelas_centavos,
        deficit_vital_centavos=p.deficit_vital_centavos,
        requer_repactuacao=p.requer_repactuacao,
        ordem=[
            ItemPlano(
                posicao=i.posicao,
                divida_id=i.divida_id,
                credor=dividas[i.divida_id].credor,
                saldo_centavos=dividas[i.divida_id].saldo_centavos,
                motivo=i.motivo,
                pagamento_primeiro_mes_centavos=i.pagamento_primeiro_mes_centavos,
            )
            for i in p.ordem
        ],
        resultado=resultado(p.metodo, p.simulacao),
        comparacao=resultado(p.outro_metodo, p.outra_simulacao),
        alertas=list(p.alertas),
        calculo=calculo(p.entradas),
    )


@router.post(
    "/dossie",
    summary="Dossiê de repactuação da Lei 14.181/2021, em PDF (RF12)",
    description="Gerado na hora e não guardado. Nome e CPF ficam em branco para preencher à mão.",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}}
    | respostas(409),
)
def gerar_dossie(usuario: UsuarioDep, c: ConteinerDep) -> Response:
    return Response(
        c.diagnostico.dossie(usuario.id),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="dossie-repactuacao.pdf"',
            "Cache-Control": "no-store",
        },
    )
