"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ROTA_MINHA_FATURA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function LinkMinhaFatura() {
  const { LinkCartao } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_MINHA_FATURA);
  }, [router]);

  return (
    <LinkCartao
      icone="documento"
      titulo="Minha fatura"
      descricao="O custo de pagar o mínimo, as assinaturas e as parcelas que ainda vêm"
      onClick={() => router.push(ROTA_MINHA_FATURA)}
    />
  );
}
