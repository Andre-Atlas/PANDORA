/**
 * Nomes curtos para os tipos do contrato da API.
 *
 * `esquema.d.ts` é gerado de `apps/api/openapi.json`. Não edite à mão:
 *   uv run python -m pandora_api.exportar_openapi   (em apps/api)
 *   npm run api:tipos -w @pandora/web
 */
import type { components, operations, paths } from "./esquema";

type Esquemas = components["schemas"];

export type { components, operations, paths };

export type Problema = Esquemas["Problema"];
export type Usuario = Esquemas["UsuarioSaida"];
export type Sessao = Esquemas["SessaoSaida"];
export type Consentimento = Esquemas["ConsentimentoSaida"];
export type Finalidade = Esquemas["Finalidade"];
export type Calculo = Esquemas["Calculo"];

/** Rascunho: segue o dataset sintético da #51; falta fechar com a ingestão (#57). */
export type Transacao = Esquemas["TransacaoSaida"];
export type Categoria = Esquemas["Categoria"];
export type PaginaTransacoes = Esquemas["PaginaTransacoes"];
export type RaioX = Esquemas["RaioX"];
export type Extrato = Esquemas["ExtratoSaida"];

export type Divida = Esquemas["DividaSaida"];
export type DividaEntrada = Esquemas["DividaEntrada"];
export type Modalidade = Esquemas["Modalidade"];
export type Score = Esquemas["Score"];
export type Plano = Esquemas["Plano"];
export type MetodoPlano = Esquemas["Metodo"];
export type Previsao = Esquemas["Previsao"];
export type Cartoes = Esquemas["CartoesSaida"];
export type CartaoEntrada = Esquemas["CartaoEntrada"];
export type FaturaPrevista = Esquemas["FaturaPrevistaSaida"];
export type Horizonte = Esquemas["Horizonte"];
export type PisoDeRenda = Esquemas["PisoDeRendaSaida"];
export type Comprometido = Esquemas["ComprometidoSaida"];
export type Impulso = Esquemas["ImpulsoSaida"];
export type DiaDaSemana = Esquemas["DiaDaSemanaSaida"];
export type ComprasEmEspera = Esquemas["ComprasEmEsperaSaida"];
export type CompraEmEspera = Esquemas["CompraEmEsperaSaida"];
export type CompraEmEsperaEntrada = Esquemas["CompraEmEsperaEntrada"];
export type PainelDoCasal = Esquemas["PainelDoCasalSaida"];
export type ConviteDoCasalCriado = Esquemas["ConviteDoCasalCriado"];
export type ConviteDoCasalPrevia = Esquemas["ConviteDoCasalPrevia"];
export type Decisao = Esquemas["Decisao"];

export type ConexaoOpenFinance = Esquemas["ConexaoSaida"];
export type CredenciaisOpenFinance = Esquemas["CredenciaisOpenFinanceSaida"];
export type CredenciaisOpenFinanceEntrada = Esquemas["CredenciaisOpenFinanceEntrada"];

export type Perfil = Esquemas["PerfilSaida"];
export type PerfilEntrada = Esquemas["PerfilEntrada"];
export type Meta = Esquemas["MetaSaida"];
export type MetaEntrada = Esquemas["MetaEntrada"];
export type Reserva = Esquemas["ReservaSaida"];
export type Simulacao = Esquemas["SimulacaoSaida"];
export type PerguntaSuitability = Esquemas["PerguntaSuitability"];
export type Suitability = Esquemas["SuitabilitySaida"];

export type ResumoApostas = Esquemas["ResumoApostas"];
export type AvisoDoRepasse = Esquemas["AvisoDoRepasseSaida"];
export type SituacaoDoRepasse = Esquemas["SituacaoDoRepasse"];
export type CofreDoBeneficio = Esquemas["CofreDoBeneficioSaida"];
export type CreditoDeBeneficio = Esquemas["CreditoDeBeneficioSaida"];
export type PropostaDeRenovacao = Esquemas["PropostaDeRenovacao"];
export type SimulacaoDeRenovacao = Esquemas["SimulacaoDeRenovacao"];
export type Contraproposta = Esquemas["ContrapropostaSaida"];
export type OrcamentoEmEnvelopes = Esquemas["OrcamentoEmEnvelopesSaida"];
export type EnvelopeCalculado = Esquemas["EnvelopeSaida"];
export type Envelope = Esquemas["Envelope"];
export type JurosPagos = Esquemas["JurosPagosSaida"];
export type ResumoSemanal = Esquemas["ResumoSemanalSaida"];
export type ChequeEspecial = Esquemas["ChequeEspecialSaida"];
export type PedidoDoCheque = Partial<Esquemas["ChequeEspecialEntrada"]>;
export type SituacaoDoCalendario = Esquemas["SituacaoDoCalendarioSaida"];
export type Calendario = Esquemas["CalendarioSaida"];
export type PedidoDoCalendario = Partial<Esquemas["CalendarioEntrada"]>;
export type MudancaDeData = Esquemas["MudancaDeDataSaida"];
export type Troca = Esquemas["TrocaSaida"];
export type PrimeiraFatura = Esquemas["PrimeiraFaturaSaida"];
export type PagamentoMinimo = Esquemas["MinimoSaida"];
export type ConferenciaDaRescisao = Esquemas["ConferenciaDaRescisaoSaida"];
export type ItemDaRescisao = Esquemas["ItemDaRescisaoSaida"];
export type CausaDaSaida = Esquemas["CausaDaSaida"];
export type DadosDaTransicao = Esquemas["DadosDaTransicaoSaida"];
export type PedidoDeFolego = Esquemas["FolegoEntrada"];
export type SituacaoDoCaixa = Pick<
  PedidoDeFolego,
  "caixa_centavos" | "essencial_centavos" | "parcela_do_seguro_centavos" | "parcelas_do_seguro"
>;
export type Folego = Esquemas["FolegoSaida"];
export type OpcaoDeDecisao = Esquemas["OpcaoEntrada"];
export type TipoDeDecisao = OpcaoDeDecisao["tipo"];
export type PedidoDeDecisoes = Esquemas["DecisoesEntrada"];
export type MatrizDeDecisoes = Esquemas["MatrizSaida"];
export type PedidoDeTroca = Partial<Esquemas["TrocaEntrada"]>;
export type RaioXDoCheque = Esquemas["RaioXDoChequeSaida"];
export type SaldoDoDia = Esquemas["SaldoDoDiaSaida"];

export type Contatos = Esquemas["ContatosSaida"];
export type Contato = Esquemas["ContatoSaida"];
export type ConviteCriado = Esquemas["ConviteCriado"];
export type ConvitePrevia = Esquemas["ConvitePrevia"];
export type PedidoDeAjuda = Esquemas["PedidoDeAjudaSaida"];
export type AvisoDoContato = Esquemas["AvisoDoContato"];
export type TipoAviso = Esquemas["TipoAviso"];

export type AcessosDeCuidado = Esquemas["AcessosDeCuidadoSaida"];
export type AcessoDadoDeCuidado = Esquemas["AcessoDadoSaida"];
export type ConviteDeCuidadoCriado = Esquemas["ConviteDeCuidadoCriado"];
export type ConviteDeCuidadoPrevia = Esquemas["ConviteDeCuidadoPrevia"];
export type ItemDoCuidado = Esquemas["Item"];
export type PainelDoCuidado = Esquemas["PainelDoCuidadoSaida"];
export type LancamentoDoCuidado = Esquemas["LancamentoDoCuidadoSaida"];
export type CustosDoCuidado = Esquemas["CustosDoCuidadoSaida"];
export type RelatorioDeCustos = Esquemas["RelatorioDeCustosSaida"];
export type Diario = Esquemas["DiarioSaida"];
export type RegistroDeHumor = Esquemas["RegistroDeHumorSaida"];
export type CausaDoHumor = Esquemas["CausaDoHumor"];
export type HumorEntrada = Esquemas["HumorEntrada"];
export type SugestaoDeHumor = Esquemas["SugestaoDeHumor"];
export type LancamentoAtipico = Esquemas["LancamentoAtipico"];
export type Trava = Esquemas["TravaSaida"];
export type TravaEntrada = Esquemas["TravaEntrada"];
export type TipoTrava = Esquemas["TipoTrava"];

export type RespostaChat = Esquemas["RespostaChat"];
export type Citacao = Esquemas["CitacaoSaida"];
export type Verificacao = Esquemas["VerificacaoSaida"];
export type Conferencia = Esquemas["ConferenciaSaida"];
export type ConferenciaDeLoja = Esquemas["ConferenciaDeLojaSaida"];
export type SinalDaLoja = Esquemas["SinalDaLojaSaida"];
export type PagamentoDaLoja = Esquemas["Pagamento"];
export type PixParaContestar = Esquemas["PixParaContestarSaida"];
export type DadosParaContestar = Esquemas["ContestacaoDePixSaida"];

export type EtapaTrilha = Esquemas["EtapaTrilha"];
export type LicaoTrilha = Esquemas["LicaoSaida"];
export type PerguntaTrilha = Esquemas["PerguntaTrilha"];
export type OpcaoTrilha = Esquemas["OpcaoTrilha"];
export type CicloTrilha = Esquemas["CicloTrilha"];
