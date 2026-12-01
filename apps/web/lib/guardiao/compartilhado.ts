/**
 * O que chega pelo "Compartilhar → PANDORA" (share target do manifesto). Os parâmetros saem do
 * endereço assim que são lidos e ficam só nesta aba, para sobreviver a um pedido de entrada.
 */
export const CHAVE_COMPARTILHADO = "pandora-compartilhado";

export interface Compartilhado {
  link: string;
  texto: string;
}

const VAZIO: Compartilhado = { link: "", texto: "" };
const RE_ENDERECO = /https?:\/\/\S+/;

/** Muitos apps mandam o endereço dentro do texto: ele vai para o campo do link. */
export function lerParametros(busca: string): Compartilhado | null {
  const parametros = new URLSearchParams(busca);
  const [titulo, texto, endereco] = ["titulo", "texto", "link"].map((nome) => parametros.get(nome)?.trim() ?? "");
  if (!titulo && !texto && !endereco) return null;
  const junto = [titulo, texto].filter(Boolean).join("\n");
  return { link: endereco || (junto.match(RE_ENDERECO)?.[0] ?? ""), texto: junto };
}

export function guardarCompartilhado(busca: string): void {
  const lido = lerParametros(busca);
  if (!lido) return;
  try {
    sessionStorage.setItem(CHAVE_COMPARTILHADO, JSON.stringify(lido));
  } catch {
    // Sem armazenamento: a pessoa cola o link na tela.
  }
}

export function compartilhado(): Compartilhado {
  try {
    const guardado = JSON.parse(sessionStorage.getItem(CHAVE_COMPARTILHADO) ?? "null") as Compartilhado | null;
    return guardado ? { link: String(guardado.link ?? ""), texto: String(guardado.texto ?? "") } : VAZIO;
  } catch {
    return VAZIO;
  }
}

/** Há um anúncio compartilhado esperando a conferência (usado depois do login). */
export function temCompartilhado(): boolean {
  const { link, texto } = compartilhado();
  return Boolean(link || texto);
}

export function esquecerCompartilhado(): void {
  try {
    sessionStorage.removeItem(CHAVE_COMPARTILHADO);
  } catch {
    // Sem armazenamento: não há o que apagar.
  }
}
