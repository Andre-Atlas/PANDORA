import type { Metadata } from "next";
import { MinhaFatura } from "@/components/dividas/MinhaFatura";

export const metadata: Metadata = { title: "Minha fatura" };

export default function PaginaMinhaFatura() {
  return <MinhaFatura />;
}
