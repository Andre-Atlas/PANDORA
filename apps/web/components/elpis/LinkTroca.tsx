"use client";

import { useRouter } from "next/navigation";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Junto da resposta que já traz a conta: o simulador deixa mudar a taxa, o prazo e o limite. */
export function LinkTroca() {
  const { LinkCartao } = usePandora();
  const router = useRouter();
  return (
    <LinkCartao
      icone="balanca"
      titulo="Simular a troca em Dívidas"
      descricao="Mudar a taxa, o prazo e o limite do cheque especial"
      onClick={() => router.push("/dividas")}
    />
  );
}
