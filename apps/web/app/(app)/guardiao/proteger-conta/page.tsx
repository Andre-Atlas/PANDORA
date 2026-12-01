import type { Metadata } from "next";
import { ProtegerConta } from "@/components/guardiao/ProtegerConta";

export const metadata: Metadata = { title: "Proteger a conta" };

export default function PaginaProtegerConta() {
  return <ProtegerConta />;
}
