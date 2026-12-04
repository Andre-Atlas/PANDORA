"""Contratos Pydantic tipados compartilhados entre os 7 agentes do PANDORA."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

TipoMidia = Literal[
    "imagem_documento",
    "pdf_documento",
    "extrato_arquivo",
    "audio_voz",
    "audio_tts_saida",
]

AgentRole = Literal[
    "perceiver",
    "orquestrador",
    "analista",
    "estrategista",
    "coach",
    "guardiao",
    "educador",
    "compliance",
]

TipoMensagem = Literal[
    "percepcao",
    "roteamento",
    "analise",
    "solicitacao_pesquisa",
    "evidencia",
    "sintese",
    "validacao",
    "revisao",
    "entrega",
]


class MensagemAgente(BaseModel):
    """Registro tipado de cada colaboração ou handoff no trace do grafo."""

    ordem: int = Field(ge=1)
    origem: AgentRole
    destino: AgentRole
    tipo: TipoMensagem
    resumo: str
    dados_chave: dict[str, Any] = Field(default_factory=dict)


class TransacaoPersona(BaseModel):
    """Representação tipada de uma linha do dataset sintético de transações."""

    transaction_id: str
    persona_id: str
    posted_at: str
    amount: float
    payment_method: str
    description_masked: str
    mcc: str
    category: str
    is_bet: bool = False
    anomaly_score: float = 0.0
    ground_truth_note: str = ""


class DividaItem(BaseModel):
    """Contrato de uma obrigação financeira considerada na reestruturação."""

    credor: str
    modalidade: str
    saldo: float = Field(ge=0.0)
    cet_anual_pct: float = Field(ge=0.0)
    parcela_mensal: float = Field(default=0.0, ge=0.0)
    dias_atraso: int = Field(default=0, ge=0)
    essencial: bool = False
    saldo_original: float | None = Field(default=None, ge=0.0)

    @property
    def informal(self) -> bool:
        """Empréstimo com pessoa: fica fora da ordem de pagamento, como na API."""
        return self.modalidade == "informal"


class DiagnosticoFinanceiro(BaseModel):
    """Saída determinística do AnalistaAgent com renda, mínimo existencial e comparativos SGS."""

    persona_id: str
    renda_mensal: float = Field(ge=0.0)
    minimo_existencial: float = Field(ge=0.0)
    folga_disponivel: float = Field(ge=0.0)
    sobra_real_mensal: float | None = None
    """Renda menos todos os gastos: o que de fato sobrou. Pode ser negativa. A folga só desconta o essencial."""
    gasto_dividas_mensal: float = Field(default=0.0, ge=0.0)
    total_dividas: float = Field(default=0.0, ge=0.0)
    comprometimento_dividas_pct: float = Field(default=0.0, ge=0.0)
    dividas_identificadas: list[DividaItem] = Field(default_factory=list)
    comparativos_sgs: dict[str, Any] = Field(default_factory=dict)
    alertas: list[str] = Field(default_factory=list)


class EstrategiaDivida(BaseModel):
    """Ordem de quitação e alocação mensal calculada para uma estratégia."""

    nome: Literal["avalanche", "bola_de_neve"]
    ordem_credores: list[str] = Field(default_factory=list)
    alocacao_mensal: dict[str, float] = Field(default_factory=dict)
    juros_12m_estimado: float = Field(default=0.0, ge=0.0)
    justificativa: str = ""


class PlanoReestruturacao(BaseModel):
    """Plano de reestruturação com blindagem do mínimo existencial e teto da Lei 14.690."""

    minimo_existencial_blindado: float = Field(ge=0.0)
    folga_para_acordos: float = Field(ge=0.0)
    deficit_vital: float = Field(default=0.0, ge=0.0)
    avalanche: EstrategiaDivida
    bola_de_neve: EstrategiaDivida
    estrategia_recomendada: Literal["avalanche", "bola_de_neve"] = "avalanche"
    economia_estimada_juros: float = Field(default=0.0, ge=0.0)
    horizonte_economia: str = "em 12 meses"
    """Período a que se referem os juros estimados e a economia."""
    alerta_teto_rotativo_lei_14690: bool = False
    requer_repactuacao_lei_14181: bool = False
    alertas: list[str] = Field(default_factory=list)


class AnaliseCompulsao(BaseModel):
    """Diagnóstico determinístico de apostas (bets), perda líquida e concentração temporal."""

    total_apostado: float = Field(default=0.0, ge=0.0)
    premios_recebidos: float = Field(default=0.0, ge=0.0)
    perda_liquida: float = Field(default=0.0, ge=0.0)
    pct_renda_comprometida: float = Field(default=0.0, ge=0.0)
    aposta_madrugada_qtd: int = Field(default=0, ge=0)
    aposta_pos_salario: bool = False
    concentracao_risco_pct: float = Field(default=0.0, ge=0.0)
    custo_oportunidade: str = ""
    sugestao_cooling_off_horas: int = Field(default=48, ge=0)
    risco_compulsao: Literal["baixo", "moderado", "alto", "critico"] = "baixo"
    alertas: list[str] = Field(default_factory=list)


class TaxaReferencia(BaseModel):
    """Valor publicado de uma série do SGS/BCB, com a data a que se refere."""

    codigo: str = Field(max_length=8)
    nome: str = Field(max_length=200)
    valor: float
    unidade: str = Field(max_length=16)
    referencia: str = Field(max_length=32)


class PerfilFinanceiro(BaseModel):
    """O que se sabe da pessoa além das transações. Tudo é opcional: nada é presumido."""

    nome: str = Field(default="", max_length=64)
    """O app não envia nome. Só os cenários sintéticos de avaliação usam."""
    tom_comunicacao: str = Field(default="acolhedor_simples", max_length=32)
    renda_mensal: float = Field(default=0.0, ge=0.0)
    minimo_existencial: float = Field(default=0.0, ge=0.0)
    parcela_referencia: float | None = Field(default=None, ge=0.0)
    capacidade_poupanca: float = Field(default=0.0, ge=0.0)
    meta_reserva_6_meses: float = Field(default=0.0, ge=0.0)
    dividas: list[DividaItem] = Field(default_factory=list, max_length=100)


class ResumoApostasContexto(BaseModel):
    """Números de apostas já apurados por quem tem as transações (a API)."""

    total_apostado: float = Field(default=0.0, ge=0.0)
    premios_recebidos: float = Field(default=0.0, ge=0.0)
    renda_no_periodo: float = Field(default=0.0, ge=0.0)
    apostas_de_madrugada: int = Field(default=0, ge=0)
    apostas_apos_receber: int = Field(default=0, ge=0)
    valor_em_horario_de_risco: float = Field(default=0.0, ge=0.0)
    """Enviado de madrugada ou nas 24 h depois de receber, sem contar duas vezes."""


class ClasseSimulada(BaseModel):
    """Resultado de uma classe de renda fixa numa simulação já calculada por quem chamou."""

    classe: Literal["titulo_selic", "renda_fixa_cdi", "poupanca"]
    nome: str = Field(max_length=80)
    liquido: float = Field(ge=0)
    poder_de_compra: float | None = Field(default=None, ge=0)


class CenarioSimulado(BaseModel):
    meses: int = Field(ge=1, le=360)
    aportado: float = Field(ge=0)
    classes: list[ClasseSimulada] = Field(min_length=1, max_length=3)


class SimulacaoContexto(BaseModel):
    """A simulação que a pergunta pede, calculada pela API com as séries do Banco Central (RNF03)."""

    aporte_mensal: float = Field(ge=0)
    valor_inicial: float = Field(default=0.0, ge=0)
    inflacao_anual_pct: float | None = None
    cenarios: list[CenarioSimulado] = Field(min_length=1, max_length=3)


class DividaTrocada(BaseModel):
    credor: str = Field(max_length=200)
    saldo: float = Field(ge=0)
    mensal: float = Field(ge=0)
    so_juros: bool = False


class TrocaContexto(BaseModel):
    """A troca das dívidas caras por um empréstimo, calculada pela API quando a pergunta pede (RNF03)."""

    dividas: list[DividaTrocada] = Field(min_length=1, max_length=50)
    mensal_hoje: float = Field(ge=0)
    valor: float = Field(gt=0)
    parcela: float = Field(ge=0)
    meses: int = Field(ge=1, le=360)
    juros_mensal_pct: float = Field(ge=0)
    taxa_informada: bool = False
    diferenca_mensal: float
    juros_novo: float = Field(ge=0)
    juros_no_prazo_hoje: float = Field(ge=0)
    ainda_deve_no_prazo: float = Field(ge=0)
    meses_pagando_o_mesmo: int | None = None
    limite_novo: float | None = Field(default=None, ge=0)
    """Vem com os dois campos seguintes quando há cheque especial na troca."""
    mensal_se_voltar: float | None = Field(default=None, ge=0)
    divida_se_voltar: float | None = Field(default=None, ge=0)


class MinimoContexto(BaseModel):
    """Pagar só o mínimo da fatura, calculado pela API com a taxa média do Banco Central (RNF03)."""

    fatura: float = Field(gt=0)
    minimo: float = Field(gt=0)
    minimo_informado: bool = False
    taxa_anual_pct: float = Field(ge=0)
    referencia: str = Field(max_length=20)
    no_rotativo: float = Field(gt=0)
    juros_do_mes: float = Field(ge=0)
    proxima: float = Field(ge=0)
    teto_juros: float = Field(ge=0)
    maximo_total: float = Field(ge=0)
    meses_ate_teto: int | None = Field(default=None, ge=1)


class FolegoContexto(BaseModel):
    """Quanto o dinheiro dura sem salário, calculado pela API (RNF03)."""

    caixa: float = Field(ge=0)
    essencial: float = Field(gt=0)
    parcela_do_seguro: float = Field(default=0.0, ge=0)
    parcelas_do_seguro: int = Field(default=0, ge=0, le=12)
    meses: float = Field(ge=0)
    passa_do_teto: bool = False
    reavaliar_no_mes: int | None = Field(default=None, ge=1)
    sai_antes: float = Field(ge=0)
    sai_depois: float = Field(ge=0)


class MesDeCuidado(BaseModel):
    mes: str = Field(max_length=7)
    total: float = Field(ge=0)


class CuidadoContexto(BaseModel):
    """O que a pessoa marcou como custo do cuidado de alguém, somado pela API (RNF03)."""

    total: float = Field(ge=0)
    media_mensal: float = Field(ge=0)
    meses: int = Field(ge=1, le=12)
    lancamentos: int = Field(ge=1)
    por_mes: list[MesDeCuidado] = Field(default_factory=list, max_length=12)


class DescontoDoBeneficio(BaseModel):
    descricao: str = Field(max_length=80)
    valor: float = Field(ge=0)
    meses: int = Field(ge=2)
    total: float = Field(ge=0)


class DescontosContexto(BaseModel):
    """Descontos que se repetem no benefício, achados pela API no extrato (RNF03)."""

    de: str | None = Field(default=None, max_length=80)
    """`None`: a conta de quem pergunta. Senão, o nome de quem ela cuida."""
    mensal: float = Field(ge=0)
    total: float = Field(ge=0)
    meses: int = Field(ge=2)
    itens: list[DescontoDoBeneficio] = Field(min_length=1, max_length=20)


class PalavraContexto(BaseModel):
    """A família combinou uma palavra contra pedidos de dinheiro. O app não a guarda: só a dica."""

    combinada: bool
    dica: str | None = Field(default=None, max_length=60)


class CenarioDeAntecipacao(BaseModel):
    meses: int | None = Field(default=None, ge=0)
    """`None`: a parcela não cobre nem os juros."""
    juros: float = Field(ge=0)
    pago: float = Field(ge=0)


class GastoDaCategoria(BaseModel):
    nome: str = Field(max_length=80)
    media_mensal: float = Field(ge=0)
    essencial: float = Field(default=0.0, ge=0)


class GastosContexto(BaseModel):
    """Os maiores gastos por categoria, na média dos meses do orçamento, calculados pela API (RNF03)."""

    meses: list[str] = Field(min_length=1, max_length=12)
    total_medio: float = Field(ge=0)
    categorias: list[GastoDaCategoria] = Field(min_length=1, max_length=10)


class AntecipacaoContexto(BaseModel):
    """Antecipar parcelas de uma dívida, calculado pela API com os valores da pergunta (RNF03)."""

    credor: str = Field(max_length=120)
    saldo: float = Field(gt=0)
    parcela: float = Field(gt=0)
    juros_mensal_pct: float = Field(ge=0)
    taxa_informada: bool = False
    como_esta: CenarioDeAntecipacao
    com_antecipacao: CenarioDeAntecipacao | None = None
    extra_mensal: float = Field(default=0.0, ge=0)
    valor_unico: float = Field(default=0.0, ge=0)
    economia_juros: float | None = None
    meses_a_menos: int | None = None
    a_cada_100: CenarioDeAntecipacao
    """O efeito de R$ 100,00 a mais por mês, para quem não disse quanto sobra."""


class ContextoPessoa(BaseModel):
    """Dados reais de quem pergunta, enviados por quem chama o grafo. O grafo não busca dados por conta própria.

    Os campos `diagnostico`, `plano` e `apostas` chegam calculados por motores determinísticos (RNF03):
    quando presentes, os agentes usam esses números em vez de refazer a conta.
    """

    perfil: PerfilFinanceiro = Field(default_factory=PerfilFinanceiro)
    transacoes: list[TransacaoPersona] = Field(default_factory=list, max_length=5000)
    taxas: dict[str, TaxaReferencia] = Field(default_factory=dict)
    diagnostico: DiagnosticoFinanceiro | None = None
    plano: PlanoReestruturacao | None = None
    apostas: ResumoApostasContexto | None = None
    simulacao: SimulacaoContexto | None = None
    troca: TrocaContexto | None = None
    minimo: MinimoContexto | None = None
    minimo_sem_valor: bool = False
    """A pergunta é sobre pagar o mínimo, mas não diz o valor da fatura."""
    folego: FolegoContexto | None = None
    folego_sem_dados: bool = False
    """Perguntou quanto tempo o dinheiro dura sem salário e faltam dados para a conta."""
    cuidado: CuidadoContexto | None = None
    cuidado_sem_marcas: bool = False
    descontos: DescontosContexto | None = None
    palavra_da_familia: PalavraContexto | None = None
    antecipacao: AntecipacaoContexto | None = None
    antecipacao_sem_divida: bool = False
    gastos: GastosContexto | None = None
    gastos_sem_dados: bool = False
    """Perguntou dos maiores gastos e ainda não há extrato para a conta."""

    @property
    def tem_dados(self) -> bool:
        p = self.perfil
        return bool(
            self.transacoes
            or self.diagnostico
            or self.apostas
            or p.dividas
            or p.renda_mensal
            or p.minimo_existencial
        )

    @property
    def dividas(self) -> list[DividaItem]:
        if self.diagnostico is not None and self.diagnostico.dividas_identificadas:
            return self.diagnostico.dividas_identificadas
        return self.perfil.dividas


class ReferenciaMidia(BaseModel):
    """Ponteiro leve para artefato no ArtifactStore efêmero (zero bytes/base64 no estado)."""

    artefato_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    tipo: TipoMidia
    nome_original_sanitizado: str = Field(max_length=128)
    mime_type: str = Field(max_length=64)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    tamanho_bytes: int = Field(ge=0)


class DadosPixBRCode(BaseModel):
    """Payload EMV BRCode Pix decodificado e validado via CRC-16/CCITT-FALSE."""

    payload_mascarado: str = ""
    crc16_valido: bool = False
    chave_pix_mascarada: str | None = None
    tipo_chave: str | None = None
    nome_recebedor_mascarado: str | None = None
    cidade: str | None = None
    valor_centavos: int | None = Field(default=None, ge=0)
    mcc: str | None = None
    url_dinamica: str | None = None
    suspeito: bool = False
    motivos: list[str] = Field(default_factory=list)


class ExtracaoVisualQuarantinada(BaseModel):
    """Schema fechado emitido pelo VLM Perceiver em quarentena (zero @tools)."""

    tipo_visual: Literal[
        "boleto",
        "print_whatsapp",
        "comprovante_pix",
        "extrato_ou_fatura",
        "outro",
    ] = "outro"
    banco_impresso_no_layout: str | None = None
    beneficiario_impresso: str | None = None
    beneficiario_parece_pf: bool = False
    valor_impresso_centavos: int | None = Field(default=None, ge=0)
    linha_digitavel_visivel: str | None = None
    sinais_engenharia_social: list[str] = Field(default_factory=list)
    possui_instrucao_oculta_suspeita: bool = False
    id_fim_a_fim: str | None = None
    """Identificador do Pix lido por regra no texto do comprovante; não é perguntado ao modelo."""


class LancamentoExtratoVLM(BaseModel):
    """Lançamento estruturado extraído pelo VLM de um extrato em PDF ou de um print."""

    data: str
    hora: str | None = None
    descricao: str
    valor_brl: str
    natureza: Literal["D", "C"] = "D"


class ExtratoDocumentalVLM(BaseModel):
    """Estrutura fechada de extrato/fatura retornada pelo VLM em quarentena."""

    eh_fatura_cartao: bool = False
    saldo_inicial_brl: str | None = None
    saldo_final_ou_total_brl: str | None = None
    lancamentos: list[LancamentoExtratoVLM] = Field(default_factory=list)


class ResultadoPercepcaoMultimodal(BaseModel):
    """Consolidação sanitizada produzida pelo PerceiverNode para os 7 agentes."""

    transcricao_voz_mascarada: str | None = None
    codigo_barras_44d: str | None = None
    linha_digitavel_47d: str | None = None
    valor_barras_centavos: int | None = Field(default=None, ge=0)
    dv_geral_mod11_valido: bool | None = None
    pix_brcode: DadosPixBRCode | None = None
    cnpj_invalido: bool = False
    """O documento traz um CNPJ cujo dígito verificador não confere."""
    visual: ExtracaoVisualQuarantinada | None = None
    extrato_lido_qtd: int = Field(default=0, ge=0)
    extrato_reconciliado: bool | None = None
    extrato_divergencia_centavos: int = 0
    extrato_estagio_usado: str | None = None
    latencia_percepcao_s: float = Field(default=0.0, ge=0.0)
    modelo_vlm: str | None = None


class ValidacaoBoleto(BaseModel):
    """Resultado da validação estrutural e de módulo 10/11 de linha digitável FEBRABAN."""

    linha_digitavel_limpa: str = ""
    tamanho_valido: bool = False
    digito_verificador_valido: bool = False
    dv_geral_mod11_valido: bool | None = None
    valor_boleto_centavos: int | None = Field(default=None, ge=0)
    divergencia_valor_impresso: bool = False
    codigo_banco_extraido: str | None = None
    banco_alegado: str | None = None
    beneficiario_pf: bool = False
    suspeito: bool = False
    motivos: list[str] = Field(default_factory=list)


class InspecaoFraude(BaseModel):
    """Saída do GuardiaoAgent com sanitização anti-injection, boleto, Pix QR e roteiro MED Pix."""

    texto_sanitizado: str = ""
    injection_detectada: bool = False
    boleto: ValidacaoBoleto | None = None
    pix_brcode: DadosPixBRCode | None = None
    sinais_engenharia_social: list[str] = Field(default_factory=list)
    transacoes_suspeitas: list[TransacaoPersona] = Field(default_factory=list)
    cnpj_invalido: bool = False
    fraude_detectada: bool = False
    roteiro_med_pix: list[str] = Field(default_factory=list)
    prazo_med_dias: int = 80
    alertas: list[str] = Field(default_factory=list)


class CitacaoAgente(BaseModel):
    """Citação rastreável [n] vinculada a documento oficial recuperado pelo RAG."""

    n: int = Field(ge=1)
    norma: str
    artigo: str | None = None
    link: str
    trecho: str
    pagina: int | None = None
    ressalva: str | None = None
    score: float | None = None
    origem: Literal["corpus", "web"] = "corpus"
    consultado_em: str | None = None
    data_coleta: str | None = None


class EvidenciaNormativa(BaseModel):
    """Evidências jurídicas/regulatórias consolidadas pelo EducadorAgent."""

    queries_executadas: list[str] = Field(default_factory=list)
    hits_aprovados: int = Field(default=0, ge=0)
    abstencao: bool = False
    citacoes: list[CitacaoAgente] = Field(default_factory=list)
    motivo_abstencao: str | None = None


class VereditoCompliance(BaseModel):
    """Veredito dos 4 invariantes ético-regulatórios avaliados pelo ComplianceAgent."""

    aprovado: bool
    crise_acionada: bool = False
    bloqueio_cvm_acionado: bool = False
    pii_detectada: bool = False
    citacoes_validas: bool = True
    precisou_revisao: bool = False
    motivo_revisao: str | None = None
    alertas: list[str] = Field(default_factory=list)


class EstadoMultiagente(BaseModel):
    """Estado tipado compartilhado ao longo de toda a execução do GrafoPandora."""

    persona_id: str | None = Field(default=None, max_length=64)
    """Rótulo do caso no trace (cenários de avaliação). Não dá acesso a dado nenhum."""
    contexto: ContextoPessoa | None = None
    consulta_usuario: str = Field(max_length=8000)
    documento_ocr: str | None = Field(default=None, max_length=20000)
    linha_digitavel: str | None = Field(default=None, max_length=256)
    banco_alegado: str | None = Field(default=None, max_length=256)
    beneficiario_pf: bool = False
    midias: list[ReferenciaMidia] = Field(default_factory=list)
    qrcode_pix_bruto: str | None = Field(default=None, max_length=4096)
    percepcao: ResultadoPercepcaoMultimodal | None = None
    gerar_audio_tts: bool = False
    resumo_falado_tts: str = ""
    audio_saida: ReferenciaMidia | None = None
    consulta_mascarada: str = ""
    pii_contagem: dict[str, int] = Field(default_factory=dict)
    intencoes_detectadas: list[str] = Field(default_factory=list)
    agentes_planejados: list[AgentRole] = Field(default_factory=list)
    transacoes: list[TransacaoPersona] = Field(default_factory=list)
    diagnostico: DiagnosticoFinanceiro | None = None
    plano_dividas: PlanoReestruturacao | None = None
    analise_compulsao: AnaliseCompulsao | None = None
    inspecao_fraude: InspecaoFraude | None = None
    queries_normativas: list[str] = Field(default_factory=list)
    evidencias: EvidenciaNormativa | None = None
    rascunho_resposta: str = ""
    listar_trechos: bool = True
    """Falso quando quem exibe a resposta mostra as fontes à parte: o texto leva só as referências [n]."""
    resposta_fundamentada: str = ""
    """Resposta à pergunta, redigida a partir das fontes recuperadas, com citações [n]."""
    secoes_fixas: list[tuple[str, str]] = Field(default_factory=list)
    """Seções de texto fixo (título e corpo) que a síntese acrescenta, com citações já numeradas."""
    resumo_fixo: str = ""
    """Versão curta das seções fixas para ser falada."""
    modelo_resposta: str | None = None
    origem_resposta: Literal["corpus", "web", "misto"] = "corpus"
    aviso_resposta: str | None = None
    mostrou_raio_x: bool = False
    ocultou_numeros: bool = False
    veredito: VereditoCompliance | None = None
    resposta_final: str = ""
    revisoes_realizadas: int = Field(default=0, ge=0)
    trace: list[MensagemAgente] = Field(default_factory=list)
    modo: Literal["deterministico", "hibrido_llm", "langgraph_llm"] = "deterministico"
    modelo_llm: str | None = None
    pareceres_agentes: dict[str, str] = Field(default_factory=dict)
    total_tool_calls: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _transacoes_do_contexto(self) -> EstadoMultiagente:
        """As transações enviadas no contexto são as do estado, até um extrato anexado substituí-las."""
        if self.contexto is not None and not self.transacoes:
            self.transacoes = list(self.contexto.transacoes)
        return self

    def registrar_mensagem(
        self,
        origem: AgentRole,
        destino: AgentRole,
        tipo: TipoMensagem,
        resumo: str,
        dados_chave: dict[str, Any] | None = None,
    ) -> MensagemAgente:
        """Acrescenta uma mensagem sequencial numerada ao trace do grafo."""
        msg = MensagemAgente(
            ordem=len(self.trace) + 1,
            origem=origem,
            destino=destino,
            tipo=tipo,
            resumo=resumo,
            dados_chave=dados_chave or {},
        )
        self.trace.append(msg)
        return msg


class ResultadoMultiagente(BaseModel):
    """Resultado consolidado retornado pelo GrafoPandora e serializado pela CLI."""

    persona_id: str | None = None
    consulta_mascarada: str
    modo: Literal["deterministico", "hibrido_llm", "langgraph_llm"] = "deterministico"
    modelo_llm: str | None = None
    total_tool_calls: int = Field(default=0, ge=0)
    pareceres_agentes: dict[str, str] = Field(default_factory=dict)
    latencia_s: float = Field(default=0.0, ge=0.0)
    intencoes_detectadas: list[str] = Field(default_factory=list)
    agentes_acionados: list[AgentRole] = Field(default_factory=list)
    diagnostico: DiagnosticoFinanceiro | None = None
    plano_dividas: PlanoReestruturacao | None = None
    analise_compulsao: AnaliseCompulsao | None = None
    inspecao_fraude: InspecaoFraude | None = None
    evidencias: EvidenciaNormativa | None = None
    veredito: VereditoCompliance | None = None
    percepcao: ResultadoPercepcaoMultimodal | None = None
    resumo_falado_tts: str = ""
    audio_saida: ReferenciaMidia | None = None
    resposta_final: str = ""
    modelo_resposta: str | None = None
    origem_resposta: Literal["corpus", "web", "misto"] = "corpus"
    aviso_resposta: str | None = None
    trace: list[MensagemAgente] = Field(default_factory=list)

    @classmethod
    def de_estado(
        cls,
        estado: EstadoMultiagente,
        latencia_s: float = 0.0,
    ) -> ResultadoMultiagente:
        """Constrói o resultado final a partir do estado concluído do grafo."""
        agentes: list[AgentRole] = []
        for msg in estado.trace:
            if msg.origem not in agentes:
                agentes.append(msg.origem)
            if msg.destino not in agentes:
                agentes.append(msg.destino)
        return cls(
            persona_id=estado.persona_id,
            consulta_mascarada=estado.consulta_mascarada,
            modo=estado.modo,
            modelo_llm=estado.modelo_llm,
            total_tool_calls=estado.total_tool_calls,
            pareceres_agentes=dict(estado.pareceres_agentes),
            latencia_s=round(latencia_s, 4),
            intencoes_detectadas=list(estado.intencoes_detectadas),
            agentes_acionados=agentes,
            diagnostico=estado.diagnostico,
            plano_dividas=estado.plano_dividas,
            analise_compulsao=estado.analise_compulsao,
            inspecao_fraude=estado.inspecao_fraude,
            evidencias=estado.evidencias,
            veredito=estado.veredito,
            percepcao=estado.percepcao,
            resumo_falado_tts=estado.resumo_falado_tts,
            audio_saida=estado.audio_saida,
            resposta_final=estado.resposta_final,
            modelo_resposta=estado.modelo_resposta,
            origem_resposta=estado.origem_resposta,
            aviso_resposta=estado.aviso_resposta,
            trace=list(estado.trace),
        )
