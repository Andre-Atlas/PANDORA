"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ROTA_PROTEGER_CONTA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function LinkProtegerConta() {
  const { LinkCartao } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_PROTEGER_CONTA);
  }, [router]);

  return (
    <LinkCartao
      icone="escudo"
      titulo="Proteger a minha conta"
      descricao="Senha, limite do Pix, aviso do benefício e como conversar em casa"
      onClick={() => router.push(ROTA_PROTEGER_CONTA)}
    />
  );
}
