import { apagarSessao, lerToken, VERSAO_TERMO } from "@/lib/conta/sessao";
import type {
  AcessosDeCuidado,
  AvisoDoContato,
  Categoria,
  ChequeEspecial,
  CofreDoBeneficio,
  CompraEmEspera,
  CompraEmEsperaEntrada,
  ComprasEmEspera,
  Comprometido,
  CausaDaSaida,
  ConferenciaDaRescisao,
  DadosDaTransicao,
  Folego,
  MatrizDeDecisoes,
  PedidoDeDecisoes,
  PedidoDeFolego,
  ConexaoOpenFinance,
  CredenciaisOpenFinance,
  CredenciaisOpenFinanceEntrada,
  Conferencia,
  ConferenciaDeLoja,
  Consentimento,
  Contato,
  Contatos,
  Contraproposta,
  CustosDoCuidado,
  ItemDoCuidado,
  LancamentoDoCuidado,
  PainelDoCuidado,
  RelatorioDeCustos,
  ConviteCriado,
  ConviteDeCuidadoCriado,
  ConviteDeCuidadoPrevia,
  ConviteDoCasalCriado,
  ConviteDoCasalPrevia,
  ConvitePrevia,
  DadosParaContestar,
  Decisao,
  Diario,
  Divida,
  DividaEntrada,
  CicloTrilha,
  EtapaTrilha,
  Extrato,
  Horizonte,
  HumorEntrada,
  Impulso,
  JurosPagos,
  LancamentoAtipico,
  LicaoTrilha,
  Meta,
  Cartoes,
  CartaoEntrada,
  MetaEntrada,
  MetodoPlano,
  OrcamentoEmEnvelopes,
  PagamentoDaLoja,
  PaginaTransacoes,
  PainelDoCasal,
  PedidoDeAjuda,
  PagamentoMinimo,
  PedidoDeTroca,
  PrimeiraFatura,
  PedidoDoCalendario,
  PedidoDoCheque,
  Perfil,
  PerfilEntrada,
  PerguntaSuitability,
  PisoDeRenda,
  Plano,
  Previsao,
  Problema,
  PropostaDeRenovacao,
  RaioX,
  RegistroDeHumor,
  Reserva,
  RespostaChat,
  ResumoApostas,
  ResumoSemanal,
  Score,
  Sessao,
  Simulacao,
  SimulacaoDeRenovacao,
  SituacaoDoCalendario,
  SituacaoDoRepasse,
  SugestaoDeHumor,
  Suitability,
  TipoAviso,
  Transacao,
  Trava,
  TravaEntrada,
  Troca,
  Usuario,
} from "./tipos";

/** Base da API. Em produção, defina NEXT_PUBLIC_PANDORA_API_URL. */
export const URL_API = (process.env.NEXT_PUBLIC_PANDORA_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

const HOSTS_LOCAIS = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);
const HOST_LAN_SEGURO =
  /^(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|[a-z0-9-]{1,63}\.local)$/;

/**
 * Resolve a URL da API em tempo de execução.
 * Quando o build usa o padrão local (`localhost:8000` / `127.0.0.1:8000`) e o usuário acessa
 * o app por outro endereço da rede local (IP privado RFC 1918 ou `*.local`), redireciona as
 * chamadas da API para o mesmo hostname na porta da API configurada.
 *
 * Servido por HTTPS (o proxy do Docker, que o navegador exige para liberar o microfone fora do
 * localhost), a API vem da mesma origem em `/api`: a API em si fala só HTTP, e uma página HTTPS não
 * pode chamar `http://…:8000` (conteúdo misto).
 */
export function resolverUrlApi(
  urlConfigurada: string = URL_API,
  loc: (Pick<Location, "protocol" | "hostname"> & { host?: string }) | null | undefined = typeof window !== "undefined"
    ? window.location
    : undefined,
): string {
  const base = urlConfigurada.replace(/\/+$/, "");
  const hostAtual = loc?.hostname?.trim().toLowerCase();
  if (hostAtual && loc?.protocol === "https:" && (HOSTS_LOCAIS.has(hostAtual) || HOST_LAN_SEGURO.test(hostAtual))) {
    try {
      if (HOSTS_LOCAIS.has(new URL(base).hostname)) return `https://${loc.host?.trim() || hostAtual}/api`;
    } catch {
      return base;
    }
  }
  if (!hostAtual || HOSTS_LOCAIS.has(hostAtual) || !HOST_LAN_SEGURO.test(hostAtual)) return base;
  try {
    const analisada = new URL(base);
    if (!HOSTS_LOCAIS.has(analisada.hostname)) return base;
    analisada.protocol = loc?.protocol === "https:" ? "https:" : "http:";
    analisada.hostname = hostAtual.includes(":") && !hostAtual.startsWith("[") ? `[${hostAtual}]` : hostAtual;
    return analisada.toString().replace(/\/+$/, "");
  } catch {
    return base;
  }
}

/**
 * A API espera até 120 s pela Elpis (foto e voz num modelo local passam de 15 s). O app espera um
 * pouco mais, para a pessoa receber o erro da API em vez de um corte no meio.
 */
const TEMPO_MAXIMO_MS = 130_000;
/** Gerar lições novas é explicação e perguntas para cada tema no modelo local: vários minutos. */
const TEMPO_MAXIMO_DO_CICLO_MS = 15 * 60_000;

export class ErroApi extends Error {
  constructor(
    mensagem: string,
    readonly status: number | null,
    readonly problema?: Problema,
  ) {
    super(mensagem);
    this.name = "ErroApi";
  }
}

function mensagemDoErro(status: number, comSessao: boolean, problema?: Problema): string {
  // O `detail` da API é escrito para a pessoa; erros de validação podem vir em outro formato.
  const detalhe = typeof problema?.detail === "string" ? problema.detail : undefined;
  if (status === 503) return `${problema?.title ?? "Esse serviço não respondeu agora."} Tente de novo em instantes.`;
  if (status === 429) return [problema?.title ?? "Muitas tentativas seguidas.", detalhe].filter(Boolean).join(" ");
  if (status === 404) return "Não encontrei isso. Volte e escolha de novo.";
  if (status === 401) return comSessao ? "Sua sessão terminou. Entre de novo." : "Entre na sua conta para continuar.";
  if (status === 403) return problema?.title ?? "Falta a sua autorização para isso.";
  if (status === 413) return "O arquivo é grande demais. Envie um menor.";
  if (status === 409 || status === 422) {
    return detalhe ?? problema?.title ?? "Não consegui entender o pedido. Confira e tente de novo.";
  }
  return "Algo deu errado do nosso lado. Tente de novo em instantes.";
}

const lerJson = <T>(resposta: Response) => resposta.json() as Promise<T>;

async function pedir<T>(
  caminho: string,
  init: RequestInit = {},
  sinal?: AbortSignal,
  ler: (resposta: Response) => Promise<T> = lerJson,
  tempoMaximoMs: number = TEMPO_MAXIMO_MS,
): Promise<T> {
  const controle = new AbortController();
  const limite = setTimeout(() => controle.abort(), tempoMaximoMs);
  const cancelar = () => controle.abort();
  sinal?.addEventListener("abort", cancelar, { once: true });
  const token = lerToken();
  try {
    let resposta: Response;
    try {
      resposta = await fetch(`${resolverUrlApi()}${caminho}`, {
        ...init,
        headers: {
          // FormData monta o próprio Content-Type, com o boundary do multipart.
          ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...init.headers,
        },
        signal: controle.signal,
      });
    } catch (erro) {
      if (sinal?.aborted) throw erro; // a tela cancelou: não é falha de rede
      throw new ErroApi("Não consegui falar com o servidor. Confira a conexão e tente de novo.", null);
    }
    if (!resposta.ok) {
      const problema = await resposta.json().then(
        (corpo: Problema) => corpo,
        () => undefined,
      );
      // Token vencido ou revogado: esquece a sessão para a próxima tela pedir o login.
      if (resposta.status === 401 && token) apagarSessao();
      throw new ErroApi(mensagemDoErro(resposta.status, Boolean(token), problema), resposta.status, problema);
    }
    if (resposta.status === 204) return undefined as T;
    return await ler(resposta);
  } finally {
    clearTimeout(limite);
    sinal?.removeEventListener("abort", cancelar);
  }
}

const post = (corpo: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(corpo) });
const patch = (corpo: unknown): RequestInit => ({ method: "PATCH", body: JSON.stringify(corpo) });
const APAGAR: RequestInit = { method: "DELETE" };
const id = encodeURIComponent;

/** Monta o multipart só com o que a pessoa preencheu. */
function formulario(campos: Record<string, string | number | File | boolean | undefined>): RequestInit {
  const corpo = new FormData();
  for (const [nome, valor] of Object.entries(campos)) {
    if (valor === undefined || valor === "") continue;
    corpo.append(nome, valor instanceof File ? valor : String(valor));
  }
  return { method: "POST", body: corpo };
}

const consulta = (parametros: Record<string, string | number | boolean | undefined>) => {
  const busca = new URLSearchParams();
  for (const [nome, valor] of Object.entries(parametros)) if (valor !== undefined) busca.set(nome, String(valor));
  const texto = busca.toString();
  return texto ? `?${texto}` : "";
};

/* Elpis (pede conta: a resposta usa os dados da pessoa) e trilha (aberta). */

export const perguntarElpis = (pergunta: string, sinal?: AbortSignal) =>
  pedir<RespostaChat>("/chat", post({ pergunta }), sinal);

/**
 * Lê o `text/event-stream` de `POST /chat/fluxo`: cada `parcial` soma ao rascunho, `reinicio` o apaga e `final`
 * é a resposta que vale. Se a resposta vier como JSON (proxy que junta tudo, API antiga), ela já é a final.
 */
export async function lerFluxoDoChat(resposta: Response, aoRascunho: (texto: string) => void): Promise<RespostaChat> {
  if (!(resposta.headers.get("content-type") ?? "").includes("text/event-stream")) {
    return (await resposta.json()) as RespostaChat;
  }
  let rascunho = "";
  let final: RespostaChat | undefined;
  const tratar = (bloco: string) => {
    let evento = "";
    let dados = "";
    for (const linha of bloco.split("\n")) {
      if (linha.startsWith("event:")) evento = linha.slice(6).trim();
      else if (linha.startsWith("data:")) dados += linha.slice(5).trim();
    }
    if (!evento || !dados) return;
    const corpo = JSON.parse(dados) as Record<string, unknown>;
    if (evento === "parcial" && typeof corpo.texto === "string") aoRascunho((rascunho += corpo.texto));
    else if (evento === "reinicio") aoRascunho((rascunho = ""));
    else if (evento === "final") final = corpo as unknown as RespostaChat;
    else if (evento === "erro") {
      const problema = corpo as unknown as Problema;
      const status = typeof problema.status === "number" ? problema.status : 503;
      throw new ErroApi(mensagemDoErro(status, Boolean(lerToken()), problema), status, problema);
    }
  };
  const decodificador = new TextDecoder();
  let pendente = "";
  if (resposta.body) {
    const leitor = resposta.body.getReader();
    for (;;) {
      const { done, value } = await leitor.read();
      if (done) break;
      pendente += decodificador.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let fim: number;
      while ((fim = pendente.indexOf("\n\n")) >= 0) {
        tratar(pendente.slice(0, fim));
        pendente = pendente.slice(fim + 2);
      }
    }
  } else pendente = await resposta.text();
  if (pendente.trim()) for (const bloco of pendente.split("\n\n")) tratar(bloco);
  if (!final) throw new ErroApi("A resposta foi interrompida. Tente de novo.", null);
  return final;
}

/** A pergunta escrita, com o rascunho da resposta chegando enquanto a Elpis escreve. */
export const perguntarElpisEmFluxo = (pergunta: string, aoRascunho: (texto: string) => void, sinal?: AbortSignal) =>
  pedir<RespostaChat>("/chat/fluxo", post({ pergunta }), sinal, (r) => lerFluxoDoChat(r, aoRascunho));

/** Adianta a busca das fontes de uma pergunta ainda em digitação. Não devolve resposta. */
export const prepararResposta = (pergunta: string, sinal?: AbortSignal) =>
  pedir<void>("/chat/preparar", post({ pergunta }), sinal);

export interface PerguntaComArquivo {
  arquivo: File;
  pergunta?: string;
  /** Pede a resposta também em áudio (usado no modo voz). */
  gerarAudio?: boolean;
  /** A pergunta gravada que acompanha uma foto ou um PDF. */
  audio?: File;
}

export const perguntarComArquivo = (
  { arquivo, pergunta, gerarAudio, audio }: PerguntaComArquivo,
  sinal?: AbortSignal,
) => pedir<RespostaChat>("/chat/anexos", formulario({ arquivo, pergunta, gerar_audio: gerarAudio, audio }), sinal);

/** Os Pix recentes dos extratos, para o pedido de devolução ao banco (MED). */
export const obterDadosDoMed = (sinal?: AbortSignal) => pedir<DadosParaContestar>("/protecao/med", {}, sinal);

export interface DocumentoParaConferir {
  arquivo?: File;
  linhaDigitavel?: string;
  qrcodePix?: string;
}

export const conferirDocumento = ({ arquivo, linhaDigitavel, qrcodePix }: DocumentoParaConferir, sinal?: AbortSignal) =>
  pedir<Conferencia>(
    "/verificacoes",
    formulario({ arquivo, linha_digitavel: linhaDigitavel, qrcode_pix: qrcodePix }),
    sinal,
  );

export interface LojaParaConferir {
  arquivo?: File;
  link?: string;
  texto?: string;
  cnpj?: string;
  semCnpj?: boolean;
  pagamento?: PagamentoDaLoja;
  desconto?: number;
  pressa?: boolean;
}

export const conferirLoja = (loja: LojaParaConferir, sinal?: AbortSignal) =>
  pedir<ConferenciaDeLoja>(
    "/lojas/verificacao",
    formulario({
      arquivo: loja.arquivo,
      link: loja.link,
      texto: loja.texto,
      cnpj: loja.cnpj,
      sem_cnpj: loja.semCnpj,
      pagamento: loja.pagamento,
      desconto_percentual: loja.desconto,
      pressa: loja.pressa,
    }),
    sinal,
  );

/* A saída do emprego: rescisão, fôlego e decisões. Os documentos não ficam guardados. */

export interface RescisaoParaConferir {
  trct?: File;
  fgts?: File;
  salario?: number;
  admissao?: string;
  afastamento?: string;
  causa?: CausaDaSaida;
  saqueAniversario?: boolean;
}

export const conferirRescisao = (r: RescisaoParaConferir, sinal?: AbortSignal) =>
  pedir<ConferenciaDaRescisao>(
    "/rescisao/conferencia",
    formulario({
      trct: r.trct,
      fgts: r.fgts,
      salario_centavos: r.salario,
      admissao: r.admissao,
      afastamento: r.afastamento,
      causa: r.causa,
      saque_aniversario: r.saqueAniversario,
    }),
    sinal,
  );

export const obterDadosDaTransicao = (sinal?: AbortSignal) => pedir<DadosDaTransicao>("/transicao/dados", {}, sinal);

export const calcularFolego = (pedido: PedidoDeFolego) => pedir<Folego>("/transicao/folego", post(pedido));

export const compararDecisoes = (pedido: PedidoDeDecisoes) =>
  pedir<MatrizDeDecisoes>("/transicao/decisoes", post(pedido));

export const listarEtapas = (sinal?: AbortSignal) => pedir<EtapaTrilha[]>("/trilha", {}, sinal);

export const obterLicao = (licaoId: string, sinal?: AbortSignal) =>
  pedir<LicaoTrilha>(`/trilha/licoes/${encodeURIComponent(licaoId)}`, {}, sinal);

/** Ciclos do "Aprender mais" (pede conta), do mais antigo para o mais novo. */
export const listarCiclos = (sinal?: AbortSignal) => pedir<CicloTrilha[]>("/trilha/ciclos", {}, sinal);

/** Gera um ciclo novo de lições com base nos dados da pessoa. Leva alguns minutos. */
export const aprenderMais = (sinal?: AbortSignal) =>
  pedir<CicloTrilha>("/trilha/ciclos", { method: "POST" }, sinal, lerJson, TEMPO_MAXIMO_DO_CICLO_MS);

export const obterLicaoDoCiclo = (cicloId: string, licaoId: string, sinal?: AbortSignal) =>
  pedir<LicaoTrilha>(`/trilha/ciclos/${id(cicloId)}/licoes/${id(licaoId)}`, {}, sinal);

export const explicarResposta = (licaoId: string, perguntaIdx: number, opcao: number, sinal?: AbortSignal) =>
  pedir<RespostaChat>(
    `/trilha/licoes/${encodeURIComponent(licaoId)}/porque`,
    post({ pergunta_idx: perguntaIdx, opcao }),
    sinal,
  );

/* Conta e consentimento (#71). */

export const cadastrar = (email: string, senha: string) => pedir<Usuario>("/auth/cadastro", post({ email, senha }));

/** Entra e devolve o token. Quem chama guarda a sessão (`guardarSessao`). */
export async function entrar(email: string, senha: string): Promise<Sessao> {
  try {
    return await pedir<Sessao>("/auth/sessoes", post({ email, senha }));
  } catch (erro) {
    if (erro instanceof ErroApi && erro.status === 401) {
      throw new ErroApi("E-mail ou senha não conferem.", 401, erro.problema);
    }
    throw erro;
  }
}

export const sair = () => pedir<void>("/auth/sessoes/atual", { method: "DELETE" });

export const quemSou = (sinal?: AbortSignal) => pedir<Usuario>("/eu", {}, sinal);

export const listarConsentimentos = (sinal?: AbortSignal) => pedir<Consentimento[]>("/consentimentos", {}, sinal);

export const registrarConsentimento = (versaoTermo: string = VERSAO_TERMO) =>
  pedir<Consentimento>("/consentimentos", post({ finalidade: "diagnostico_financeiro", versao_termo: versaoTermo }));

/** Autorização à parte: contar a quem a pessoa escolher que algo aconteceu (RF16). */
export const autorizarAvisos = () =>
  pedir<Consentimento>("/consentimentos", post({ finalidade: "contato_de_confianca", versao_termo: VERSAO_TERMO }));

/* Painel do Casal (RF16): opt-in das duas pessoas, metas escolhidas e saldo somado. */

export const autorizarPainel = () =>
  pedir<Consentimento>("/consentimentos", post({ finalidade: "painel_do_casal", versao_termo: VERSAO_TERMO }));

export const obterPainel = (sinal?: AbortSignal) => pedir<PainelDoCasal>("/casal", {}, sinal);

export const convidarParaPainel = (seuNome: string, nomeDaOutra: string) =>
  pedir<ConviteDoCasalCriado>(
    "/casal/convite",
    post({ seu_nome: seuNome, nome_da_outra_pessoa: nomeDaOutra }),
  );

export const consultarConviteDoPainel = (codigo: string) =>
  pedir<ConviteDoCasalPrevia>("/casal/convites/consulta", post({ codigo }));

export const aceitarPainel = (codigo: string) => pedir<PainelDoCasal>("/casal/convites/aceite", post({ codigo }));

export const mostrarMetasNoPainel = (metas: string[]) =>
  pedir<PainelDoCasal>("/casal/metas", { method: "PUT", body: JSON.stringify({ metas }) });

export const sairDoPainel = () => pedir<void>("/casal", APAGAR);

/* Diário de humor (RF15). A autorização é própria: é um dado sensível. */

export const autorizarDiario = () =>
  pedir<Consentimento>("/consentimentos", post({ finalidade: "diario_de_humor", versao_termo: VERSAO_TERMO }));

export const obterDiario = (sinal?: AbortSignal) => pedir<Diario>("/diario", {}, sinal);

export const registrarHumor = (registro: HumorEntrada) => pedir<RegistroDeHumor>("/diario", post(registro));

/** Só devolve um palpite: nada é guardado até `registrarHumor`. */
export const sugerirPelaVoz = (audio: File, sinal?: AbortSignal) =>
  pedir<SugestaoDeHumor>("/diario/voz", formulario({ audio }), sinal);

export const apagarRegistroDeHumor = (registroId: string) => pedir<void>(`/diario/${id(registroId)}`, APAGAR);

export const apagarDiario = () => pedir<void>("/diario", APAGAR);

/* Contato de confiança e avisos dentro do app (RF16). */

export const listarContatos = (sinal?: AbortSignal) => pedir<Contatos>("/contatos", {}, sinal);

export const convidarContato = (seuNome: string, nomeDoContato: string, avisos: TipoAviso[]) =>
  pedir<ConviteCriado>("/contatos", post({ seu_nome: seuNome, nome_do_contato: nomeDoContato, avisos }));

export const consultarConvite = (codigo: string) =>
  pedir<ConvitePrevia>("/contatos/convites/consulta", post({ codigo }));

export const aceitarConvite = (codigo: string) => pedir<unknown>("/contatos/convites/aceite", post({ codigo }));

export const alterarContato = (contatoId: string, avisos: TipoAviso[]) =>
  pedir<Contato>(`/contatos/${id(contatoId)}`, patch({ avisos }));

export const encerrarContato = (contatoId: string) => pedir<void>(`/contatos/${id(contatoId)}`, APAGAR);

export const pedirContato = () => pedir<PedidoDeAjuda>("/contatos/pedidos-de-ajuda", { method: "POST" });

export const listarAvisos = (sinal?: AbortSignal) => pedir<AvisoDoContato[]>("/avisos", {}, sinal);

export const marcarAvisoComoLido = (avisoId: string) =>
  pedir<AvisoDoContato>(`/avisos/${id(avisoId)}/leitura`, { method: "POST" });

/* Cuidado de uma pessoa idosa (RF16): quem vê a conta, o painel de quem cuida e o custo do cuidado. */

export const autorizarCuidado = () =>
  pedir<Consentimento>("/consentimentos", post({ finalidade: "cuidado_delegado", versao_termo: VERSAO_TERMO }));

export const obterAcessosDeCuidado = (sinal?: AbortSignal) => pedir<AcessosDeCuidado>("/cuidado/acessos", {}, sinal);

export const convidarCuidadora = (seuNome: string, nomeDaCuidadora: string, itens: ItemDoCuidado[]) =>
  pedir<ConviteDeCuidadoCriado>(
    "/cuidado/acessos",
    post({ seu_nome: seuNome, nome_da_cuidadora: nomeDaCuidadora, itens }),
  );

export const consultarConviteDeCuidado = (codigo: string) =>
  pedir<ConviteDeCuidadoPrevia>("/cuidado/convites/consulta", post({ codigo }));

export const aceitarCuidado = (codigo: string) => pedir<AcessosDeCuidado>("/cuidado/convites/aceite", post({ codigo }));

export const mudarItensDoCuidado = (acessoId: string, itens: ItemDoCuidado[]) =>
  pedir<AcessosDeCuidado>(`/cuidado/acessos/${id(acessoId)}/itens`, { method: "PUT", body: JSON.stringify({ itens }) });

export const combinarPalavra = (combinada: boolean, dica: string | null) =>
  pedir<AcessosDeCuidado>("/cuidado/palavra", { method: "PUT", body: JSON.stringify({ combinada, dica }) });

export const encerrarAcessoDeCuidado = (acessoId: string) => pedir<void>(`/cuidado/acessos/${id(acessoId)}`, APAGAR);

export const obterPainelDoCuidado = (acessoId: string, sinal?: AbortSignal) =>
  pedir<PainelDoCuidado>(`/cuidado/acessos/${id(acessoId)}/painel`, {}, sinal);

export const listarLancamentosDoCuidado = (sinal?: AbortSignal) =>
  pedir<LancamentoDoCuidado[]>("/cuidado/lancamentos", {}, sinal);

export const marcarLancamentoDoCuidado = (transacaoId: string, doCuidado: boolean) =>
  pedir<CustosDoCuidado>(`/cuidado/lancamentos/${id(transacaoId)}`, {
    method: "PUT",
    body: JSON.stringify({ do_cuidado: doCuidado }),
  });

export const obterCustosDoCuidado = (sinal?: AbortSignal) => pedir<CustosDoCuidado>("/cuidado/custos", {}, sinal);

export const montarRelatorioDeCustos = (pessoas: number, cuidadoDe: string | null) =>
  pedir<RelatorioDeCustos>("/cuidado/relatorio", post({ pessoas, cuidado_de: cuidadoDe }));

/* Extrato, transações e Raio-X (#72). */

export function enviarExtrato(arquivo: File, sinal?: AbortSignal): Promise<Extrato> {
  const corpo = new FormData();
  corpo.append("arquivo", arquivo);
  return pedir<Extrato>("/extratos", { method: "POST", body: corpo }, sinal);
}

export const situacaoExtrato = (extratoId: string, sinal?: AbortSignal) =>
  pedir<Extrato>(`/extratos/${encodeURIComponent(extratoId)}`, {}, sinal);

export interface FiltroTransacoes {
  mes?: string;
  categoria?: Categoria;
  /** Trecho da descrição; sem acento nem diferença de maiúsculas. */
  busca?: string;
  pagina?: number;
  porPagina?: number;
  paraRevisar?: boolean;
  confiancaAbaixoDe?: number;
}

export const listarTransacoes = (
  { mes, categoria, busca, pagina, porPagina, paraRevisar, confiancaAbaixoDe }: FiltroTransacoes = {},
  sinal?: AbortSignal,
) =>
  pedir<PaginaTransacoes>(
    `/transacoes${consulta({
      mes,
      categoria,
      q: busca,
      para_revisar: paraRevisar,
      confianca_abaixo_de: confiancaAbaixoDe,
      pagina,
      por_pagina: porPagina,
    })}`,
    {},
    sinal,
  );

export const corrigirCategoria = (transacaoId: string, categoria: Categoria, sinal?: AbortSignal) =>
  pedir<Transacao>(
    `/transacoes/${encodeURIComponent(transacaoId)}/categoria`,
    {
      method: "PATCH",
      body: JSON.stringify({ categoria }),
    },
    sinal,
  );

export const obterRaioX = (mes: string, sinal?: AbortSignal) => pedir<RaioX>(`/raio-x${consulta({ mes })}`, {}, sinal);

export const obterScore = (sinal?: AbortSignal) => pedir<Score>("/score", {}, sinal);

export const revogarConsentimento = (consentimentoId: string) =>
  pedir<Consentimento>(`/consentimentos/${id(consentimentoId)}/revogacao`, { method: "POST" });

/** Apaga a conta e tudo o que ela guardou (LGPD). Não dá para desfazer. */
export const apagarMeusDados = () => pedir<void>("/eu/dados", APAGAR);

/* Open Finance (RF01), no ambiente de testes da Pluggy. */

export const obterCredenciaisOpenFinance = (sinal?: AbortSignal) =>
  pedir<CredenciaisOpenFinance>("/open-finance/credenciais", {}, sinal);

export const salvarCredenciaisOpenFinance = (clientId: string, clientSecret: string) =>
  pedir<CredenciaisOpenFinance>("/open-finance/credenciais", {
    method: "PUT",
    body: JSON.stringify({ client_id: clientId, client_secret: clientSecret } satisfies CredenciaisOpenFinanceEntrada),
  });

export const removerCredenciaisOpenFinance = () => pedir<void>("/open-finance/credenciais", APAGAR);

export const criarTokenOpenFinance = (conexaoId?: string) =>
  pedir<{ token: string }>("/open-finance/token", post({ conexao_id: conexaoId ?? null }));

export const listarConexoes = (sinal?: AbortSignal) =>
  pedir<ConexaoOpenFinance[]>("/open-finance/conexoes", {}, sinal);

export const registrarConexao = (itemId: string) =>
  pedir<ConexaoOpenFinance>("/open-finance/conexoes", post({ item_id: itemId }));

/** Pede ao banco os dados de novo, sem abrir a tela. `ErroApi` com status 409: o banco pede que a pessoa autorize. */
export const atualizarConexao = (conexaoId: string) =>
  pedir<ConexaoOpenFinance>(`/open-finance/conexoes/${id(conexaoId)}/atualizacao`, { method: "POST" });

export const removerConexao = (conexaoId: string) => pedir<void>(`/open-finance/conexoes/${id(conexaoId)}`, APAGAR);

/* Dívidas, plano e dossiê (RF03, RF06, RF12). */

export const listarDividas = (sinal?: AbortSignal) => pedir<Divida[]>("/dividas", {}, sinal);

export const criarDivida = (dados: DividaEntrada) => pedir<Divida>("/dividas", post(dados));

export const alterarDivida = (dividaId: string, dados: Partial<DividaEntrada>) =>
  pedir<Divida>(`/dividas/${id(dividaId)}`, patch(dados));

export const simularRenovacao = (dividaId: string, proposta: PropostaDeRenovacao) =>
  pedir<SimulacaoDeRenovacao>(`/dividas/${id(dividaId)}/renovacao`, post(proposta));

export const obterContraproposta = (dividaId: string, sinal?: AbortSignal) =>
  pedir<Contraproposta>(`/dividas/${id(dividaId)}/contraproposta`, {}, sinal);

/** Quanto do que já foi pago virou juros, com a mesma parcela todo mês. */
export const obterJurosPagos = (dividaId: string, meses: number) =>
  pedir<JurosPagos>(`/dividas/${id(dividaId)}/juros-pagos${consulta({ meses })}`);

export const removerDivida = (dividaId: string) => pedir<void>(`/dividas/${id(dividaId)}`, APAGAR);

export const calcularPlano = (metodo: MetodoPlano, sinal?: AbortSignal) =>
  pedir<Plano>("/plano", post({ metodo }), sinal);

export const gerarDossie = () => pedir<Blob>("/dossie", { method: "POST" }, undefined, (r) => r.blob());

/* Previsão, piso de renda, perfil, metas, reserva e suitability (RF13, RF14). */

export const obterPrevisao = (horizonte: Horizonte, sinal?: AbortSignal) =>
  pedir<Previsao>(`/previsao${consulta({ horizonte })}`, {}, sinal);

export const obterPiso = (sinal?: AbortSignal) => pedir<PisoDeRenda>("/orcamento/piso", {}, sinal);

/** O que do mês que vem já está contratado em parcelas (RF13). */
export const obterParcelas = (sinal?: AbortSignal) => pedir<Comprometido>("/orcamento/parcelas", {}, sinal);

/** O que separar para viver antes das dívidas. */
export const obterEnvelopes = (sinal?: AbortSignal) =>
  pedir<OrcamentoEmEnvelopes>("/orcamento/envelopes", {}, sinal);

export const analisarChequeEspecial = (pedido: PedidoDoCheque, sinal?: AbortSignal) =>
  pedir<ChequeEspecial>("/cheque-especial", post(pedido), sinal);

export const montarCalendario = (pedido: PedidoDoCalendario, sinal?: AbortSignal) =>
  pedir<SituacaoDoCalendario>("/cheque-especial/calendario", post(pedido), sinal);

export const simularTroca = (pedido: PedidoDeTroca) => pedir<Troca>("/dividas/troca", post(pedido));

export const obterPrimeiraFatura = (sinal?: AbortSignal) => pedir<PrimeiraFatura>("/orcamento/fatura", {}, sinal);

export const simularMinimo = (fatura_centavos: number, minimo_centavos?: number) =>
  pedir<PagamentoMinimo>("/cartao/minimo", post({ fatura_centavos, minimo_centavos }));

export const obterResumoSemanal = (sinal?: AbortSignal) => pedir<ResumoSemanal>("/resumo-semanal", {}, sinal);

/* Compras à noite, resumo da semana e a Regra das 48 Horas (RF11). */

export const obterImpulso = (sinal?: AbortSignal) => pedir<Impulso>("/impulso", {}, sinal);

export const listarComprasEmEspera = (sinal?: AbortSignal) =>
  pedir<ComprasEmEspera>("/compras-em-espera", {}, sinal);

export const anotarCompra = (descricao: string, valorCentavos: number) =>
  pedir<CompraEmEspera>("/compras-em-espera", post({ descricao, valor_centavos: valorCentavos }));

/** Oferta de crédito: espera 24 horas e volta com o efeito na dívida e nas parcelas. */
export const anotarCredito = (oferta: Omit<CompraEmEsperaEntrada, "tipo">) =>
  pedir<CompraEmEspera>("/compras-em-espera", post({ ...oferta, tipo: "credito" }));

export const decidirCompra = (compraId: string, decisao: Decisao) =>
  pedir<CompraEmEspera>(`/compras-em-espera/${id(compraId)}`, patch({ decisao }));

export const apagarCompra = (compraId: string) => pedir<void>(`/compras-em-espera/${id(compraId)}`, APAGAR);

export const obterPerfil = (sinal?: AbortSignal) => pedir<Perfil>("/perfil", {}, sinal);

export const atualizarPerfil = (mudancas: PerfilEntrada) => pedir<Perfil>("/perfil", patch(mudancas));

export const obterCartoes = (sinal?: AbortSignal) => pedir<Cartoes>("/cartoes", {}, sinal);

export const criarCartao = (dados: CartaoEntrada) => pedir<void>("/cartoes", post(dados));

export const apagarCartao = (cartaoId: string) => pedir<void>(`/cartoes/${id(cartaoId)}`, APAGAR);

export const listarMetas = (sinal?: AbortSignal) => pedir<Meta[]>("/metas", {}, sinal);

export const criarMeta = (dados: MetaEntrada) => pedir<Meta>("/metas", post(dados));

export const alterarMeta = (metaId: string, dados: Partial<MetaEntrada>) =>
  pedir<Meta>(`/metas/${id(metaId)}`, patch(dados));

export const removerMeta = (metaId: string) => pedir<void>(`/metas/${id(metaId)}`, APAGAR);

export const obterReserva = (aporteMensalCentavos?: number, sinal?: AbortSignal) =>
  pedir<Reserva>(`/reserva${consulta({ aporte_mensal_centavos: aporteMensalCentavos })}`, {}, sinal);

export const simularReserva = (aporteMensalCentavos: number, meses: number) =>
  pedir<Simulacao>("/reserva/simulacao", post({ aporte_mensal_centavos: aporteMensalCentavos, meses }));

export const listarPerguntasDePerfil = (sinal?: AbortSignal) =>
  pedir<PerguntaSuitability[]>("/suitability/perguntas", {}, sinal);

/** `null` quando a pessoa ainda não respondeu ao questionário. */
export async function obterSuitability(sinal?: AbortSignal): Promise<Suitability | null> {
  try {
    return await pedir<Suitability>("/suitability", {}, sinal);
  } catch (erro) {
    if (erro instanceof ErroApi && erro.status === 404) return null;
    throw erro;
  }
}

export const responderSuitability = (respostas: Record<string, string>) =>
  pedir<Suitability>("/suitability", post({ respostas }));

/* Apostas, lançamentos atípicos e travas (RF04, RF11). */

export const obterApostas = (sinal?: AbortSignal, meses?: number) =>
  pedir<ResumoApostas>(meses ? `/apostas?meses=${meses}` : "/apostas", {}, sinal);

export const obterCofre = (sinal?: AbortSignal) => pedir<CofreDoBeneficio>("/protecao/beneficio", {}, sinal);
export const obterAvisoDoRepasse = (sinal?: AbortSignal) =>
  pedir<SituacaoDoRepasse>("/apostas/repasse", {}, sinal);

export const listarAtipicos = (sinal?: AbortSignal) => pedir<LancamentoAtipico[]>("/atipicos", {}, sinal);

export const listarTravas = (sinal?: AbortSignal) => pedir<Trava[]>("/travas", {}, sinal);

export const ligarTrava = (dados: TravaEntrada) => pedir<Trava>("/travas", post(dados));

/** Pede para desligar: a trava continua valendo até o fim da espera. */
export const pedirDesligamento = (travaId: string) =>
  pedir<Trava>(`/travas/${id(travaId)}/desligamento`, { method: "POST" });

export const manterTrava = (travaId: string) => pedir<Trava>(`/travas/${id(travaId)}/desligamento`, APAGAR);
