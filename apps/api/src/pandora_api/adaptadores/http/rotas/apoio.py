"""Contato de confiança e avisos dentro do app (RF16) e diário de humor (RF15)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep, limite_de_chat, limite_de_convite
from pandora_api.adaptadores.http.esquemas import (
    ApoioSaida,
    AvisoDoContato,
    AvisoEnviado,
    AvisosDoContato,
    CausaContada,
    CodigoDeConvite,
    ComparacaoDaNoiteSaida,
    ContatoEntrada,
    ContatoSaida,
    ContatosSaida,
    ConviteCriado,
    ConvitePrevia,
    DiarioSaida,
    HumorEntrada,
    LadoDaComparacaoSaida,
    PedidoDeAjudaSaida,
    RegistroDeHumorSaida,
    SugestaoDeHumor,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo
from pandora_api.dominio.conversa import TAMANHO_MAXIMO_DO_ANEXO, identificar_anexo
from pandora_api.dominio.humor import DIAS_MINIMOS, ComparacaoDaNoite
from pandora_api.dominio.vinculo import MAXIMO_DE_CONTATOS, TipoAviso, Vinculo, texto_do_aviso

contatos = APIRouter(tags=["apoio"], responses=respostas(401))
diario = APIRouter(tags=["apoio"], responses=respostas(401))


def _contato(v: Vinculo, c: ConteinerDep) -> ContatoSaida:
    return ContatoSaida(
        id=v.id,
        nome=v.nome_do_contato,
        seu_nome=v.nome_do_titular,
        avisos=list(v.avisos),
        situacao=v.situacao(c.relogio.agora()),
        criado_em=v.criado_em,
        expira_em=v.expira_em,
        aceito_em=v.aceito_em,
        avisos_enviados=[AvisoEnviado.model_validate(a) for a in c.contatos.avisos_enviados(v)],
    )


def _apoio(v: Vinculo) -> ApoioSaida:
    return ApoioSaida(id=v.id, nome=v.nome_do_titular, avisos=list(v.avisos), aceito_em=v.aceito_em)


@contatos.get("/contatos", summary="Meus contatos de confiança e de quem sou contato (RF16)")
def listar_contatos(usuario: UsuarioDep, c: ConteinerDep) -> ContatosSaida:
    return ContatosSaida(
        contatos=[_contato(v, c) for v in c.contatos.meus_contatos(usuario.id)],
        sou_contato_de=[_apoio(v) for v in c.contatos.sou_contato_de(usuario.id)],
        consentimento_ativo=c.contatos.consentido(usuario.id),
        maximo=MAXIMO_DE_CONTATOS,
    )


@contatos.post(
    "/contatos",
    status_code=status.HTTP_201_CREATED,
    summary="Convidar um contato de confiança",
    description=(
        "Pede consentimento para `contato_de_confianca`. Devolve um código de uso único, válido por 7 dias; só o "
        "resumo dele é guardado. A outra pessoa precisa ter conta e aceitar."
    ),
    responses=respostas(403, 409, 422),
)
def convidar_contato(dados: ContatoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> ConviteCriado:
    vinculo, codigo = c.contatos.convidar(usuario.id, dados.seu_nome, dados.nome_do_contato, dados.avisos)
    return ConviteCriado(contato=_contato(vinculo, c), codigo=codigo)


@contatos.post(
    "/contatos/convites/consulta",
    summary="Ver o que um convite pede, antes de aceitar",
    responses=respostas(404, 422, 429),
    dependencies=[Depends(limite_de_convite)],
)
def consultar_convite(dados: CodigoDeConvite, usuario: UsuarioDep, c: ConteinerDep) -> ConvitePrevia:
    v = c.contatos.ver_convite(usuario.id, dados.codigo)
    tipos = [*v.avisos, TipoAviso.PEDIDO]
    return ConvitePrevia(
        de=v.nome_do_titular,
        avisos=list(v.avisos),
        exemplos=[texto_do_aviso(t, v.nome_do_titular) for t in tipos],
    )


@contatos.post(
    "/contatos/convites/aceite",
    status_code=status.HTTP_201_CREATED,
    summary="Aceitar ser contato de confiança",
    responses=respostas(404, 409, 422, 429),
    dependencies=[Depends(limite_de_convite)],
)
def aceitar_convite(dados: CodigoDeConvite, usuario: UsuarioDep, c: ConteinerDep) -> ApoioSaida:
    return _apoio(c.contatos.aceitar(usuario.id, dados.codigo))


@contatos.post(
    "/contatos/pedidos-de-ajuda",
    summary="Pedir que meus contatos me chamem",
    description=(
        "O aviso aparece quando o contato abre o app: não é um chamado de emergência. Em risco imediato, use o "
        "CVV (188) ou o SAMU (192)."
    ),
    responses=respostas(403),
)
def pedir_ajuda(usuario: UsuarioDep, c: ConteinerDep) -> PedidoDeAjudaSaida:
    r = c.contatos.pedir_ajuda(usuario.id)
    return PedidoDeAjudaSaida(avisados=r.novos, ja_avisados=r.recentes)


@contatos.patch("/contatos/{contato_id}", summary="Mudar o que um contato recebe", responses=respostas(404, 422))
def alterar_contato(contato_id: UUID, dados: AvisosDoContato, usuario: UsuarioDep, c: ConteinerDep) -> ContatoSaida:
    return _contato(c.contatos.alterar_avisos(usuario.id, contato_id, dados.avisos), c)


@contatos.delete(
    "/contatos/{contato_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Encerrar, por qualquer um dos dois",
    description="Apaga os avisos daquele vínculo. Quem convidou apaga o contato; quem é contato sai.",
    responses=respostas(404),
)
def encerrar_contato(contato_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.contatos.encerrar(usuario.id, contato_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@contatos.get("/avisos", summary="Avisos que recebi como contato de confiança")
def listar_avisos(usuario: UsuarioDep, c: ConteinerDep) -> list[AvisoDoContato]:
    return [_aviso(a) for a in c.contatos.avisos_recebidos(usuario.id)]


@contatos.post("/avisos/{aviso_id}/leitura", summary="Marcar um aviso como lido", responses=respostas(404))
def ler_aviso(aviso_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> AvisoDoContato:
    return _aviso(c.contatos.marcar_lido(usuario.id, aviso_id))


def _aviso(a) -> AvisoDoContato:
    return AvisoDoContato(
        id=a.id, tipo=a.tipo, de=a.nome_do_titular, texto=a.texto, criado_em=a.criado_em, lido_em=a.lido_em
    )


# --- Diário de humor (RF15) --------------------------------------------------


def _comparacao(c: ComparacaoDaNoite) -> ComparacaoDaNoiteSaida:
    return ComparacaoDaNoiteSaida(
        desde=c.desde,
        ate=c.ate,
        dificeis=LadoDaComparacaoSaida.model_validate(c.dificeis),
        outros=LadoDaComparacaoSaida.model_validate(c.outros),
        causas=[CausaContada(causa=causa, dias=dias) for causa, dias in c.causas],
        calculo=calculo(c.entradas),
    )


@diario.get(
    "/diario",
    summary="Meus registros de humor e a comparação com a noite (RF15)",
    description=(
        "A comparação aparece com pelo menos três dias difíceis e três dos outros, dentro do período em que o extrato "
        "tem hora. Mostra o que aconteceu junto, não o que causou o quê. O diário não vai à Elpis nem aos contatos."
    ),
)
def obter_diario(usuario: UsuarioDep, c: ConteinerDep) -> DiarioSaida:
    situacao = c.diario.comparacao(usuario.id)
    consentido = c.diario.consentido(usuario.id)
    return DiarioSaida(
        registros=[RegistroDeHumorSaida.model_validate(r) for r in c.diario.listar(usuario.id)],
        consentimento_ativo=consentido,
        comparacao=_comparacao(situacao.comparacao) if situacao and situacao.comparacao else None,
        dias_dificeis=situacao.dias_dificeis if situacao else 0,
        outros_dias=situacao.outros_dias if situacao else 0,
        dias_minimos=DIAS_MINIMOS,
        falta_autorizar_extratos=consentido and situacao is None,
    )


@diario.post(
    "/diario",
    status_code=status.HTTP_201_CREATED,
    summary="Registrar como estou",
    description="Pede consentimento para `diario_de_humor`.",
    responses=respostas(403, 422),
)
def registrar_humor(dados: HumorEntrada, usuario: UsuarioDep, c: ConteinerDep) -> RegistroDeHumorSaida:
    return RegistroDeHumorSaida.model_validate(
        c.diario.registrar(usuario.id, dados.humor, dados.causa, dados.origem)
    )


@diario.post(
    "/diario/voz",
    summary="Sugerir o registro a partir de uma fala",
    description=(
        "O áudio é transcrito no próprio servidor e a sugestão sai de uma lista de palavras, sem modelo de "
        "linguagem. Nada é guardado: a pessoa confirma em `POST /diario`."
    ),
    responses=respostas(403, 413, 422, 429, 503),
    dependencies=[Depends(limite_de_chat)],
)
def sugerir_pela_voz(
    usuario: UsuarioDep, c: ConteinerDep, audio: Annotated[UploadFile, File()]
) -> SugestaoDeHumor:
    anexo = identificar_anexo(audio.filename or "audio", audio.file.read(TAMANHO_MAXIMO_DO_ANEXO + 1))
    return SugestaoDeHumor.model_validate(c.diario.sugerir(usuario.id, anexo))


@diario.delete("/diario", status_code=status.HTTP_204_NO_CONTENT, summary="Apagar o diário inteiro")
def apagar_diario(usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.diario.apagar_tudo(usuario.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@diario.delete(
    "/diario/{registro_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar um registro",
    responses=respostas(404),
)
def apagar_registro(registro_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.diario.apagar(usuario.id, registro_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
