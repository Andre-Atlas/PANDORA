import { vi } from "vitest";
import type {
  CicloTrilha,
  Conferencia,
  ConexaoOpenFinance,
  Divida,
  EtapaTrilha,
  LicaoTrilha,
  Plano,
  Previsao,
  RaioX,
  Reserva,
  RespostaChat,
  ResumoApostas,
  Transacao,
  Trava,
} from "@/lib/api/tipos";
import { CHAVE_SESSAO } from "@/lib/conta/sessao";

type Manipulador = (corpo: unknown, init?: RequestInit, busca?: string) => Response | Promise<Response>;

export const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

/**
 * Troca o `fetch` por rotas combinadas ("POST /chat"); qualquer outra chamada falha o teste.
 * A rota ignora a query, que fica em `pedidos`. Corpos JSON chegam lidos; FormData chega como está.
 */
export function simularApi(rotas: Record<string, Manipulador>) {
  const chamadas: { rota: string; corpo: unknown }[] = [];
  /** As mesmas chamadas, com a query e o `init` (cabeçalhos), para quem precisa conferir. */
  const pedidos: { rota: string; busca: string; init?: RequestInit }[] = [];
  const falso = vi.fn(async (url: string, init?: RequestInit) => {
    const endereco = new URL(url);
    const rota = `${init?.method ?? "GET"} ${endereco.pathname}`;
    const corpo = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    chamadas.push({ rota, corpo });
    pedidos.push({ rota, busca: endereco.search, init });
    const manipulador = rotas[rota];
    if (!manipulador) throw new Error(`rota sem simulação: ${rota}`);
    return manipulador(corpo, init, endereco.search);
  });
  vi.stubGlobal("fetch", falso);
  return { chamadas, pedidos, fetch: falso };
}

export const FONTE = {
  n: 1,
  norma: "Lei 14.181/2021",
  artigo: "Art. 104-A",
  link: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/lei/L14181.htm",
  trecho: "O plano de pagamento pode ter prazo máximo de cinco anos.",
  pagina: null,
  ressalva: null,
  origem: "corpus" as const,
  consultado_em: null,
  data_coleta: "2026-11-17T14:42:39Z",
};

/** Página oficial consultada agora pela consulta monitorada do RAG. */
export const FONTE_WEB = {
  ...FONTE,
  n: 2,
  norma: "Registrato",
  artigo: null,
  link: "https://www.bcb.gov.br/cidadaniafinanceira/registrato",
  trecho: "No Registrato você consulta seus empréstimos e financiamentos.",
  origem: "web" as const,
  consultado_em: "2026-11-24",
  data_coleta: null,
};

export const AVISO_WEB =
  "Parte desta resposta vem de página oficial consultada agora (https://www.bcb.gov.br/cidadaniafinanceira/registrato) e ainda não foi verificada pela curadoria do PANDORA.";

export const RESPOSTA: RespostaChat = {
  texto: "O plano pode durar até cinco anos [1].",
  abstencao: false,
  citacoes: [FONTE],
  crise: false,
  modelo: "qwen2.5:14b",
  origem_resposta: "corpus",
  bloqueio_cvm: false,
  resumo_falado: "",
  pode_contestar_pix: false,
  simulou_troca: false,
};

export const ETAPAS: EtapaTrilha[] = [
  { n: 1, t: "Mínimo existencial", x: 70, lado: "d", marco: null, emblema: "templo", licao_id: "minimo-existencial" },
  { n: 2, t: "Juros e CET", x: 200, lado: "e", marco: null, emblema: "balanca", licao_id: "juros-e-cet" },
  { n: 3, t: "Rotativo", x: 288, lado: "e", marco: "Marco: conheço meus direitos", emblema: "espiral", licao_id: "rotativo" },
];

export const LICAO: LicaoTrilha = {
  id: "rotativo",
  titulo: "Rotativo",
  explicacao: "Sem limite aprovado, os juros do rotativo não passam do valor original da dívida [1].",
  citacoes_explicacao: [1],
  fontes: [FONTE],
  perguntas: [
    {
      enunciado: "Qual é o teto dos juros do rotativo sem limite aprovado?",
      opcoes: [
        { texto: "O valor original da dívida", explicacao: "Certo: juros e encargos param no valor original [1]." },
        { texto: "O dobro da dívida", explicacao: "Não: o teto é o valor original, não o dobro [1]." },
        { texto: "Não há teto", explicacao: "Não: a lei criou um teto justamente para isso [1]." },
        { texto: "Metade da dívida", explicacao: "Não: o teto é o valor original inteiro [1]." },
        { texto: "O que o contrato disser", explicacao: "Não: o teto vale acima do contrato [1]." },
      ],
      certa: 0,
      feedback: "O total cobrado não pode exceder o valor original da dívida [1].",
      citacoes: [1],
    },
    {
      enunciado: "Quem pode pedir a portabilidade da fatura?",
      opcoes: [
        { texto: "O consumidor", explicacao: "Certo: a portabilidade é direito de quem deve [1]." },
        { texto: "Só o banco", explicacao: "Não: quem pede é o consumidor [1]." },
        { texto: "Ninguém", explicacao: "Não: a lei garante a portabilidade [1]." },
        { texto: "Só o juiz", explicacao: "Não: não precisa de processo [1]." },
        { texto: "O Banco Central", explicacao: "Não: o BC regula, quem pede é o consumidor [1]." },
      ],
      certa: 0,
      feedback: "O consumidor tem direito à portabilidade do saldo devedor da fatura [1].",
      citacoes: [1],
    },
  ],
};

export const CICLO: CicloTrilha = {
  id: "c1a2b3c4-0000-4000-8000-000000000001",
  numero: 2,
  criado_em: "2026-12-04T12:00:00Z",
  etapas: [
    { n: 1, t: "Cheque especial", x: 70, lado: "d", marco: null, emblema: "balanca", licao_id: "cheque-especial-c2" },
    { n: 2, t: "Consignado", x: 200, lado: "e", marco: null, emblema: "oliveira", licao_id: "consignado-c2" },
  ],
};

/* Conta e dados (#71) */

/** Entra com um token válido. */
export function comSessao() {
  localStorage.setItem(CHAVE_SESSAO, JSON.stringify(SESSAO));
}

export const SESSAO = { token: "token-de-teste", tipo: "Bearer" as const, expira_em: "2099-01-01T00:00:00Z" };

export const USUARIO = { id: "u-1", email: "carla@exemplo.com", criado_em: "2026-11-17T10:00:00Z" };

export const CONSENTIMENTO = {
  id: "c-1",
  finalidade: "diagnostico_financeiro" as const,
  versao_termo: "2026-11",
  aceito_em: "2026-11-17T10:00:00Z",
  revogado_em: null,
  ativo: true,
};

const transacao = (id: string, data: string, valor: number, descricao: string, categoria: Transacao["categoria"]): Transacao => ({
  id,
  conta_id: "principal",
  data_hora: `${data}T00:00:00-03:00`,
  valor_centavos: valor,
  forma_pagamento: "PIX",
  descricao_mascarada: descricao,
  mcc: null,
  categoria,
  origem_categoria: "modelo",
  confianca_categoria: null,
  versao_modelo: "provisorio-regras-mcc",
  essencial: categoria === "MORADIA",
  parcela: null,
});

export const TRANSACOES: Transacao[] = [
  transacao("t-3", "2026-10-15", -48000, "PARCELA EMPRESTIMO PESSOAL", "TRANSFERENCIA"),
  transacao("t-2", "2026-10-06", -95000, "PAGAMENTO ALUGUEL RESIDENCIAL", "MORADIA"),
  transacao("t-1", "2026-10-05", 285000, "CREDITO SALARIO", "RENDA"),
];

export const RAIO_X: RaioX = {
  mes: "2026-10",
  renda_centavos: 285000,
  salario_centavos: 285000,
  outras_entradas_centavos: 0,
  minimo_existencial_centavos: 95000,
  folga_centavos: 190000,
  gastos_centavos: 95000,
  fatura_sem_detalhe_centavos: 0,
  encargos_centavos: 0,
  gastos: [{ categoria: "MORADIA", total_centavos: 95000, essencial_centavos: 95000 }],
  calculo: {
    fonte: "motor_deterministico",
    entradas: [
      { nome: "Renda do mês", valor: "R$ 2.850,00" },
      { nome: "Gastos essenciais (Mínimo Existencial)", valor: "R$ 950,00" },
    ],
  },
};

export const pagina = (itens: Transacao[]) => json({ itens, total: itens.length, pagina: 1, por_pagina: 50 });

export const SEM_DADOS = () =>
  json(
    {
      type: "urn:pandora:erro:dados-insuficientes",
      title: "Ainda faltam dados para calcular.",
      status: 409,
      detail: "Envie um extrato, conecte o banco ou informe sua renda no perfil.",
    },
    409,
  );

/* Dívidas, metas e Guardião: valores de exemplo, no formato do contrato. */

const CALCULO = { fonte: "motor_deterministico" as const, entradas: [{ nome: "Folga", valor: "R$ 1.900,00" }] };

export const DIVIDA: Divida = {
  id: "d-1",
  credor: "Cartão Banco A",
  modalidade: "rotativo_cartao",
  origem: "manual",
  saldo_centavos: 420000,
  parcela_mensal_centavos: null,
  parcelas_restantes: null,
  saldo_original_centavos: null,
  cet_anual: "448.0",
  media_bcb_cet_anual: "435.9",
  serie_sgs: "22022",
  data_da_media: "2026-10-01",
  dias_atraso: 0,
  servico_essencial: false,
  nota: null,
  atualizada_em: "2026-11-20T10:00:00Z",
  alertas: [{ tipo: "teto_rotativo", mensagem: "Confira se os juros passaram do valor original." }],
  calculo: CALCULO,
};

export const PLANO: Plano = {
  metodo: "avalanche",
  minimo_existencial_centavos: 95000,
  folga_mensal_centavos: 190000,
  total_dividas_centavos: 420000,
  soma_parcelas_centavos: 0,
  deficit_vital_centavos: 0,
  requer_repactuacao: false,
  ordem: [
    {
      posicao: 1,
      divida_id: "d-1",
      credor: "Cartão Banco A",
      saldo_centavos: 420000,
      motivo: "Maior CET.",
      pagamento_primeiro_mes_centavos: 190000,
    },
  ],
  resultado: { metodo: "avalanche", quita: true, meses: 3, juros_centavos: 51000 },
  comparacao: { metodo: "bola_de_neve", quita: true, meses: 3, juros_centavos: 51000 },
  alertas: [],
  calculo: CALCULO,
};

export const RESERVA: Reserva = {
  guardado_centavos: 50000,
  guardado_informado: true,
  essencial_centavos: 95000,
  dias_protegidos: 15,
  degraus: [{ prazo: "1 mês", valor_centavos: 95000, nivel: "0.5263", meses_para_completar: null }],
  calculo: CALCULO,
};

export const PREVISAO: Previsao = {
  horizonte_dias: 30,
  pontos: [
    {
      data: "2026-12-30",
      entradas_centavos: 285000,
      saidas_centavos: 200000,
      saldo_previsto_centavos: 85000,
      faixa_inferior_centavos: 40000,
      faixa_superior_centavos: 130000,
    },
  ],
  saldo_inicial_centavos: 0,
  saldo_informado: false,
  probabilidade_furo: 0.08,
  dia_do_furo: null,
  alerta_furo: null,
  recorrentes: [],
  observacoes: [],
  calculo: CALCULO,
};

export const APOSTAS: ResumoApostas = {
  desde: "2026-08-01",
  ate: "2026-11-30",
  quantidade: 4,
  apostado_centavos: 40000,
  premios_centavos: 5000,
  perda_liquida_centavos: 35000,
  renda_centavos: 855000,
  percentual_da_renda: "4.09",
  com_horario: 4,
  noturnas: 3,
  noturnas_centavos: 30000,
  apos_receber: 2,
  apos_receber_centavos: 20000,
  dias_desde_a_ultima: 6,
  meses: [],
  dias_da_semana: [{ dia: 2, quantidade: 4, valor_centavos: 40000, percentual: "100.0" }],
  depois_da_proibicao: 0,
  depois_da_proibicao_centavos: 0,
  operadoras: ["BET EXEMPLO"],
  transacoes: [],
  aviso_legal: "Apostas de quota fixa estão proibidas.",
  versao_modelo: "apostas-0.2.0-teste",
  calculo: CALCULO,
};

export const TRAVA: Trava = {
  id: "tr-1",
  tipo: "pausa_noturna",
  resfriamento_horas: 48,
  inicio: "23:00:00",
  fim: "03:00:00",
  dia_da_semana: null,
  criada_em: "2026-11-20T10:00:00Z",
  situacao: "ativa",
  desliga_em: null,
  valendo_agora: false,
  contatos_avisados: 0,
};

export const CONEXAO: ConexaoOpenFinance = {
  id: "cx-1",
  item_id: "item-1",
  instituicao: "Pluggy Bank",
  ambiente_de_testes: true,
  status: "atualizada",
  criada_em: "2026-11-30T10:00:00Z",
  sincronizada_em: "2026-11-30T10:01:00Z",
  transacoes_importadas: 42,
  avisos: [],
};

export const CONFERENCIA: Conferencia = {
  veredito: "pare",
  lido: true,
  motivos: ["O boleto aponta para outro banco."],
  sinais: ["Aviso de número novo"],
  boleto: { suspeito: true, motivos: [], codigo_banco: "341", valor_centavos: 125000, linha_valida: false },
  pix: null,
  instrucao_oculta_bloqueada: false,
  roteiro_med: ["1. Acione o MED no seu banco."],
  prazo_med_dias: 80,
  contatos_avisados: 0,
  explicacao: "Os dígitos verificadores não conferem.",
};

const classe = (id: "titulo_selic" | "poupanca", nome: string, liquido: number) => ({
  classe: id,
  nome,
  garantia: "Garantia",
  taxa_mensal_percentual: "1.0000",
  bruto_centavos: liquido,
  imposto_centavos: 0,
  liquido_centavos: liquido,
  poder_de_compra_centavos: null,
});

export const SIMULACAO_NA_CONVERSA = {
  aporte_mensal_centavos: 50_000,
  valor_inicial_centavos: 0,
  cenarios: [
    {
      meses: 12,
      aportado_centavos: 600_000,
      classes: [classe("titulo_selic", "Títulos Selic", 634_120), classe("poupanca", "Poupança", 619_355)],
      inflacao_anual_percentual: "4.50",
      avisos: [],
      calculo: { entradas: [] },
    },
  ],
};

export const DADOS_DO_MED = {
  prazo_dias: 80,
  pix: [
    {
      transacao_id: "t-1",
      data: "2026-11-08",
      hora: "14:30:00",
      valor_centavos: 35_000,
      destino: "PIX LOJA",
      pedir_ate: "2027-01-27",
    },
  ],
};

export const COFRE = {
  ligado: true,
  limite_centavos: 5_000,
  horas: 48,
  creditos: [
    {
      data_hora: "2026-10-17T06:40:00-03:00",
      descricao: "CREDITO BOLSA FAMILIA",
      valor_centavos: 70_000,
      saiu_centavos: 32_000,
      saidas: [
        { data_hora: "2026-10-17T23:12:00-03:00", descricao: "PIX BET.BR", valor_centavos: 12_000, aposta: true },
        { data_hora: "2026-10-18T00:00:00-03:00", descricao: "PIX ENVIADO ***", valor_centavos: 20_000, aposta: false },
      ],
      calculo: { fonte: "motor_deterministico", entradas: [] },
    },
  ],
};

export const ENVELOPES = {
  meses: ["2026-09", "2026-10"],
  renda_centavos: 156_000,
  envelopes: [
    { envelope: "alimentacao", nome: "Comida", valor_centavos: 60_000, no_extrato_centavos: 60_000, informado_centavos: null },
    { envelope: "agua_e_luz", nome: "Água e luz", valor_centavos: 9_500, no_extrato_centavos: null, informado_centavos: 9_500 },
    { envelope: "escola", nome: "Escola", valor_centavos: null, no_extrato_centavos: null, informado_centavos: null },
  ],
  essenciais_centavos: 69_500,
  nao_distribuido_centavos: 0,
  sobra_centavos: 86_500,
  dividas: [
    {
      divida_id: "d-agua",
      credor: "Embasa",
      modalidade: "servico_essencial",
      pagar_centavos: 19_000,
      motivo: "Serviço essencial em atraso: evita o corte",
    },
  ],
  fora_do_plano: [
    {
      divida_id: "d-ze",
      credor: "Seu Zé",
      pago_hoje_centavos: 16_000,
      orientacao: "Antes de mudar esse pagamento, procure a Defensoria Pública. Se houver ameaça, ligue 190.",
    },
  ],
  alertas: [],
  calculo: { fonte: "motor_deterministico", entradas: [] },
};
