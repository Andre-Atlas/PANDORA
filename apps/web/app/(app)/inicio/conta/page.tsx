import type { Metadata } from "next";
import { Conta } from "@/components/telas/Conta";

export const metadata: Metadata = { title: "Minha conta" };

export default function PaginaConta() {
  return <Conta />;
}
