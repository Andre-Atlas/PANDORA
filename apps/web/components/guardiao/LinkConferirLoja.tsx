"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ROTA_CONFERIR_LOJA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function LinkConferirLoja() {
  const { LinkCartao } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_CONFERIR_LOJA);
  }, [router]);

  return (
    <LinkCartao
      icone="lupa"
      titulo="Conferir uma loja"
      descricao="Antes de comprar por um anúncio: Pix, CNPJ, site novo e desconto alto"
      onClick={() => router.push(ROTA_CONFERIR_LOJA)}
    />
  );
}
