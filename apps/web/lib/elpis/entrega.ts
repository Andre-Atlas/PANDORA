/**
 * O que a pessoa começou no Início e termina na Elpis: a pergunta digitada ou o
 * pedido de falar. Vai pelo `sessionStorage`, nunca pela URL, que fica no histórico.
 */
export type Entrega = { tipo: "pergunta"; texto: string } | { tipo: "voz" };

const CHAVE = "pandora-para-elpis";

export function entregarAElpis(entrega: Entrega): void {
  try {
    sessionStorage.setItem(CHAVE, JSON.stringify(entrega));
  } catch {
    // Sem armazenamento: a Elpis abre vazia.
  }
}

/** Lê e apaga: a entrega vale uma vez. */
export function retirarEntrega(): Entrega | null {
  try {
    const bruto = sessionStorage.getItem(CHAVE);
    sessionStorage.removeItem(CHAVE);
    return bruto ? (JSON.parse(bruto) as Entrega) : null;
  } catch {
    return null;
  }
}
