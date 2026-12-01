import type { Metadata } from "next";
import { ConferirLoja } from "@/components/guardiao/ConferirLoja";

export const metadata: Metadata = { title: "Conferir loja" };

export default function PaginaConferirLoja() {
  return <ConferirLoja />;
}
