import type { DadosDaTransicao, SituacaoDoCaixa } from "@/lib/api/tipos";
import { centavosDeTexto, reais } from "@/lib/formato";

/** O ponto de partida das contas, como a pessoa digita. É o mesmo no Fôlego e nas Decisões. */
export interface Situacao {
  caixa: string;
  essencial: string;
  seguro: string;
  parcelas: string;
  /** Data da saída (AAAA-MM-DD), para a espera de 60 dias. */
  saida: string;
}

export const SITUACAO_VAZIA: Situacao = { caixa: "", essencial: "", seguro: "", parcelas: "", saida: "" };

export const textoDeReais = (centavos: number) => reais(centavos).replace(/[^\d,.]/g, "");

/** Preenche só o que a pessoa ainda não digitou. */
export function completar(atual: Situacao, dados: DadosDaTransicao): Situacao {
  const valor = (texto: string, centavos: number | null | undefined) =>
    texto || (centavos ? textoDeReais(centavos) : "");
  const restantes = dados.seguro?.restantes;
  return {
    ...atual,
    caixa: valor(atual.caixa, dados.caixa_centavos),
    essencial: valor(atual.essencial, dados.essencial_centavos),
    seguro: valor(atual.seguro, restantes === 0 ? null : dados.seguro?.parcela_centavos),
    parcelas: atual.parcelas || (restantes == null ? "" : String(restantes)),
  };
}

/** Os campos digitados no formato da API, ou a frase que diz o que falta. */
export function paraAApi(s: Situacao): SituacaoDoCaixa | string {
  const caixa = centavosDeTexto(s.caixa.trim());
  const essencial = centavosDeTexto(s.essencial.trim());
  if (!s.caixa.trim() || caixa === null || caixa < 0) return "Informe quanto você tem disponível hoje.";
  if (essencial === null || essencial <= 0) return "Informe quanto custa um mês das despesas essenciais.";
  const seguro = s.seguro.trim() ? centavosDeTexto(s.seguro.trim()) : 0;
  if (seguro === null || seguro < 0) return "Confira o valor da parcela do seguro-desemprego.";
  const parcelas = s.parcelas.trim() ? Number(s.parcelas) : 0;
  if (!Number.isInteger(parcelas) || parcelas < 0 || parcelas > 12) return "As parcelas que faltam vão de 0 a 12.";
  if (parcelas > 0 && seguro === 0) return "Informe o valor da parcela do seguro-desemprego.";
  return {
    caixa_centavos: caixa,
    essencial_centavos: essencial,
    parcela_do_seguro_centavos: seguro,
    parcelas_do_seguro: parcelas,
  };
}

/** "9.8" → "9,8 meses"; "1.0" → "1 mês". */
export function meses(valor: string): string {
  const numero = Number(valor);
  const texto = numero.toLocaleString("pt-BR", { maximumFractionDigits: 1 });
  return `${texto} ${numero >= 2 ? "meses" : "mês"}`;
}
