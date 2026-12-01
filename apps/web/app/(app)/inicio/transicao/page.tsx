import type { Metadata } from "next";
import { Transicao } from "@/components/transicao/Transicao";

export const metadata: Metadata = { title: "Saí do emprego" };

export default function PaginaTransicao() {
  return <Transicao />;
}
