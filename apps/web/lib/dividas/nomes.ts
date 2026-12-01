import type { components, Modalidade } from "@/lib/api/tipos";

export const NOME_DA_MODALIDADE: Record<Modalidade, string> = {
  rotativo_cartao: "Rotativo do cartão",
  cheque_especial: "Cheque especial",
  credito_pessoal: "Empréstimo pessoal",
  consignado_inss: "Consignado do INSS",
  consignado: "Consignado",
  financiamento: "Financiamento",
  financiamento_imovel: "Financiamento de imóvel",
  servico_essencial: "Conta essencial (luz, água, gás)",
  informal: "Empréstimo informal (pessoa)",
  outra: "Outra dívida",
};

type TipoAlerta = components["schemas"]["TipoAlerta"];

/** Título curto do alerta. A explicação vem pronta da API. */
export const NOME_DO_ALERTA: Record<TipoAlerta, string> = {
  risco_corte: "Risco de corte",
  teto_rotativo: "Conferir teto do rotativo",
  teto_cheque_especial: "Conferir teto do cheque especial",
  acima_media_bcb: "Acima da média do Banco Central",
  taxa_estimada: "Taxa estimada",
  taxa_nao_informada: "Falta a taxa",
  credito_informal: "Empréstimo informal",
};
