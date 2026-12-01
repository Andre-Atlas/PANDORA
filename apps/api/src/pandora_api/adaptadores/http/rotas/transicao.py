"""A saída do emprego: rescisão, fôlego sem salário e decisões com o dinheiro (RF08, RF13, RF14)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    ConferenciaDaRescisaoSaida,
    DadosDaTransicaoSaida,
    DecisoesEntrada,
    FgtsDaRescisaoSaida,
    FolegoEntrada,
    FolegoSaida,
    ItemDaRescisaoSaida,
    LinhaDaMatrizSaida,
    MatrizSaida,
    MesDoFolegoSaida,
    SeguroNoExtratoSaida,
    SituacaoDoCaixaEntrada,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo
from pandora_api.dominio import decisoes
from pandora_api.dominio.conversa import TAMANHO_MAXIMO_DO_ANEXO, Anexo, identificar_anexo
from pandora_api.dominio.folego import Ajuste, Situacao
from pandora_api.dominio.rescisao import CausaDaSaida, Informado

router = APIRouter(tags=["transicao"], responses=respostas(401))


def _documento(arquivo: UploadFile | None) -> Anexo | None:
    if arquivo is None:
        return None
    # Um byte além do limite basta para saber se passou.
    return identificar_anexo(arquivo.filename or "documento", arquivo.file.read(TAMANHO_MAXIMO_DO_ANEXO + 1))


def _situacao(e: SituacaoDoCaixaEntrada) -> Situacao:
    return Situacao(e.caixa_centavos, e.essencial_centavos, e.parcela_do_seguro_centavos, e.parcelas_do_seguro)


@router.post(
    "/rescisao/conferencia",
    summary="Conferir a rescisão e entender o extrato do FGTS",
    description=(
        "Envie o termo de rescisão (`trct`) e o extrato do FGTS (`fgts`) em PDF com texto, ou só digite salário e "
        "datas. O que for digitado vale mais que o lido. Os documentos não são guardados, e CPF, PIS e nomes não "
        "voltam na resposta. A conta vale para demissão sem justa causa."
    ),
    responses=respostas(403, 413, 422),
)
def conferir_rescisao(
    usuario: UsuarioDep,
    c: ConteinerDep,
    trct: Annotated[UploadFile | None, File(description="Termo de rescisão (TRCT) em PDF.")] = None,
    fgts: Annotated[UploadFile | None, File(description="Extrato do FGTS em PDF.")] = None,
    salario_centavos: Annotated[int | None, Form(gt=0, le=100_000_000_00)] = None,
    admissao: Annotated[date | None, Form()] = None,
    afastamento: Annotated[date | None, Form()] = None,
    causa: Annotated[CausaDaSaida | None, Form()] = None,
    saque_aniversario: Annotated[bool | None, Form()] = None,
) -> ConferenciaDaRescisaoSaida:
    informado = Informado(salario_centavos, admissao, afastamento, causa, saque_aniversario)
    r = c.transicao.conferir(usuario.id, _documento(trct), _documento(fgts), informado)
    campos = {
        nome: getattr(r, nome)
        for nome in ConferenciaDaRescisaoSaida.model_fields
        if nome not in ("itens", "fgts", "avisos", "calculo")
    }
    return ConferenciaDaRescisaoSaida(
        **campos,
        itens=[ItemDaRescisaoSaida.model_validate(i) for i in r.itens],
        fgts=FgtsDaRescisaoSaida.model_validate(r.fgts) if r.fgts else None,
        avisos=list(r.avisos),
        calculo=calculo(r.entradas),
    )


@router.get(
    "/transicao/dados",
    summary="O que o app já sabe para a conta do fôlego",
    responses=respostas(403),
)
def obter_dados_da_transicao(usuario: UsuarioDep, c: ConteinerDep) -> DadosDaTransicaoSaida:
    d = c.transicao.dados(usuario.id)
    return DadosDaTransicaoSaida(
        caixa_centavos=d.caixa_centavos,
        essencial_centavos=d.essencial_centavos,
        seguro=SeguroNoExtratoSaida.model_validate(d.seguro) if d.seguro else None,
    )


@router.post(
    "/transicao/folego",
    summary="Quantos meses o dinheiro dura sem salário (RF13)",
    description="Calcula com os números enviados. Os cortes são os que a pessoa informa. Nada é guardado.",
    responses=respostas(422),
)
def calcular_folego(entrada: FolegoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> FolegoSaida:
    f = c.transicao.folego(_situacao(entrada), [Ajuste(a.descricao, a.economia_centavos) for a in entrada.ajustes])
    campos = {n: getattr(f, n) for n in FolegoSaida.model_fields if n not in ("linha", "calculo", "meses_com_ajustes")}
    return FolegoSaida(
        **campos,
        meses_com_ajustes=f.meses_com_ajustes,
        linha=[MesDoFolegoSaida.model_validate(m) for m in f.linha],
        calculo=calculo(f.entradas),
    )


@router.post(
    "/transicao/decisoes",
    summary="Comparar decisões com o mesmo critério (RF08, RF14)",
    description=(
        "Para cada opção: parte do caixa, liquidez, risco e meses de fôlego depois dela. Não indica produto, "
        "instituição nem negócio, e não ordena as opções. Nada é guardado."
    ),
    responses=respostas(422),
)
def comparar_decisoes(entrada: DecisoesEntrada, usuario: UsuarioDep, c: ConteinerDep) -> MatrizSaida:
    opcoes = [decisoes.Opcao(**o.model_dump()) for o in entrada.opcoes]
    m = c.transicao.decisoes(_situacao(entrada), opcoes, entrada.saida)
    return MatrizSaida(
        meses_hoje=m.meses_hoje,
        linhas=[LinhaDaMatrizSaida.model_validate(x) for x in m.linhas],
        espera_ate=m.espera_ate,
        principio=decisoes.PRINCIPIO,
        sem_indicacao=decisoes.SEM_INDICACAO,
        criterios_para_guardar=decisoes.CRITERIOS_PARA_GUARDAR,
        calculo=calculo(m.entradas),
    )
