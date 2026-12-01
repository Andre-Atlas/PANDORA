import type { ItemDoCuidado } from "@/lib/api/tipos";

/** A ordem em que as escolhas aparecem. O texto de cada uma vem da API, que é quem decide o que a cuidadora vê. */
export const ITENS: readonly ItemDoCuidado[] = ["renda", "gastos", "descontos", "pix"];

export const comOuSem = (itens: ItemDoCuidado[], item: ItemDoCuidado, marcado: boolean) =>
  marcado ? [...itens, item] : itens.filter((i) => i !== item);
