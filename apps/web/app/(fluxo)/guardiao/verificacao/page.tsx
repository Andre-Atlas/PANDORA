import type { Metadata } from "next";
import { Verificacao } from "@/components/telas/Verificacao";

export const metadata: Metadata = { title: "Conferir boleto ou Pix" };

export default function PaginaVerificacao() {
  return <Verificacao />;
}
