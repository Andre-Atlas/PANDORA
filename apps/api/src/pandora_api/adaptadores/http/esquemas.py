"""Esquemas do contrato. Valores em centavos inteiros; taxas em decimal (string no JSON)."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import IntEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from pandora_api.dominio.calendario import TipoDeMudanca
from pandora_api.dominio.casal import MAXIMO_DE_METAS, SituacaoDoPainel
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.conversa import Veredito
from pandora_api.dominio.cuidado import TAMANHO_DA_DICA, Item, MotivoDoAlerta, SituacaoDoAcesso
from pandora_api.dominio.decisoes import TipoDeDecisao
from pandora_api.dominio.divida import Modalidade, OrigemDivida, TipoAlerta
from pandora_api.dominio.espera import Decisao, SituacaoDaEspera, TipoDeEspera
from pandora_api.dominio.extrato import StatusExtrato
from pandora_api.dominio.humor import CausaDoHumor, OrigemDoRegistro
from pandora_api.dominio.loja import CodigoDoSinal, RiscoDaLoja, SituacaoDoSinal
from pandora_api.dominio.open_finance import StatusConexao
from pandora_api.dominio.perfil import Envelope, Preocupacao, TipoRenda
from pandora_api.dominio.plano import Metodo as MetodoPlano
from pandora_api.dominio.repasse import TipoReferencia
from pandora_api.dominio.rescisao import CausaDaSaida, SituacaoDoItem
from pandora_api.dominio.reserva import Classe
from pandora_api.dominio.score import Componente
from pandora_api.dominio.suitability import PerfilDeInvestidor
from pandora_api.dominio.transacao import Categoria, FormaPagamento, OrigemCategoria
from pandora_api.dominio.travas import SituacaoTrava, TipoTrava
from pandora_api.dominio.usuario import TAMANHO_MINIMO_SENHA
from pandora_api.dominio.vinculo import TAMANHO_DO_NOME, SituacaoVinculo, TipoAviso


class Esquema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Sistema ---------------------------------------------------------------


class Saude(Esquema):
    status: Literal["ok"] = "ok"
    versao: str


# --- Conta e sessão --------------------------------------------------------


class Cadastro(Esquema):
    email: EmailStr
    senha: str = Field(min_length=TAMANHO_MINIMO_SENHA, max_length=128)


class Credenciais(Esquema):
    email: EmailStr
    senha: str = Field(max_length=128)


class UsuarioSaida(Esquema):
    id: UUID
    email: EmailStr
    criado_em: datetime


class SessaoSaida(Esquema):
    token: str = Field(description="Envie em `Authorization: Bearer <token>`. Só é mostrado agora.")
    tipo: Literal["Bearer"] = "Bearer"
    expira_em: datetime


# --- Consentimento (LGPD) --------------------------------------------------


class ConsentimentoEntrada(Esquema):
    finalidade: Finalidade
    versao_termo: str = Field(min_length=1, max_length=40, examples=["2026-11"], description="Versão do termo aceito.")


class ConsentimentoSaida(Esquema):
    id: UUID
    finalidade: Finalidade
    versao_termo: str
    aceito_em: datetime
    revogado_em: datetime | None
    ativo: bool


# --- Open Finance (RF01) ---------------------------------------------------


class TokenOpenFinanceEntrada(Esquema):
    conexao_id: UUID | None = Field(
        None, description="Para reabrir uma conexão existente (ex.: o banco pediu um código)."
    )


class TokenOpenFinanceSaida(Esquema):
    token: str = Field(description="Chave da tela de conexão (Pluggy Connect). Vale 30 minutos.")


class CredenciaisOpenFinanceEntrada(Esquema):
    client_id: str = Field(min_length=1, max_length=200, description="Client ID pessoal no painel da Pluggy.")
    client_secret: str = Field(min_length=1, max_length=200, description="Client Secret pessoal no painel da Pluggy.")

    @model_validator(mode="before")
    @classmethod
    def _limpar_espacos(cls, dados):
        if isinstance(dados, dict):
            for campo in ("client_id", "client_secret"):
                if isinstance(dados.get(campo), str):
                    dados[campo] = dados[campo].strip()
        return dados


class CredenciaisOpenFinanceSaida(Esquema):
    configurada: bool
    origem: Literal["pessoal", "servidor", "nenhuma"]
    client_id_dica: str | None = Field(
        None, description="Prefixo e sufixo mascarados do Client ID pessoal, quando houver."
    )
    atualizada_em: datetime | None = None


class ConexaoEntrada(Esquema):
    item_id: UUID = Field(description="O `item.id` que a tela de conexão devolve em `onSuccess`.")


class ConexaoSaida(Esquema):
    id: UUID
    item_id: UUID
    instituicao: str
    ambiente_de_testes: bool = Field(description="Banco de mentira do sandbox: os dados não são reais.")
    status: StatusConexao
    criada_em: datetime
    sincronizada_em: datetime | None = Field(description="Última importação concluída.")
    transacoes_importadas: int | None = Field(description="Quantas entraram na última importação.")
    avisos: list[str] = Field(default_factory=list)


class AvisoDoAgregador(Esquema):
    """O corpo do webhook da Pluggy. Só o identificador é usado, e apenas como sinal para reler os dados."""

    model_config = ConfigDict(extra="ignore")

    event: str = Field(max_length=80)
    item_id: UUID | None = Field(None, alias="itemId")


class AvisoRecebido(Esquema):
    recebido: Literal[True] = True


# --- Cálculo determinístico ------------------------------------------------


class EntradaCalculo(Esquema):
    nome: str = Field(examples=["Renda do mês"])
    valor: str = Field(examples=["R$ 2.850,00"])


class Calculo(Esquema):
    """Presente em todo valor que vem do motor determinístico (RNF03).

    O front mostra o selo "Calculado" só quando este bloco existe.
    """

    fonte: Literal["motor_deterministico"] = "motor_deterministico"
    entradas: list[EntradaCalculo] = Field(description="Valores usados no cálculo (#65).")


# --- Transações (rascunho do esquema único) --------------------------------


class ParcelaSaida(Esquema):
    numero: int = Field(ge=1)
    total: int = Field(ge=1)


class TransacaoSaida(Esquema):
    """`versao_modelo` diz quem categorizou: `lightgbm-…` (modelo) ou `regras-…` (descrição desconhecida)."""

    id: UUID
    conta_id: str
    data_hora: datetime
    valor_centavos: int = Field(description="Negativo para saída, positivo para entrada.")
    forma_pagamento: FormaPagamento
    descricao_mascarada: str = Field(description="Sem nome, CPF ou conta (RNF01).")
    mcc: str | None = Field(None, pattern=r"^\d{4}$")
    categoria: Categoria
    origem_categoria: OrigemCategoria
    confianca_categoria: float | None = Field(None, ge=0, le=1)
    versao_modelo: str | None = None
    essencial: bool = Field(description="Faz parte do Mínimo Existencial (Lei 14.181/2021).")
    parcela: ParcelaSaida | None = None


class PaginaTransacoes(Esquema):
    itens: list[TransacaoSaida]
    total: int
    pagina: int
    por_pagina: int


class CorrecaoCategoria(Esquema):
    categoria: Categoria


# --- Raio-X ----------------------------------------------------------------


class GastoPorCategoria(Esquema):
    categoria: Categoria
    total_centavos: int = Field(description="Saídas do mês nesta categoria, em valor positivo.")
    essencial_centavos: int = Field(description="Parte do total que é Mínimo Existencial.")


class NegocioDoMesSaida(Esquema):
    entradas_centavos: int = Field(description="Recebido de clientes do MEI.")
    saidas_centavos: int = Field(description="Guia do MEI e insumos.")
    guia_centavos: int
    resultado_centavos: int
    entradas_pessoais_centavos: int
    gastos_pessoais_centavos: int


class RaioX(Esquema):
    mes: str = Field(pattern=r"^\d{4}-\d{2}$", examples=["2026-10"])
    renda_centavos: int = Field(description="Tudo o que entrou como renda no mês: salário e outras entradas.")
    salario_centavos: int = Field(
        0,
        description=(
            "Parte da renda que se repete em meses diferentes, do mesmo pagador e com valor parecido, ou que diz "
            "ser salário. Zero quando não deu para reconhecer."
        ),
    )
    outras_entradas_centavos: int = Field(0, description="Renda que não é salário: Pix da família, reembolso, venda.")
    minimo_existencial_centavos: int = Field(
        description="Soma dos gastos essenciais do mês. Protegido: nenhum plano mexe nesse valor."
    )
    folga_centavos: int = Field(
        description=(
            "Salário menos Mínimo Existencial; a renda inteira quando o mês não tem salário reconhecido. "
            "Negativa quando o essencial não cabe."
        )
    )
    gastos_centavos: int = Field(0, description="Soma dos gastos do mês, com a fatura sem detalhe.")
    fatura_sem_detalhe_centavos: int = Field(
        0,
        description=(
            "Pagamento de fatura num mês sem nenhuma compra no cartão: conta como gasto até a fatura ser enviada. "
            "Zero quando as compras do cartão estão no app."
        ),
    )
    salario_esperado_centavos: int | None = Field(
        None,
        description=(
            "Só no mês que ainda corre e enquanto o salário não entrou: a mediana do salário dos até três meses "
            "anteriores. Não está somado em `renda_centavos`."
        ),
    )
    essencial_esperado_centavos: int | None = Field(
        None, description="Com salário esperado: média do essencial dos até três meses anteriores com lançamentos."
    )
    a_guardar_centavos: int | None = Field(
        None, description="Essencial esperado menos o já pago no mês, nunca negativo. Nulo sem essencial esperado."
    )
    margem_folga_centavos: int | None = Field(
        None,
        description=(
            "Salário esperado menos todos os gastos do mês e menos o que guardar para o essencial. Pode ser "
            "negativa. Nula sem salário esperado."
        ),
    )
    encargos_centavos: int = Field(
        description="Do que saiu no mês, só juros, multa, IOF, anuidade e tarifas, reconhecidos pela descrição."
    )
    negocio: NegocioDoMesSaida | None = Field(
        None, description="Dinheiro do MEI separado do pessoal; nulo sem guia do MEI nem recebimento de cliente."
    )
    gastos: list[GastoPorCategoria] = Field(
        description="Da maior para a menor. Sem RENDA, TRANSFERENCIA (inclui pagar a fatura inteira) e INVESTIMENTO."
    )
    calculo: Calculo


# --- Upload de extrato -----------------------------------------------------


class ExtratoSaida(Esquema):
    id: UUID
    nome_arquivo: str
    status: StatusExtrato
    transacoes_importadas: int | None = None
    avisos: list[str] = Field(default_factory=list, description="Ex.: linhas que não deu para ler. Nada é inventado.")
    recebido_em: datetime


# --- Dívidas, score e plano ------------------------------------------------

Centavos = Annotated[int, Field(ge=0, le=100_000_000_000)]
Taxa = Annotated[Decimal, Field(ge=0, le=100_000, decimal_places=4)]


class AlertaDivida(Esquema):
    tipo: TipoAlerta
    mensagem: str


class DividaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    credor: str = Field(min_length=1, max_length=120, examples=["Banco Alfa · cartão"])
    modalidade: Modalidade
    saldo_centavos: Centavos
    cet_anual: Taxa | None = Field(None, description="Custo Efetivo Total ao ano, em %. Está no contrato e na fatura.")
    juros_mensal: Annotated[Decimal, Field(ge=0, le=1000, decimal_places=4)] | None = Field(
        None, description="Alternativa ao CET: a taxa de juros ao mês, em %. Convertida para o ano."
    )
    parcela_mensal_centavos: Centavos | None = None
    parcelas_restantes: int | None = Field(None, ge=0, le=600)
    saldo_original_centavos: Centavos | None = Field(
        None, description="No rotativo, o valor da dívida antes dos juros: serve para conferir o teto de 100%."
    )
    dias_atraso: int = Field(0, ge=0, le=36_500)


class DividaAlteracao(Esquema):
    """Só muda o que for enviado; `null` apaga o campo."""

    model_config = ConfigDict(extra="forbid")

    credor: str | None = Field(None, min_length=1, max_length=120)
    modalidade: Modalidade | None = None
    saldo_centavos: Centavos | None = None
    cet_anual: Taxa | None = None
    juros_mensal: Annotated[Decimal, Field(ge=0, le=1000, decimal_places=4)] | None = None
    parcela_mensal_centavos: Centavos | None = None
    parcelas_restantes: int | None = Field(None, ge=0, le=600)
    saldo_original_centavos: Centavos | None = None
    dias_atraso: int | None = Field(None, ge=0, le=36_500)


class PropostaDeRenovacao(Esquema):
    model_config = ConfigDict(extra="forbid")

    troco_centavos: Centavos = Field(description="O dinheiro que cairia na conta.")
    parcelas: int = Field(ge=1, le=600)
    parcela_mensal_centavos: int = Field(gt=0, le=100_000_000_000)


class TrocaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    divida_ids: list[UUID] | None = Field(
        None, min_length=1, max_length=50, description="Padrão: as que custam mais que o empréstimo novo."
    )
    juros_mensal: Decimal | None = Field(
        None,
        ge=0,
        le=30,
        decimal_places=4,
        description="Juros oferecidos, em % ao mês. Padrão: os do consignado que a pessoa já tem.",
    )
    prazo_meses: int = Field(36, ge=1, le=360)
    margem_livre_centavos: int | None = Field(None, ge=0, le=100_000_000_000)
    limite_novo_centavos: int = Field(
        50_000, ge=0, le=100_000_000_000, description="Limite do cheque especial que a pessoa vai pedir."
    )
    juros_portabilidade_mensal: Decimal | None = Field(
        None, ge=0, le=30, decimal_places=4, description="Juros oferecidos na portabilidade, em % ao mês."
    )


class DividaDaTrocaSaida(Esquema):
    divida_id: UUID
    credor: str
    modalidade: Modalidade
    saldo_centavos: int
    juros_mensal_percentual: Decimal
    mensal_centavos: int
    so_juros: bool = Field(description="Sem parcela: o pagamento do mês é só juro e o saldo não cai.")
    meses_restantes: int | None = Field(description="Nulo quando, no ritmo de hoje, não acaba.")
    taxa_estimada: bool


class DividasNoPrazo(Esquema):
    pago_centavos: int
    juros_centavos: int
    ainda_deve_centavos: int


class EmprestimoNovoSaida(Esquema):
    valor_centavos: int
    juros_mensal_percentual: Decimal
    taxa_informada: bool = Field(description="False quando a taxa é a do consignado que a pessoa já tem.")
    meses: int
    parcela_centavos: int
    juros_centavos: int
    total_centavos: int


class PagandoOMesmoSaida(Esquema):
    meses: int
    juros_centavos: int


class PortabilidadeSaida(Esquema):
    divida_id: UUID
    credor: str
    parcela_atual_centavos: int
    parcela_nova_centavos: int
    meses: int
    juros_atuais_centavos: int
    juros_novos_centavos: int


class SeOLimiteVoltarSaida(Esquema):
    limite_novo_centavos: int
    mensal_centavos: int = Field(description="Parcela nova mais os juros do cheque especial usado de novo.")
    divida_total_centavos: int


class TrocaSaida(Esquema):
    dividas: list[DividaDaTrocaSaida]
    mensal_hoje_centavos: int
    acaba_em_meses: int | None
    no_prazo: DividasNoPrazo = Field(description="As dívidas de hoje, no mesmo prazo do empréstimo novo.")
    novo: EmprestimoNovoSaida
    diferenca_mensal_centavos: int = Field(description="Positiva quando o mês fica mais leve.")
    cabe_na_margem: bool | None
    pagando_o_mesmo: PagandoOMesmoSaida | None
    portabilidades: list[PortabilidadeSaida]
    se_o_limite_voltar: SeOLimiteVoltarSaida | None = Field(
        description="Vem quando há cheque especial na troca: reduzir o limite é condição."
    )
    avisos: list[str]
    calculo: Calculo


class JurosPagosSaida(Esquema):
    meses: int
    parcela_centavos: int
    emprestado_centavos: int
    saldo_centavos: int
    pago_centavos: int
    abatido_centavos: int
    juros_centavos: int
    percentual_do_emprestado: Decimal
    calculo: Calculo


class ContrapropostaSaida(Esquema):
    divida_id: UUID
    credor: str
    parcela_centavos: int | None = Field(description="Nulo quando não sobra renda para propor uma parcela.")
    meses: int | None = Field(description="Meses para quitar com a proposta.")
    comeca_em: str | None = Field(description="AAAA-MM, quando o plano só chega a esta dívida depois.")
    taxa_proposta_anual: Decimal | None
    texto: str = Field(description="Mensagem pronta para copiar, com os dados pessoais em branco.")
    observacoes: list[str]
    calculo: Calculo


class SimulacaoDeRenovacao(Esquema):
    parcelas_atuais: int
    parcela_atual_centavos: int
    falta_pagar_centavos: int
    pagaria_centavos: int
    a_mais_centavos: int = Field(description="Negativo quando a proposta sai mais barata no total.")
    custo_alem_do_troco_centavos: int = Field(description="Pago a mais, descontado o dinheiro recebido.")
    meses_a_mais: int
    cet_do_troco_anual: Decimal | None = Field(
        description="Em % ao ano. Nulo sem troco ou quando algum mês fica mais barato que hoje."
    )
    media_bcb_cet_anual: Decimal | None
    serie_sgs: str | None
    calculo: Calculo


class DividaSaida(Esquema):
    id: UUID
    credor: str
    modalidade: Modalidade
    origem: OrigemDivida
    saldo_centavos: int
    parcela_mensal_centavos: int | None
    parcelas_restantes: int | None
    saldo_original_centavos: int | None
    cet_anual: Decimal | None = Field(description="Custo efetivo total ao ano, em %. `null` quando não informado.")
    media_bcb_cet_anual: Decimal | None = Field(None, description="Média do BCB para a modalidade, em % ao ano.")
    serie_sgs: str | None = Field(None, examples=["22022"])
    data_da_media: date | None = None
    dias_atraso: int = Field(ge=0)
    servico_essencial: bool = Field(description="Ex.: luz e água, com risco de corte.")
    nota: str | None = Field(None, description="Ressalva sobre um dado importado do banco.")
    atualizada_em: datetime
    alertas: list[AlertaDivida]
    calculo: Calculo


class ComponenteScore(Esquema):
    nome: Componente
    valor: int = Field(ge=0, le=100)
    peso: Decimal
    detalhe: str


class Score(Esquema):
    valor: int = Field(ge=0, le=100)
    componentes: list[ComponenteScore]
    ausentes: list[str] = Field(description="O que falta informar para o score ficar completo.")
    calculo: Calculo


class PlanoEntrada(Esquema):
    metodo: MetodoPlano


class ItemPlano(Esquema):
    posicao: int = Field(ge=1)
    divida_id: UUID
    credor: str
    saldo_centavos: int
    motivo: str = Field(examples=["Maior custo total (CET)"])
    pagamento_primeiro_mes_centavos: int


class ResultadoDoMetodo(Esquema):
    metodo: MetodoPlano
    quita: bool = Field(description="False quando a folga não paga as dívidas em 30 anos.")
    meses: int | None
    juros_centavos: int | None


class Plano(Esquema):
    metodo: MetodoPlano
    minimo_existencial_centavos: int
    folga_mensal_centavos: int
    total_dividas_centavos: int
    soma_parcelas_centavos: int
    deficit_vital_centavos: int = Field(description="Quanto os gastos essenciais passam da renda.")
    requer_repactuacao: bool = Field(description="Indício de que vale pedir a repactuação da Lei 14.181/2021.")
    ordem: list[ItemPlano]
    resultado: ResultadoDoMetodo
    comparacao: ResultadoDoMetodo = Field(description="O outro método, com os mesmos dados.")
    alertas: list[str]
    calculo: Calculo


# --- Previsão de caixa e orçamento -----------------------------------------


class EnvelopeSaida(Esquema):
    envelope: Envelope
    nome: str
    valor_centavos: int | None = Field(description="O informado ou, sem ele, a média. Nulo quando não há nenhum.")
    no_extrato_centavos: int | None
    informado_centavos: int | None


class DividaNaSobra(Esquema):
    divida_id: UUID
    credor: str
    modalidade: Modalidade
    pagar_centavos: int = Field(description="Quanto do que sobra vai para ela no primeiro mês.")
    motivo: str


class DividaForaDoPlano(Esquema):
    divida_id: UUID
    credor: str
    pago_hoje_centavos: int | None = Field(description="Parcela que a pessoa informou, separada da sobra.")
    orientacao: str


class OrcamentoEmEnvelopesSaida(Esquema):
    meses: list[str] = Field(description="Meses dos extratos usados na média.")
    renda_centavos: int
    envelopes: list[EnvelopeSaida]
    essenciais_centavos: int = Field(description="Mínimo Existencial: sai antes de qualquer dívida.")
    nao_distribuido_centavos: int = Field(description="Gasto declarado no perfil que não está em envelope.")
    sobra_centavos: int = Field(description="Renda menos essenciais. Negativa quando o essencial não cabe.")
    dividas: list[DividaNaSobra] = Field(description="Na ordem de pagamento (Avalanche).")
    fora_do_plano: list[DividaForaDoPlano]
    alertas: list[str]
    calculo: Calculo


class ResumoSemanalSaida(Esquema):
    desde: date
    ate: date
    lancamentos: int
    entrou_centavos: int
    gasto_centavos: int
    essencial_centavos: int
    apostas: int
    apostas_centavos: int
    maior_categoria: Categoria | None
    maior_categoria_centavos: int
    ultimo_lancamento: date | None
    texto: str = Field(description="A semana numa mensagem só, para ler ou ouvir.")
    calculo: Calculo


class ChequeEspecialEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    conta_id: str | None = Field(
        None, max_length=200, description="Padrão: a conta que tem cobrança de cheque especial."
    )
    saldo_centavos: int | None = Field(
        None,
        ge=-100_000_000_000,
        le=100_000_000_000,
        description="Saldo da conta hoje, sem somar o limite: negativo se está no cheque especial.",
    )
    meses: Literal[3, 12] = 12


class ContaDoExtratoSaida(Esquema):
    conta_id: str
    nome: str
    lancamentos: int
    ultimo: date
    cobrancas_do_cheque: int = Field(description="Lançamentos de juros, IOF ou tarifa do cheque especial.")


class SaldoDoDiaSaida(Esquema):
    data: date
    saldo_centavos: int = Field(description="No fim do dia, sem o limite.")


class MesNoVermelhoSaida(Esquema):
    mes: str
    dias: int
    dias_no_vermelho: int
    pior_saldo_centavos: int
    juros_centavos: int | None
    completo: bool = Field(description="O extrato cobre o mês inteiro.")


class TaxaDoChequeSaida(Esquema):
    mensal_percentual: Decimal
    origem: Literal["sua_divida", "media_bcb"]
    referencia: date | None = Field(description="Data do dado do Banco Central (SGS 25463).")


class CustoDoVermelhoSaida(Esquema):
    no_periodo_centavos: int
    por_mes_centavos: int
    por_ano_centavos: int
    por_dia_no_vermelho_centavos: int
    iof_no_periodo_centavos: int = Field(description="Estimativa do IOF do período (Decreto 6.306/2007).")
    iof_por_ano_centavos: int


class RaioXDoChequeSaida(Esquema):
    desde: date
    ate: date
    dias: list[SaldoDoDiaSaida]
    meses: list[MesNoVermelhoSaida]
    mes_de_referencia: MesNoVermelhoSaida | None = Field(description="O último mês que o extrato cobre inteiro.")
    dias_no_vermelho: int
    taxa: TaxaDoChequeSaida | None
    media_bcb: TaxaDoChequeSaida | None
    custo: CustoDoVermelhoSaida | None = Field(description="Estimativa dos juros; o IOF vem em campos próprios.")
    custo_na_media_por_ano_centavos: int | None
    teto_mensal_percentual: Decimal = Field(description="Resolução CMN 4.765/2019.")
    acima_do_teto: bool
    cobrado_no_extrato_centavos: int = Field(
        description="Juros, IOF e tarifas do cheque especial que aparecem nos lançamentos do período."
    )
    volta_ao_azul_dia: int | None = Field(description="Dia do mês em que a conta costuma voltar ao positivo.")
    volta_ao_vermelho_dia: int | None
    observacoes: list[str]
    calculo: Calculo


class ChequeEspecialSaida(Esquema):
    contas: list[ContaDoExtratoSaida]
    conta_id: str
    saldo_do_perfil: bool = Field(description="O saldo usado foi o guardado no perfil.")
    analise: RaioXDoChequeSaida | None = Field(description="Nulo enquanto falta o saldo da conta.")


class CalendarioEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    contas: list[Annotated[str, Field(max_length=200)]] | None = Field(
        None, min_length=1, max_length=10, description="Padrão: todas as contas do extrato, sem o cartão."
    )
    saldo_centavos: int | None = Field(
        None,
        ge=-100_000_000_000,
        le=100_000_000_000,
        description="Quanto há hoje somando as contas, sem o limite. Padrão: o saldo do perfil, com todas as contas.",
    )


class MovimentoSaida(Esquema):
    descricao: str
    valor_centavos: int


class DiaDoCalendarioSaida(Esquema):
    data: date
    saldo_centavos: int
    movimentos: list[MovimentoSaida] = Field(
        description="Os lançamentos que se repetem; o resto do dinheiro entra no saldo pela média."
    )


class ProximoVermelhoSaida(Esquema):
    data: date
    falta_centavos: int = Field(description="O pior saldo até voltar ao positivo, sem o sinal.")
    volta_ao_azul: date | None
    em_dias: int
    avisar: bool = Field(description="Faltam 5 dias ou menos.")


class MudancaDeDataSaida(Esquema):
    tipo: TipoDeMudanca
    descricao: str
    valor_centavos: int
    de: date
    para: date
    entrada: str = Field(description="O que entra na data nova.")
    economia_centavos: int | None = Field(description="Juros a menos no período; `null` sem a taxa.")
    dias_a_menos: int


class AntecipacaoSaida(Esquema):
    """Pagar mais cedo, logo depois do salário, quando isso custa mais."""

    descricoes: list[str]
    ate_dia: int
    juros_a_mais_centavos: int | None
    dias_a_mais: int


class ResumoDoCalendarioSaida(Esquema):
    dias_no_vermelho: int
    juros_centavos: int | None = Field(description="Estimativa, sem o IOF.")


class CalendarioSaida(Esquema):
    dias: list[DiaDoCalendarioSaida]
    saldo_inicial_centavos: int
    situacao: ResumoDoCalendarioSaida
    pior_saldo_centavos: int
    volta_ao_azul: date | None = Field(description="Só quando o saldo informado é negativo.")
    proximo_vermelho: ProximoVermelhoSaida | None
    mudancas: list[MudancaDeDataSaida] = Field(description="Só as que diminuem o que fica negativo.")
    com_as_mudancas: ResumoDoCalendarioSaida | None
    antecipacao: AntecipacaoSaida | None
    taxa: TaxaDoChequeSaida | None
    contas: list[str] = Field(description="Nomes das contas que entraram na previsão.")
    observacoes: list[str]
    calculo: Calculo


class SituacaoDoCalendarioSaida(Esquema):
    contas: list[ContaDoExtratoSaida]
    saldo_do_perfil: bool = Field(description="O saldo usado foi o guardado no perfil.")
    calendario: CalendarioSaida | None = Field(description="`null` enquanto falta o saldo.")


class Horizonte(IntEnum):
    DIAS_30 = 30
    DIAS_60 = 60
    DIAS_90 = 90


class PontoPrevisao(Esquema):
    data: date
    entradas_centavos: int
    saidas_centavos: int
    saldo_previsto_centavos: int
    faixa_inferior_centavos: int
    faixa_superior_centavos: int


class LancamentoRecorrente(Esquema):
    descricao: str
    valor_centavos: int
    intervalo: Literal["mensal", "semanal"]
    proximas: list[date]


class ContaQuePesaSaida(Esquema):
    descricao: str
    valor_centavos: int = Field(description="Quanto sai.")
    data: date


class FuroDeCaixaSaida(Esquema):
    data: date
    falta_centavos: int = Field(description="Quanto separar para o saldo previsto não ficar negativo.")
    dias_de_antecedencia: int = Field(description="De hoje até o furo; negativo quando a partida é no passado.")
    causas: list[ContaQuePesaSaida] = Field(description="As maiores contas esperadas antes do furo.")


class Previsao(Esquema):
    horizonte_dias: Horizonte
    pontos: list[PontoPrevisao]
    saldo_inicial_centavos: int
    saldo_informado: bool = Field(description="False: a previsão parte de zero e mostra só a variação.")
    probabilidade_furo: float = Field(
        ge=0,
        le=1,
        description="Com saldo informado: chance de ficar negativo. Sem ele: de as saídas passarem as entradas.",
    )
    dia_do_furo: date | None = Field(description="Só vem quando o saldo de partida foi informado.")
    furo: FuroDeCaixaSaida | None = None
    alerta_furo: str | None = Field(None, description="Texto sem culpar a pessoa.")
    recorrentes: list[LancamentoRecorrente]
    faturas: list[FaturaPrevistaSaida] = Field(
        default_factory=list, description="Faturas de cartão que vencem no período, para os cartões cadastrados."
    )
    observacoes: list[str]
    calculo: Calculo


class DiaDaSemanaSaida(Esquema):
    dia: int = Field(ge=0, le=6, description="0 = segunda … 6 = domingo.")
    quantidade: int
    valor_centavos: int
    percentual: Decimal = Field(description="Parte do total.")


class CompromissoSaida(Esquema):
    descricao: str
    valor_centavos: int
    parcela: int | None = Field(description="Número da parcela no mês, quando vem do extrato.")
    total: int | None
    origem: Literal["extrato", "divida"]


class ComprometidoSaida(Esquema):
    mes: str
    total_centavos: int
    piso_centavos: int | None
    percentual_do_piso: Decimal | None
    itens: list[CompromissoSaida] = Field(description="Do maior valor para o menor.")
    calculo: Calculo


class AssinaturaSaida(Esquema):
    descricao: str
    valor_centavos: int = Field(description="A cobrança mais recente.")
    meses_vistos: int = Field(description="Em quantos meses do extrato ela apareceu.")
    ultima: date


class MesDaLinhaSaida(Esquema):
    mes: str
    total_centavos: int
    quantas: int
    percentual_da_renda: Decimal | None
    terminam: list[str] = Field(description="Compras cuja última parcela cai neste mês.")


class DivisaoSaida(Esquema):
    renda_centavos: int
    essencial_centavos: int
    desejos_centavos: int
    guardar_centavos: int
    essencial_medido_centavos: int = Field(description="O Mínimo Existencial medido ou informado, para comparar.")


class PixNoCreditoSaida(Esquema):
    quantidade: int = Field(description="Pares de valor adicionado pelo cartão e Pix enviado no mesmo dia.")
    total_centavos: int
    meses: list[str] = Field(description="Meses (AAAA-MM) em que houve Pix no Crédito, dos últimos 6.")
    ultimo: date


class PrimeiraFaturaSaida(Esquema):
    renda_centavos: int | None
    assinaturas: list[AssinaturaSaida] = Field(description="Da mais cara para a mais barata.")
    linha: list[MesDaLinhaSaida] = Field(
        description="Do mês que vem até a última parcela, no máximo 12 meses; o corrente entra se faltar cobrança."
    )
    divisao: DivisaoSaida | None = Field(description="50/30/20 sobre a renda: um ponto de partida.")
    pix_no_credito: PixNoCreditoSaida | None = Field(
        default=None,
        description="Pix pagos com o limite do cartão, que costumam ter juros ou tarifa na fatura. Nulo sem nenhum.",
    )
    calculo: Calculo


class MinimoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    fatura_centavos: int = Field(gt=0, le=100_000_000_00)
    minimo_centavos: int | None = Field(
        None, gt=0, le=100_000_000_00, description="O pagamento mínimo escrito na fatura. Padrão: 15%."
    )


class MinimoSaida(Esquema):
    fatura_centavos: int
    minimo_centavos: int
    minimo_informado: bool
    taxa_anual_pct: Decimal
    referencia: date = Field(description="Mês da taxa média do rotativo no Banco Central.")
    no_rotativo_centavos: int
    juros_do_mes_centavos: int
    proxima_centavos: int = Field(description="A parte não paga um mês depois, sem compras novas, IOF ou multa.")
    teto_dos_juros_centavos: int = Field(description="Lei 14.690/2023: juros não passam do valor no rotativo.")
    maximo_total_centavos: int
    meses_ate_o_teto: int | None
    calculo: Calculo


# --- A saída do emprego (RF08, RF13, RF14) ----------------------------------

_Centavos = Annotated[int, Field(ge=0, le=100_000_000_00)]
_CentavosPositivos = Annotated[int, Field(gt=0, le=100_000_000_00)]


class ItemDaRescisaoSaida(Esquema):
    codigo: str
    titulo: str
    situacao: SituacaoDoItem
    no_documento_centavos: int | None
    esperado_centavos: int | None = Field(description="O que dá para calcular do salário e das datas.")
    explicacao: str
    base_legal: str
    link: str


class ParagrafoSaida(Esquema):
    texto: str
    base_legal: str
    link: str


class FgtsDaRescisaoSaida(Esquema):
    saque_aniversario: bool | None
    saldo_centavos: int | None
    alienado_centavos: int | None = Field(description="Comprometido com a antecipação do saque-aniversário.")
    livre_centavos: int | None = Field(description="Saldo menos o comprometido. Continua na conta.")
    multa_centavos: int | None
    volta_valeria_em: date | None = Field(description="Quando valeria a volta ao saque-rescisão pedida neste mês.")
    paragrafos: list[ParagrafoSaida]


class ConferenciaDaRescisaoSaida(Esquema):
    causa: CausaDaSaida
    salario_centavos: int | None
    admissao: date | None
    afastamento: date | None
    anos_completos: int | None
    aviso_dias: int | None
    contrato_ate: date | None
    itens: list[ItemDaRescisaoSaida]
    a_menor_centavos: int = Field(description="Soma do que aparece abaixo do esperado.")
    recebe_centavos: int | None = Field(description="Líquido da rescisão mais a multa do FGTS.")
    fgts: FgtsDaRescisaoSaida | None
    avisos: list[str]
    calculo: Calculo


class SeguroNoExtratoSaida(Esquema):
    parcela_centavos: int
    recebidas: int
    total: int | None
    restantes: int | None
    ultima: date


class DadosDaTransicaoSaida(Esquema):
    caixa_centavos: int | None = Field(description="Saldo mais reserva informados no perfil.")
    essencial_centavos: int | None
    seguro: SeguroNoExtratoSaida | None


class SituacaoDoCaixaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    caixa_centavos: _Centavos
    essencial_centavos: _CentavosPositivos
    parcela_do_seguro_centavos: _Centavos = 0
    parcelas_do_seguro: int = Field(0, ge=0, le=12, description="As que ainda vão entrar.")


class AjusteEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    descricao: str = Field(min_length=1, max_length=80)
    economia_centavos: _CentavosPositivos


class FolegoEntrada(SituacaoDoCaixaEntrada):
    ajustes: list[AjusteEntrada] = Field(default_factory=list, max_length=12)


class MesDoFolegoSaida(Esquema):
    numero: int
    entra_centavos: int
    sai_centavos: int
    sobra_no_fim_centavos: int


class FolegoSaida(Esquema):
    meses: Decimal = Field(description="Sem cortes.")
    meses_com_ajustes: Decimal | None
    essencial_com_ajustes_centavos: int
    passa_do_teto: bool = Field(description="O dinheiro dura 10 anos ou mais.")
    reavaliar_no_mes: int | None = Field(description="Primeiro mês sem seguro-desemprego.")
    sai_do_guardado_antes_centavos: int
    sai_do_guardado_depois_centavos: int
    linha: list[MesDoFolegoSaida]
    calculo: Calculo


class OpcaoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    tipo: TipoDeDecisao
    descricao: str = Field(max_length=80)
    valor_centavos: _CentavosPositivos
    carencia_meses: int | None = Field(None, ge=1, le=600)
    reducao_na_parcela_centavos: _CentavosPositivos | None = Field(None, description="Informada pelo banco.")
    juros_ao_mes_pct: Decimal | None = Field(None, ge=0, le=30, description="Do contrato, para estimar a redução.")
    parcelas_restantes: int | None = Field(None, ge=1, le=600)
    prazo_da_oferta: date | None = None


class DecisoesEntrada(SituacaoDoCaixaEntrada):
    opcoes: list[OpcaoEntrada] = Field(min_length=1, max_length=6)
    saida: date | None = Field(None, description="Quando saiu do emprego, para a regra dos 60 dias.")


class LinhaDaMatrizSaida(Esquema):
    tipo: TipoDeDecisao
    descricao: str
    valor_centavos: int
    percentual_do_caixa: Decimal
    liquidez: str
    risco: str
    meses_depois: Decimal
    reducao_na_parcela_centavos: int | None
    reducao_estimada: bool
    pede_espera: bool
    alertas: list[str]
    perguntas: list[str]


class MatrizSaida(Esquema):
    meses_hoje: Decimal
    linhas: list[LinhaDaMatrizSaida] = Field(description="Na ordem enviada: nenhuma é apontada como melhor.")
    espera_ate: date | None
    principio: str
    sem_indicacao: str
    criterios_para_guardar: str
    calculo: Calculo


class ComprasANoiteSaida(Esquema):
    meses: list[str]
    quantidade: int
    total_centavos: int
    media_mensal_centavos: int
    dias_da_semana: list[DiaDaSemanaSaida] = Field(description="Pelo dia em que a noite começou.")
    com_horario: int
    sem_horario: int = Field(description="Compras sem hora no extrato, fora da conta da noite.")


class SemanaDeComprasSaida(Esquema):
    desde: date
    ate: date
    total_centavos: int
    media_semanal_centavos: int | None


class RajadaDeComprasSaida(Esquema):
    dia: date
    quantidade: int
    lugares: int = Field(description="Destinos diferentes no dia.")
    total_centavos: int


class ImpulsoSaida(Esquema):
    noite: ComprasANoiteSaida | None = Field(description="Das 22h à 1h. Nulo sem compras com hora em mês fechado.")
    semana: SemanaDeComprasSaida | None = Field(description="Os 7 dias até o lançamento mais recente.")
    rajadas: list[RajadaDeComprasSaida] = Field(
        default_factory=list,
        description="Dias com várias compras pequenas não essenciais em lugares diferentes. Não depende da hora.",
    )
    calculo: Calculo


class PisoDeRendaSaida(Esquema):
    meses: list[str]
    piso_centavos: int
    tipica_centavos: int
    essencial_centavos: int
    disponivel_no_piso_centavos: int
    sobra_dos_meses_bons_centavos: int
    calculo: Calculo


# --- Apostas e lançamentos atípicos ----------------------------------------


class MesDeApostasSaida(Esquema):
    mes: str
    apostado_centavos: int
    premios_centavos: int
    perda_centavos: int


class ResumoApostas(Esquema):
    desde: date
    ate: date
    quantidade: int
    apostado_centavos: int
    premios_centavos: int
    perda_liquida_centavos: int
    renda_centavos: int
    percentual_da_renda: Decimal | None
    com_horario: int = Field(description="Quantas apostas têm hora registrada: base dos números por horário.")
    noturnas: int = Field(description="Entre 23h e 6h.")
    noturnas_centavos: int
    apos_receber: int = Field(description="Até 24 h depois de uma entrada de renda.")
    apos_receber_centavos: int
    dias_desde_a_ultima: int | None
    dias_da_semana: list[DiaDaSemanaSaida] = Field(description="Dias com apostas, do maior valor para o menor.")
    depois_da_proibicao: int = Field(description="Envios para apostas desde 25/09/2026 (MP 1.394/2026).")
    depois_da_proibicao_centavos: int
    meses: list[MesDeApostasSaida]
    operadoras: list[str]
    transacoes: list[TransacaoSaida] = Field(description="As 100 mais recentes.")
    aviso_legal: str
    versao_modelo: str = Field(description="Versão do detector de apostas usado.")
    calculo: Calculo


class LancamentoAtipico(Esquema):
    transacao: TransacaoSaida
    pontuacao: float = Field(ge=0, le=1, description="A partir de 0,80 o lançamento é tratado como atípico.")
    motivos: list[str]
    versao_modelo: str = Field(description="Versão do modelo de anomalias usado.")


# --- Travas voluntárias ----------------------------------------------------


class ReferenciaDoRepasse(Esquema):
    tipo: TipoReferencia
    valor_centavos: int
    credor: str | None = Field(description="Quando a comparação é com a parcela de uma dívida.")
    categoria: Categoria | None = Field(description="Quando é com o gasto mensal em uma categoria essencial.")


class AvisoDoRepasseSaida(Esquema):
    data_da_entrada: date | None = Field(description="Nulo no dia escolhido pela pessoa sem o valor no extrato.")
    entrada_centavos: int | None
    entradas_comparadas: int
    apostado_apos_centavos: int = Field(description="Até 24 h depois dos últimos recebimentos comparados.")
    referencia: ReferenciaDoRepasse | None
    proporcao_pct: int | None = Field(description="Apostado como percentual do valor de referência.")
    separar_centavos: int | None = Field(
        description="Quanto separar agora para o valor de referência, sem passar do que entrou."
    )
    pausa_noturna_ativa: bool
    calculo: Calculo


class SituacaoDoRepasse(Esquema):
    aviso: AvisoDoRepasseSaida | None = Field(description="Nulo quando não há o que avisar agora.")


class SaidaVigiadaSaida(Esquema):
    data_hora: datetime = Field(description="Meia-noite quando o extrato só informa o dia.")
    descricao: str
    valor_centavos: int = Field(description="Positivo: quanto saiu.")
    aposta: bool


class CreditoDeBeneficioSaida(Esquema):
    data_hora: datetime
    descricao: str
    valor_centavos: int
    saiu_centavos: int
    saidas: list[SaidaVigiadaSaida]
    calculo: Calculo


class CofreDoBeneficioSaida(Esquema):
    ligado: bool = Field(description="A pessoa pediu o aviso (trava `cofre_do_beneficio`).")
    limite_centavos: int = Field(description="Só saídas acima deste valor entram.")
    horas: int
    creditos: list[CreditoDeBeneficioSaida] = Field(description="Do mais novo para o mais antigo.")


class PixParaContestarSaida(Esquema):
    transacao_id: UUID
    data: date
    hora: time | None = Field(description="Nula quando o extrato só informa o dia.")
    valor_centavos: int
    destino: str = Field(description="Como aparece no extrato, sem dado pessoal.")
    pedir_ate: date


class ContestacaoDePixSaida(Esquema):
    prazo_dias: int = Field(description="Prazo para pedir a devolução, contado da data do Pix.")
    pix: list[PixParaContestarSaida] = Field(description="Os Pix enviados ainda no prazo, do mais novo ao mais antigo.")


class TravaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    tipo: TipoTrava
    resfriamento_horas: Literal[24, 48] = Field(24, description="Espera para desligar, escolhida ao ligar.")
    inicio: time | None = Field(None, description="Pausa noturna. Padrão: 23:00.")
    fim: time | None = Field(None, description="Pausa noturna. Padrão: 03:00.")
    dia_da_semana: int | None = Field(None, ge=0, le=6, description="Aviso pós-renda: 0 = segunda … 6 = domingo.")


class TravaSaida(Esquema):
    id: UUID
    tipo: TipoTrava
    resfriamento_horas: int
    inicio: time | None
    fim: time | None
    dia_da_semana: int | None
    criada_em: datetime
    situacao: SituacaoTrava
    desliga_em: datetime | None
    valendo_agora: bool
    contatos_avisados: int = Field(
        0, description="Só na resposta do pedido de desligamento: contatos de confiança que ficaram sabendo (RF16)."
    )


# --- Perfil, metas, reserva e perfil de investidor -------------------------


class PerfilEntrada(Esquema):
    """Só muda o que for enviado; `null` apaga o campo."""

    model_config = ConfigDict(extra="forbid")

    sentimento: int | None = Field(None, ge=1, le=5)
    preocupacao: Preocupacao | None = None
    tipo_renda: TipoRenda | None = None
    renda_mensal_centavos: Centavos | None = None
    gasto_essencial_centavos: Centavos | None = None
    reserva_centavos: Centavos | None = None
    saldo_atual_centavos: int | None = Field(None, ge=-100_000_000_000, le=100_000_000_000)
    envelopes: dict[Envelope, Centavos] | None = Field(
        None,
        description=(
            "Quanto separar por mês em cada envelope. Substitui a lista inteira; `null` apaga. O valor informado "
            "vale no lugar da média dos extratos e entra no Mínimo Existencial."
        ),
    )


class PerfilSaida(Esquema):
    sentimento: int | None = None
    preocupacao: Preocupacao | None = None
    tipo_renda: TipoRenda | None = None
    renda_mensal_centavos: int | None = None
    gasto_essencial_centavos: int | None = None
    reserva_centavos: int | None = None
    saldo_atual_centavos: int | None = None
    envelopes: dict[Envelope, int] | None = None
    atualizado_em: datetime | None = None


class MetaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=1, max_length=80)
    alvo_centavos: Annotated[int, Field(gt=0, le=100_000_000_000)]
    guardado_centavos: Centavos = 0
    prazo: date | None = None


class MetaAlteracao(Esquema):
    model_config = ConfigDict(extra="forbid")

    nome: str | None = Field(None, min_length=1, max_length=80)
    alvo_centavos: Annotated[int, Field(gt=0, le=100_000_000_000)] | None = None
    guardado_centavos: Centavos | None = None
    prazo: date | None = None


class MetaSaida(Esquema):
    id: UUID
    nome: str
    alvo_centavos: int
    guardado_centavos: int
    falta_centavos: int
    prazo: date | None
    aporte_mensal_necessario_centavos: int | None = Field(description="Sem contar rendimento.")
    criada_em: datetime


class CartaoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    apelido: str = Field(min_length=1, max_length=40)
    conta_id: str = Field(
        min_length=1, max_length=120, description="A conta do cartão, como aparece em `contas_para_cadastrar`."
    )
    dia_fechamento: int = Field(ge=1, le=31, description="Dia do mês em que a fatura fecha.")
    dia_vencimento: int = Field(ge=1, le=31, description="Dia do mês em que a fatura vence.")


class CartaoSaida(Esquema):
    id: UUID
    apelido: str
    conta_id: str
    dia_fechamento: int
    dia_vencimento: int
    criado_em: datetime


class ContaDeCartaoSaida(Esquema):
    conta_id: str
    lancamentos: int = Field(description="Quantos lançamentos de cartão de crédito há nesta conta.")


class CartoesSaida(Esquema):
    cartoes: list[CartaoSaida]
    contas_para_cadastrar: list[ContaDeCartaoSaida] = Field(
        description="Contas de cartão que aparecem nos lançamentos e ainda não têm fechamento e vencimento."
    )


class FaturaPrevistaSaida(Esquema):
    cartao_id: UUID
    apelido: str
    fechamento: date
    vencimento: date
    lancado_centavos: int = Field(description="Compras do ciclo que já estão nos lançamentos.")
    estimado_centavos: int = Field(description="O que o ritmo dos últimos ciclos sugere até o fechamento.")
    valor_centavos: int


class DegrauDaReserva(Esquema):
    prazo: str
    valor_centavos: int
    nivel: Decimal = Field(description="De 0 a 1.")
    meses_para_completar: int | None


class CompraEmEsperaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    descricao: str = Field(min_length=1, max_length=80)
    valor_centavos: Annotated[int, Field(gt=0, le=100_000_000_000)] = Field(
        description="Preço da compra, ou o dinheiro que o crédito entrega."
    )
    tipo: TipoDeEspera = TipoDeEspera.COMPRA
    parcela_centavos: Annotated[int, Field(gt=0, le=100_000_000_000)] | None = Field(
        None, description="Só no crédito, onde é obrigatória."
    )
    meses: Annotated[int, Field(ge=1, le=420)] | None = Field(None, description="Só no crédito, onde é obrigatório.")
    quita: list[UUID] = Field(
        default_factory=list, max_length=20, description="Só no crédito: dívidas que o dinheiro quitaria."
    )

    @model_validator(mode="after")
    def _conferir_o_credito(self):
        tem = (self.parcela_centavos is not None, self.meses is not None)
        if self.tipo == TipoDeEspera.CREDITO:
            if not all(tem):
                raise ValueError("Informe o valor da parcela e em quantos meses.")
            if self.parcela_centavos * self.meses < self.valor_centavos:
                raise ValueError("As parcelas somam menos que o valor recebido. Confira os números.")
        elif any(tem) or self.quita:
            raise ValueError("Parcela, meses e dívidas quitadas são só para oferta de crédito.")
        return self


class DecisaoDaCompra(Esquema):
    model_config = ConfigDict(extra="forbid")

    decisao: Decisao


class ImpactoDoCreditoSaida(Esquema):
    divida_hoje_centavos: int
    divida_depois_centavos: int
    parcelas_hoje_centavos: int
    parcelas_depois_centavos: int
    total_a_pagar_centavos: int
    custo_centavos: int = Field(description="Quanto se paga além do que se recebe.")
    juros_mensal_percentual: Decimal
    livre_no_mes_centavos: int | None = Field(description="O que sobra no mês já com a parcela nova.")
    quitado_centavos: int = Field(description="Saldo das dívidas que o crédito quitaria, já descontado.")


class CompraEmEsperaSaida(Esquema):
    id: UUID
    descricao: str
    valor_centavos: int
    criada_em: datetime
    libera_em: datetime
    situacao: SituacaoDaEspera
    decidida_em: datetime | None
    cabe_no_mes: bool | None = Field(
        description="Se o valor (no crédito, a parcela) cabe no que sobra no mês. Nulo sem orçamento."
    )
    tipo: TipoDeEspera
    parcela_centavos: int | None
    meses: int | None
    quita: list[UUID]
    impacto: ImpactoDoCreditoSaida | None = Field(description="Só em oferta de crédito ainda sem decisão.")


class SobraDoMesSaida(Esquema):
    folga_centavos: int = Field(description="Renda menos gastos essenciais.")
    parcelas_centavos: int
    metas_centavos: int = Field(description="O que as metas com prazo pedem por mês.")
    livre_centavos: int


class ComprasEmEsperaSaida(Esquema):
    itens: list[CompraEmEsperaSaida]
    sobra: SobraDoMesSaida | None
    calculo: Calculo


class ReservaSaida(Esquema):
    guardado_centavos: int
    guardado_informado: bool
    essencial_centavos: int
    dias_protegidos: int = Field(description="Dias de gastos essenciais que o guardado já cobre, com mês de 30 dias.")
    degraus: list[DegrauDaReserva]
    calculo: Calculo


class SimulacaoEntrada(Esquema):
    aporte_mensal_centavos: Annotated[int, Field(ge=0, le=100_000_000)]
    meses: int = Field(ge=1, le=360)
    valor_inicial_centavos: Centavos = 0


class ClasseSimulada(Esquema):
    classe: Classe
    nome: str
    garantia: str
    taxa_mensal_percentual: Decimal
    bruto_centavos: int
    imposto_centavos: int
    liquido_centavos: int
    poder_de_compra_centavos: int | None = Field(description="Em reais de hoje, pelo IPCA dos últimos 12 meses.")


class SimulacaoSaida(Esquema):
    meses: int
    aportado_centavos: int
    classes: list[ClasseSimulada]
    inflacao_anual_percentual: Decimal | None
    avisos: list[str]
    calculo: Calculo


class OpcaoSuitability(Esquema):
    id: str
    texto: str


class PerguntaSuitability(Esquema):
    id: str
    dimensao: str
    enunciado: str
    opcoes: list[OpcaoSuitability]


class SuitabilityEntrada(Esquema):
    respostas: dict[str, str] = Field(
        description="`{id da pergunta: id da opção}`, com todas as perguntas.", max_length=20
    )


class SuitabilitySaida(Esquema):
    perfil: PerfilDeInvestidor
    explicacao: str
    motivos: list[str]
    aviso: str
    versao: str
    respondido_em: datetime


# --- Chat com a Elpis ------------------------------------------------------


class PerguntaChat(Esquema):
    pergunta: str = Field(min_length=1, max_length=2000)
    conversa_id: UUID | None = None
    gerar_audio: bool = Field(False, description="Pedir também a resposta falada, quando o servidor souber falar.")


class PreparoDoChat(Esquema):
    pergunta: str = Field(min_length=12, max_length=2000, description="O que a pessoa digitou até agora.", repr=False)


class CitacaoSaida(Esquema):
    """Mesmo formato da `Citacao` do RAG (services/rag, generate/answer.py)."""

    n: int
    norma: str
    artigo: str | None
    link: str
    trecho: str
    pagina: int | None = None
    ressalva: str | None = Field(None, description="Aviso de vigência da norma, quando houver.")
    origem: Literal["corpus", "web"] = Field(
        "corpus",
        description=(
            "`corpus`: fonte do acervo curado do PANDORA. `web`: página oficial consultada agora "
            "(consulta monitorada), ainda não verificada pela curadoria."
        ),
    )
    consultado_em: str | None = Field(
        None, description="Data (AAAA-MM-DD) em que a página oficial foi consultada. Só vem com `origem` = `web`."
    )
    data_coleta: str | None = Field(
        None, description="Data ISO de coleta da fonte no corpus, quando disponível."
    )


class BoletoConferidoSaida(Esquema):
    suspeito: bool
    motivos: list[str]
    codigo_banco: str | None = None
    valor_centavos: int | None = None
    linha_valida: bool = Field(description="Tamanho e dígitos verificadores da linha digitável conferem.")


class PixConferidoSaida(Esquema):
    suspeito: bool
    motivos: list[str]
    tipo_chave: str | None = None
    valor_centavos: int | None = None
    recebedor: str | None = Field(None, description="Nome de quem recebe, mascarado.")


class VerificacaoSaida(Esquema):
    veredito: Veredito = Field(
        description=(
            "`pare`: há sinal de golpe. `sem_indicios`: foi lido e nada conhecido apareceu, o que não garante que é "
            "verdadeiro. `nao_lido`: não deu para ler, então nada foi conferido."
        )
    )
    lido: bool
    motivos: list[str]
    sinais: list[str] = Field(description="Sinais de pressão ou engenharia social achados no conteúdo.")
    boleto: BoletoConferidoSaida | None = None
    pix: PixConferidoSaida | None = None
    instrucao_oculta_bloqueada: bool = Field(
        False, description="O arquivo trazia um comando escondido para a IA, que foi ignorado."
    )
    roteiro_med: list[str] = Field(description="Passo a passo para pedir a devolução de um Pix (MED).")
    prazo_med_dias: int
    id_fim_a_fim: str | None = Field(
        None, description="Identificador do Pix lido no comprovante, usado pelo banco para localizar a transação."
    )
    contatos_avisados: int = Field(
        0,
        description=(
            "Contatos de confiança com o aviso de golpe na última hora (RF16). Eles não veem o documento nem valores."
        ),
    )


class ConferenciaSaida(VerificacaoSaida):
    explicacao: str = Field(description="O mesmo resultado em texto corrido.")


class SimulacaoNaConversa(Esquema):
    """A projeção que a mensagem pediu, para desenhar junto da resposta (RF14)."""

    aporte_mensal_centavos: int
    valor_inicial_centavos: int
    cenarios: list[SimulacaoSaida] = Field(description="Um por prazo, do mais curto para o mais longo.")


class RespostaChat(Esquema):
    texto: str
    abstencao: bool = Field(description="True quando não há fonte suficiente: o front mostra 'Sem fonte suficiente'.")
    citacoes: list[CitacaoSaida]
    crise: bool = Field(False, description="O classificador de crise (#64) disparou: o front abre o fluxo de crise.")
    modelo: str
    origem_resposta: Literal["corpus", "web", "misto"] = Field(
        "corpus",
        description=(
            "De onde vêm as fontes: só do acervo curado (`corpus`), só de páginas oficiais consultadas agora (`web`) "
            "ou das duas (`misto`)."
        ),
    )
    aviso: str | None = Field(
        None,
        description="Texto que o front mostra acima das citações quando parte da resposta vem de consulta na web.",
    )
    bloqueio_cvm: bool = Field(
        False, description="Pediram recomendação de investimento: a resposta é a recusa educativa."
    )
    agentes: list[str] = Field(default_factory=list, description="Agentes que participaram da resposta.")
    transcricao: str | None = Field(None, description="O que foi entendido do áudio, sem dado pessoal.")
    resumo_falado: str = Field("", description="Versão curta da resposta, para ser lida em voz alta.")
    audio_wav_base64: str | None = Field(None, description="A resposta falada (WAV), quando pedida e disponível.")
    verificacao: VerificacaoSaida | None = Field(None, description="Conferência do documento enviado, se houve um.")
    pode_contestar_pix: bool = Field(
        False, description="Há golpe em Pix: o front oferece os dados para o pedido de devolução (`/protecao/med`)."
    )
    simulacao: SimulacaoNaConversa | None = Field(None, description="Vem quando a mensagem pede uma projeção.")
    simulou_troca: bool = Field(
        False, description="A resposta leva a conta de troca de dívida: o front oferece o simulador em Dívidas."
    )


# --- Trilha ----------------------------------------------------------------


class EtapaTrilha(Esquema):
    """Um degrau do `TrilhaCaminho`. O estado (feito, atual, próximo) é do navegador de quem usa."""

    n: int
    t: str = Field(description="Título da etapa.")
    x: int = Field(description="Posição horizontal no desenho do caminho.")
    lado: Literal["d", "e"]
    marco: str | None
    emblema: str
    licao_id: str


class OpcaoTrilha(Esquema):
    texto: str
    explicacao: str = Field(
        description="Por que esta alternativa está certa ou errada, com citação `[n]` às `fontes` da lição. "
        "Vem junto com a pergunta para não pedir nada ao responder; a tela só mostra depois da resposta."
    )


class PerguntaTrilha(Esquema):
    enunciado: str
    opcoes: list[OpcaoTrilha] = Field(
        description="Cinco alternativas. A ordem aqui é fixa; quem mostra embaralha a cada exibição."
    )
    certa: int = Field(description="Índice da opção correta em `opcoes`.")
    feedback: str = Field(description="Explicação com citação `[n]`, que aponta para `fontes` da lição.")
    citacoes: list[int]


class LicaoSaida(Esquema):
    id: str
    titulo: str
    explicacao: str
    citacoes_explicacao: list[int]
    fontes: list[CitacaoSaida]
    perguntas: list[PerguntaTrilha]


class CicloTrilha(Esquema):
    """Lições novas do "Aprender mais", geradas a partir dos dados da pessoa. Os ciclos só se acumulam."""

    id: UUID
    numero: int = Field(description="2 é o primeiro gerado; o 1 é a trilha fixa, igual para todos.")
    criado_em: datetime
    etapas: list[EtapaTrilha]


class PorqueEntrada(Esquema):
    pergunta_idx: int = Field(ge=0, description="Posição da pergunta em `perguntas` da lição.")
    opcao: int = Field(ge=0, description="Índice da opção que a pessoa escolheu.")


# --- Contato de confiança (RF16) --------------------------------------------


class ContatoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    seu_nome: str = Field(max_length=TAMANHO_DO_NOME, description="Como você aparece nos avisos.")
    nome_do_contato: str = Field(max_length=TAMANHO_DO_NOME)
    avisos: list[TipoAviso] = Field(
        default_factory=list,
        description="`trava_noturna` e `golpe`. O pedido de ajuda não é escolhido: só sai quando você toca no botão.",
    )


class AvisosDoContato(Esquema):
    model_config = ConfigDict(extra="forbid")

    avisos: list[TipoAviso]


class AvisoEnviado(Esquema):
    tipo: TipoAviso
    texto: str = Field(description="Exatamente o que o contato leu.")
    criado_em: datetime


class ContatoSaida(Esquema):
    id: UUID
    nome: str
    seu_nome: str
    avisos: list[TipoAviso]
    situacao: SituacaoVinculo
    criado_em: datetime
    expira_em: datetime = Field(description="Até quando o código vale, enquanto o convite está pendente.")
    aceito_em: datetime | None
    avisos_enviados: list[AvisoEnviado]


class ApoioSaida(Esquema):
    """Alguém que escolheu você como contato de confiança."""

    id: UUID
    nome: str
    avisos: list[TipoAviso]
    aceito_em: datetime


class ContatosSaida(Esquema):
    contatos: list[ContatoSaida]
    sou_contato_de: list[ApoioSaida]
    consentimento_ativo: bool = Field(
        description="Sem `contato_de_confianca` ativo, nenhum aviso sai e convites em aberto não podem ser aceitos."
    )
    maximo: int


class ConviteCriado(Esquema):
    contato: ContatoSaida
    codigo: str = Field(description="Aparece só agora: entregue à pessoa por onde preferir. Vale uma vez.")


class CodigoDeConvite(Esquema):
    model_config = ConfigDict(extra="forbid")

    codigo: str = Field(min_length=1, max_length=32)


class ConvitePrevia(Esquema):
    """O que a pessoa vai receber, antes de aceitar."""

    de: str
    avisos: list[TipoAviso]
    exemplos: list[str] = Field(description="Os textos que podem chegar. Nada além deles é mostrado.")


class PedidoDeAjudaSaida(Esquema):
    avisados: int = Field(description="Contatos que receberam o aviso agora.")
    ja_avisados: int = Field(description="Contatos que já tinham o pedido há menos de uma hora.")


class AvisoDoContato(Esquema):
    id: UUID
    tipo: TipoAviso
    de: str
    texto: str
    criado_em: datetime
    lido_em: datetime | None


# --- Diário de humor (RF15) --------------------------------------------------

NivelDeHumor = Annotated[int, Field(ge=1, le=5, description="1 muito mal … 5 muito bem.")]


class HumorEntrada(Esquema):
    """Sem texto livre: só o nível e, se quiser, o assunto."""

    model_config = ConfigDict(extra="forbid")

    humor: NivelDeHumor
    causa: CausaDoHumor | None = None
    origem: OrigemDoRegistro = OrigemDoRegistro.TOQUE


class RegistroDeHumorSaida(Esquema):
    id: UUID
    humor: NivelDeHumor
    causa: CausaDoHumor | None
    origem: OrigemDoRegistro
    registrado_em: datetime


class LadoDaComparacaoSaida(Esquema):
    dias: int
    dias_com_gasto: int
    total_centavos: int
    media_centavos: int


class CausaContada(Esquema):
    causa: CausaDoHumor
    dias: int


class ComparacaoDaNoiteSaida(Esquema):
    """Compras não essenciais e apostas à noite, nos dias difíceis e nos outros. Não prova causa."""

    desde: date
    ate: date
    dificeis: LadoDaComparacaoSaida
    outros: LadoDaComparacaoSaida
    causas: list[CausaContada] = Field(description="Marcadas nos dias difíceis, da mais frequente para a menos.")
    calculo: Calculo


class DiarioSaida(Esquema):
    registros: list[RegistroDeHumorSaida] = Field(description="Os mais recentes primeiro.")
    consentimento_ativo: bool
    comparacao: ComparacaoDaNoiteSaida | None = None
    dias_dificeis: int = Field(0, description="Dias difíceis que já dá para comparar.")
    outros_dias: int = 0
    dias_minimos: int
    falta_autorizar_extratos: bool = Field(
        False, description="A comparação cruza o diário com os extratos e pede também `diagnostico_financeiro`."
    )


class SugestaoDeHumor(Esquema):
    """Um palpite a partir da fala, para a pessoa confirmar. Nada foi guardado."""

    transcricao: str
    humor: NivelDeHumor | None = None
    causa: CausaDoHumor | None = None
    crise: bool = Field(False, description="A fala tem sinais de crise: o front abre o fluxo de apoio.")


class ConviteDoCasalEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    seu_nome: str = Field(min_length=1, max_length=80)
    nome_da_outra_pessoa: str = Field(min_length=1, max_length=80)


class MetasDoCasalEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    metas: list[UUID] = Field(max_length=MAXIMO_DE_METAS, description="Só as suas. Vazio: nenhuma aparece.")


class MinhaMetaNoPainel(Esquema):
    id: UUID
    nome: str
    compartilhada: bool


class MetaDoCasalSaida(Esquema):
    id: UUID
    minha: bool
    de: str = Field(description="Nome de quem é a meta, como aparece no painel.")
    nome: str
    alvo_centavos: int
    guardado_centavos: int
    falta_centavos: int
    prazo: date | None
    aporte_mensal_centavos: int | None


class SaldoDoCasalSaida(Esquema):
    hoje_centavos: int
    menor_centavos: int
    menor_em: date
    fim_centavos: int
    ate: date


class PainelDoCasalSaida(Esquema):
    situacao: SituacaoDoPainel
    consentimento_ativo: bool
    seu_nome: str | None
    com: str | None = Field(description="Nome da outra pessoa.")
    convite_expira_em: datetime | None
    aparece: list[str]
    nao_aparece: str
    deducao: str = Field(description="O limite do sigilo numa soma de duas contas.")
    minhas_metas: list[MinhaMetaNoPainel]
    metas: list[MetaDoCasalSaida]
    saldo: SaldoDoCasalSaida | None
    sem_saldo: list[str] = Field(description="Quem ainda precisa informar o saldo ou enviar um extrato.")
    calculo: Calculo | None


class ConviteDoCasalCriado(Esquema):
    painel: PainelDoCasalSaida
    codigo: str = Field(description="Só aparece agora.")


class ConviteDoCasalPrevia(Esquema):
    de: str
    para: str
    aparece: list[str]
    nao_aparece: str
    deducao: str


class SinalDaLojaSaida(Esquema):
    codigo: CodigoDoSinal
    situacao: SituacaoDoSinal
    titulo: str
    detalhe: str
    porque: str


class ConferenciaDeLojaSaida(Esquema):
    """Quatro sinais objetivos de loja falsa. Não achar sinal não é um aval."""

    risco: RiscoDaLoja
    veredito: str
    conselho: str
    sinais: list[SinalDaLojaSaida]
    cnpj_consultado: str | None
    """O que saiu para a consulta pública: só o CNPJ e o domínio."""
    dominio_consultado: str | None


# --- Cuidado de uma pessoa idosa (RF16) ------------------------------------


class ConviteDeCuidadoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    seu_nome: str = Field(min_length=1, max_length=TAMANHO_DO_NOME)
    nome_da_cuidadora: str = Field(min_length=1, max_length=TAMANHO_DO_NOME)
    itens: list[Item] = Field(min_length=1, max_length=4, description="O que a cuidadora vai ver.")


class ItensDeCuidadoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    itens: list[Item] = Field(min_length=1, max_length=4)


class PalavraDaFamiliaEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    combinada: bool
    dica: str | None = Field(None, max_length=TAMANHO_DA_DICA, description="Um lembrete. Nunca a palavra.")


class ItemQueAparece(Esquema):
    item: Item
    texto: str


class AcessoDadoSaida(Esquema):
    id: UUID
    nome_da_cuidadora: str
    seu_nome: str
    itens: list[Item]
    aceito: bool
    convite_expira_em: datetime | None
    palavra_combinada: bool
    dica: str | None


class AcessoRecebidoSaida(Esquema):
    id: UUID
    nome_da_titular: str
    itens: list[Item]


class AcessosDeCuidadoSaida(Esquema):
    consentimento_ativo: bool
    aparece: list[ItemQueAparece]
    nao_aparece: str
    dados: list[AcessoDadoSaida] = Field(description="Quem pode ver a sua conta, e convites ainda abertos.")
    recebidos: list[AcessoRecebidoSaida] = Field(description="As contas que você pode ver como cuidadora.")


class ConviteDeCuidadoCriado(Esquema):
    acessos: AcessosDeCuidadoSaida
    codigo: str = Field(description="Só aparece agora.")


class ConviteDeCuidadoPrevia(Esquema):
    de: str
    para: str
    aparece: list[ItemQueAparece]
    nao_aparece: str


class DescontoRecorrenteSaida(Esquema):
    descricao: str
    valor_centavos: int = Field(description="Por mês.")
    meses: int
    desde: date
    ate: date
    total_centavos: int


class AlertaDePixSaida(Esquema):
    data: date
    hora: str
    valor_centavos: int
    motivos: list[MotivoDoAlerta]


class PainelDoCuidadoSaida(Esquema):
    situacao: SituacaoDoAcesso
    nome_da_titular: str
    itens: list[Item]
    sem_dados: bool = Field(description="A titular ainda não enviou um extrato.")
    mes: str | None = Field(description="O último mês fechado.")
    renda_centavos: int | None
    gastos_centavos: int | None
    essencial_centavos: int | None
    descontos: list[DescontoRecorrenteSaida]
    alertas: list[AlertaDePixSaida]
    palavra_combinada: bool
    dica: str | None
    calculo: Calculo | None


class LancamentoDoCuidadoSaida(Esquema):
    id: UUID
    data: date
    descricao: str
    valor_centavos: int = Field(description="Positivo: o que saiu.")
    do_cuidado: bool


class MarcaDeCuidadoEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    do_cuidado: bool


class LinhaDeCustoSaida(Esquema):
    id: UUID
    data: date
    descricao: str
    valor_centavos: int


class MesDeCustoSaida(Esquema):
    mes: str
    total_centavos: int


class CustosDoCuidadoSaida(Esquema):
    desde: date
    ate: date
    linhas: list[LinhaDeCustoSaida]
    por_mes: list[MesDeCustoSaida]
    total_centavos: int
    media_mensal_centavos: int
    calculo: Calculo


class RelatorioDeCustosEntrada(Esquema):
    model_config = ConfigDict(extra="forbid")

    pessoas: int = Field(ge=2, le=10, description="Quantas pessoas dividem, contando quem pagou.")
    cuidado_de: str | None = Field(None, max_length=TAMANHO_DO_NOME)


class RelatorioDeCustosSaida(Esquema):
    pessoas: int
    parte_centavos: int
    cada_outra_repassa_centavos: int
    texto: str = Field(description="Para copiar e levar à conversa em família.")
    custos: CustosDoCuidadoSaida
