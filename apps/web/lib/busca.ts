import {
  ROTA_CONFERIR_LOJA,
  ROTA_CONTA,
  ROTA_CUIDADO,
  ROTA_DIVIDAS,
  ROTA_METAS,
  ROTA_MINHA_FATURA,
  ROTA_PROTEGER_CONTA,
  ROTA_TRANSICAO,
} from "./navegacao";

/** A lupa da navegação avisa por aqui; quem abre a busca é o componente `Busca`. */
export const EVENTO_ABRIR_BUSCA = "pandora:abrir-busca";

/** Para onde a busca leva: uma tela, uma função de uma tela ou uma lição da Trilha. */
export interface Destino {
  id: string;
  titulo: string;
  descricao: string;
  rota: string;
  /** Outras palavras com que a pessoa pode procurar isto ("rotativo" acha Dívidas). */
  palavras: string[];
  grupo: "telas" | "licoes";
}

export const GRUPOS_DA_BUSCA: Record<Destino["grupo"], string> = {
  telas: "Telas e funções",
  licoes: "Lições da Trilha",
};

const tela = (id: string, titulo: string, descricao: string, rota: string, palavras: string[]): Destino => ({
  id,
  titulo,
  descricao,
  rota,
  palavras,
  grupo: "telas",
});

/** As telas e funções do app, na ordem em que aparecem quando a busca ainda está vazia. */
export const DESTINOS_DO_APP: Destino[] = [
  tela("inicio", "Início", "O seu mês: Raio-X, extrato e gastos", "/inicio", [
    "raio-x",
    "resumo",
    "mes",
    "renda",
    "gastos",
    "extrato",
    "enviar extrato",
    "pdf",
    "transacoes",
    "banco",
    "open finance",
  ]),
  tela("dividas", "Dívidas", "O mapa das suas dívidas e o plano para sair delas", ROTA_DIVIDAS, [
    "rotativo",
    "juros",
    "plano",
    "quitar",
    "negociar",
    "avalanche",
    "bola de neve",
    "emprestimo",
    "divida",
  ]),
  tela("fatura", "Minha fatura", "Pagamento mínimo, parcelas e assinaturas do cartão", ROTA_MINHA_FATURA, [
    "fatura",
    "cartao",
    "pagamento minimo",
    "parcelas",
    "assinaturas",
    "cartao de credito",
  ]),
  tela("elpis", "Elpis", "Converse com a Elpis, por texto ou por voz", "/elpis", [
    "assistente",
    "perguntar",
    "conversar",
    "chat",
    "voz",
    "microfone",
    "ajuda",
  ]),
  tela("trilha", "Trilha", "Lições curtas de educação financeira", "/trilha", [
    "licoes",
    "aprender",
    "educacao financeira",
    "curso",
    "quiz",
  ]),
  tela("guardiao", "Guardião", "Apostas, travas, diário de humor e proteção", "/guardiao", [
    "apostas",
    "bets",
    "protecao",
    "travas",
    "diario",
    "humor",
    "impulso",
    "pausa noturna",
  ]),
  tela("metas", "Metas e previsão", "Próximos 30, 60 e 90 dias", ROTA_METAS, [
    "metas",
    "previsao",
    "orcamento",
    "envelopes",
    "reserva",
    "objetivo",
    "saldo",
  ]),
  tela("transicao", "Saí do emprego", "Rescisão, seguro-desemprego e o que fazer agora", ROTA_TRANSICAO, [
    "demissao",
    "demitido",
    "rescisao",
    "seguro-desemprego",
    "fgts",
    "desemprego",
    "transicao",
  ]),
  tela("cuidado", "Cuidar de alguém", "Custos e contas de uma pessoa idosa", ROTA_CUIDADO, [
    "idoso",
    "idosa",
    "cuidador",
    "familia",
    "pai",
    "mae",
    "cuidado",
  ]),
  tela("conta", "Minha conta e dados", "Seus números, autorização, tema e saída", ROTA_CONTA, [
    "perfil",
    "tema",
    "claro",
    "escuro",
    "privacidade",
    "lgpd",
    "consentimento",
    "autorizacao",
    "excluir dados",
    "sair",
    "pin",
  ]),
  tela("proteger", "Proteger a conta", "Passo a passo para proteger a conta e o benefício", ROTA_PROTEGER_CONTA, [
    "golpe",
    "senha",
    "beneficio",
    "seguranca",
    "clonado",
  ]),
  tela("loja", "Conferir uma loja", "Veja se a loja é confiável antes de pagar", ROTA_CONFERIR_LOJA, [
    "compra",
    "site",
    "golpe",
    "fraude",
    "boleto",
  ]),
  tela("autoexclusao", "Bloquear apostas", "Autoexclusão das casas de aposta", "/guardiao/autoexclusao", [
    "autoexclusao",
    "bet",
    "bets",
    "apostas",
    "jogo",
    "cassino",
    "tigrinho",
  ]),
];

/** Minúsculas e sem acento: "Saúde" e "saude" são a mesma palavra. */
export function normalizarBusca(texto: string): string {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
}

/**
 * Destinos que contêm todas as palavras da consulta (em qualquer ordem), com o título primeiro:
 * começo do título, depois qualquer parte do título, depois palavras-chave e descrição.
 */
export function filtrarDestinos(destinos: readonly Destino[], consulta: string): Destino[] {
  const termos = normalizarBusca(consulta).split(" ").filter(Boolean);
  if (termos.length === 0) return [...destinos];
  const pontuados: { destino: Destino; pontos: number; ordem: number }[] = [];
  destinos.forEach((destino, ordem) => {
    const titulo = normalizarBusca(destino.titulo);
    const resto = normalizarBusca([...destino.palavras, destino.descricao].join(" "));
    if (!termos.every((t) => titulo.includes(t) || resto.includes(t))) return;
    const pontos = termos.every((t) => titulo.startsWith(t) || titulo.includes(` ${t}`))
      ? 0
      : termos.every((t) => titulo.includes(t))
        ? 1
        : 2;
    pontuados.push({ destino, pontos, ordem });
  });
  return pontuados.sort((a, b) => a.pontos - b.pontos || a.ordem - b.ordem).map((p) => p.destino);
}
