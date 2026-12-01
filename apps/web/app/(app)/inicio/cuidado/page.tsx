import type { Metadata } from "next";
import { Cuidado } from "@/components/cuidado/Cuidado";

export const metadata: Metadata = { title: "Cuidar de alguém" };

export default function PaginaCuidado() {
  return <Cuidado />;
}
