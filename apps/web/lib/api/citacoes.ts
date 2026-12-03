import type { Citacao } from "./tipos";

const MAX_TRECHO = 220;

/** Só segue links web: o endereço vem da API e nunca deve virar `javascript:`. */
export function linkSeguro(url: string): string {
  return /^https?:\/\//i.test(url) ? url : "#";
}

/** Órgão dono da página, pelo domínio do link. Vazio quando não reconhece. */
export function orgaoDoLink(url: string): string {
  try {
    const host = new URL(url).hostname.toLowerCase();
    if (host.endsWith("planalto.gov.br")) return "Planalto";
    if (host.endsWith("bcb.gov.br")) return "Banco Central";
    if (host.endsWith("senado.leg.br") || host.endsWith("senado.gov.br")) return "Senado";
    if (host.endsWith("cnj.jus.br")) return "CNJ";
    if (host.endsWith("cvm.gov.br") || host.endsWith("investidor.gov.br")) return "CVM";
    if (host === "gov.br" || host.endsWith(".gov.br")) return "gov.br";
  } catch {
    // endereço inválido: sem órgão
  }
  return "";
}

const ARTIGO_DO_ORGAO: Record<string, string> = { "Banco Central": "no", Planalto: "no", Senado: "no", CNJ: "no", CVM: "na" };

export function rotuloDoLink(url: string): string {
  const orgao = orgaoDoLink(url);
  const artigo = ARTIGO_DO_ORGAO[orgao];
  return artigo ? `Ler ${artigo} ${orgao}` : "Ler a fonte";
}

/** `AAAA-MM-DD` (ou ISO com hora) para `DD/MM/AAAA`. Vazio se não for uma data. */
export function dataCurta(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
}

/** Texto do selo da citação que veio de consulta monitorada na web. */
export function seloConsultaWeb(c: Pick<Citacao, "link" | "consultado_em">): string {
  return ["Consultado agora", orgaoDoLink(c.link), dataCurta(c.consultado_em)].filter(Boolean).join(" · ");
}

export function rotuloNorma(c: Pick<Citacao, "norma" | "artigo">): string {
  return c.artigo ? `${c.norma}, ${c.artigo}` : c.norma;
}

/** Primeiros caracteres do trecho, sem cortar no meio de uma palavra. */
export function resumoDoTrecho(trecho: string): string {
  const limpo = trecho.replace(/\s+/g, " ").trim();
  if (limpo.length <= MAX_TRECHO) return limpo;
  const corte = limpo.slice(0, MAX_TRECHO);
  return `${corte.slice(0, Math.max(corte.lastIndexOf(" "), 1))}…`;
}

/** Números citados no texto como [n], sem repetir e na ordem em que aparecem. */
export function numerosCitados(texto: string): number[] {
  const vistos: number[] = [];
  for (const m of texto.matchAll(/\[(\d+)\]/g)) {
    const n = Number(m[1]);
    if (!vistos.includes(n)) vistos.push(n);
  }
  return vistos;
}

const AVISO_DE_VIGENCIA = /\s*AVISO DE VIG[ÊE]NCIA:.*?[.!?](?:\s*\[\d+\])*(?=\s+[A-ZÀ-Ý]|\s*$)/gm;

/**
 * Tira do texto a frase "AVISO DE VIGÊNCIA: …" quando o cartão de alguma fonte citada já mostra a mesma
 * ressalva ("Atenção: …"). Sem ressalva em nenhum cartão, a frase fica: é o único lugar do aviso.
 */
export function semAvisoRepetido(texto: string, citacoes: readonly Pick<Citacao, "ressalva">[]): string {
  if (!citacoes.some((c) => c.ressalva)) return texto;
  return texto.replace(AVISO_DE_VIGENCIA, "").trim();
}
