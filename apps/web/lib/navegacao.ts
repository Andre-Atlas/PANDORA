/** As 5 abas da `NavBase`, na ordem do design system. Metas abre a partir do Início. */
export const ABAS = [
  { id: "inicio", rotulo: "Início", rota: "/inicio" },
  { id: "dividas", rotulo: "Dívidas", rota: "/dividas" },
  { id: "elpis", rotulo: "Elpis", rota: "/elpis" },
  { id: "trilha", rotulo: "Trilha", rota: "/trilha" },
  { id: "guardiao", rotulo: "Guardião", rota: "/guardiao" },
] as const;

/** Mapa de dívidas e plano. */
export const ROTA_DIVIDAS = "/dividas";

/** Pagamento mínimo, assinaturas e parcelas da fatura, aberta pela aba Dívidas (RF06, RF13). */
export const ROTA_MINHA_FATURA = "/dividas/fatura";

/** Metas e previsão (tela 7), aberta pelo Início. */
export const ROTA_METAS = "/inicio/metas";
export const ROTA_TRANSICAO = "/inicio/transicao";

/** Cuidar de uma pessoa idosa: custos, quem vê a conta e o painel de quem cuida (RF16). */
export const ROTA_CUIDADO = "/inicio/cuidado";

/** Passo a passo para proteger a conta e o benefício, aberto pelo Guardião (RF11). */
export const ROTA_PROTEGER_CONTA = "/guardiao/proteger-conta";

/** Conferência de loja antes de pagar (RF07). Recebe o que é compartilhado de outro app. */
export const ROTA_CONFERIR_LOJA = "/guardiao/loja";

/** Conta, autorização e dados da pessoa, aberta pelo Início. */
export const ROTA_CONTA = "/inicio/conta";

export type IdAba =(typeof ABAS)[number]["id"];

/** Aba ativa para uma rota. Subpáginas (ex.: /inicio/metas) mantêm a aba do pai. */
export function abaDaRota(caminho: string | null): IdAba | undefined {
  if (!caminho) return undefined;
  return ABAS.find((aba) => caminho === aba.rota || caminho.startsWith(`${aba.rota}/`))?.id;
}

export function rotaDaAba(id: string): string | undefined {
  return ABAS.find((aba) => aba.id === id)?.rota;
}
